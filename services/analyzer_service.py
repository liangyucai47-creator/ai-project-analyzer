"""分析任务服务 — 编排 CrewAI 分析流程并持久化结果"""
import time
import json
import os
import re
import requests
from models.database import get_db_ctx
from agents.crew import create_crew
from config import DEMO_DIR


def run_analysis(repo_name: str, progress_queue=None, task_id=None) -> int:
    """执行完整的多 Agent 分析流程，返回 task_id"""

    if task_id is None:
        with get_db_ctx() as conn:
            cursor = conn.execute("INSERT INTO tasks (repo_name) VALUES (?)", (repo_name,))
            task_id = cursor.lastrowid
    else:
        with get_db_ctx() as conn:
            conn.execute("UPDATE tasks SET status = 'running' WHERE id = ?", (task_id,))

    def _emit(agent: str, message: str):
        if progress_queue:
            progress_queue.put({"type": "status", "agent": agent, "message": message})

    _emit("system", f"开始分析 {repo_name}...")
    start_time = time.time()

    try:
        crew = create_crew(repo_name)

        _emit("researcher", "🔍 正在搜集项目信息（GitHub API）...")
        result = crew.kickoff(inputs={"repo_name": repo_name})
        final_output = str(result)
        elapsed = time.time() - start_time

        # CrewAI 1.x: 通过 result.tasks_output 访问各 task 输出
        agent_outputs = {}
        if hasattr(result, 'tasks_output') and result.tasks_output:
            agent_names = ["researcher", "analyst", "scenario_designer", "mvp_generator", "reviewer"]
            for idx, task_output in enumerate(result.tasks_output):
                agent_name = agent_names[idx] if idx < len(agent_names) else "unknown"
                _emit(agent_name, f"✅ {agent_name} 完成")
                agent_name = _agent_name_from_task(idx)
                content = str(task_output.raw) if hasattr(task_output, 'raw') else str(task_output)
                content = content.strip()

                if content:
                    with get_db_ctx() as conn:
                        conn.execute(
                            """INSERT INTO agent_reports (task_id, agent_name, content, duration_sec)
                               VALUES (?, ?, ?, ?)""",
                            (task_id, agent_name, content, elapsed / max(len(result.tasks_output), 1)),
                        )
                    agent_outputs[agent_name] = content

        # 解析评审结果
        review_content = agent_outputs.get("reviewer", final_output)
        evaluation = _parse_evaluation(review_content)

        with get_db_ctx() as conn:
            conn.execute(
                """INSERT INTO evaluations (task_id, verdict, score, summary, cost_estimate, pitfalls, alternatives)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (task_id,
                 evaluation.get("verdict", "[需观望]"),
                 evaluation.get("score"),
                 evaluation.get("one_liner"),
                 json.dumps(evaluation.get("cost_estimate", {}), ensure_ascii=False),
                 json.dumps(evaluation.get("pitfalls", []), ensure_ascii=False),
                 json.dumps(evaluation.get("alternatives", []), ensure_ascii=False)),
            )

        # 解析并保存 MVP Demo 文件
        mvp_content = agent_outputs.get("mvp_generator", "")
        if mvp_content:
            saved_files = _save_demo_files(task_id, mvp_content)
            print(f"📦 保存了 {len(saved_files)} 个 MVP 文件")

            # 清理 demo 目录中的非代码文件（视频、音频、临时数据等）
            _cleanup_demo_artifacts(demo_dir)

            # 验证 Demo 可运行性
            from config import DEMO_DIR
            demo_dir = os.path.join(DEMO_DIR, str(task_id))
            if os.path.exists(demo_dir):
                from services.demo_validator import validate_demo
                validation = validate_demo(demo_dir)
                with get_db_ctx() as conn:
                    conn.execute(
                        """INSERT INTO demo_validations (task_id, passed, score, checks_json, env_vars)
                           VALUES (?, ?, ?, ?, ?)""",
                        (task_id, validation["passed"], validation["score"],
                         json.dumps(validation["checks"], ensure_ascii=False),
                         json.dumps(validation.get("env_vars", []), ensure_ascii=False)),
                    )
                if validation["passed"]:
                    print(f"✅ Demo 验证通过 (score={validation['score']})")
                else:
                    print(f"⚠️ Demo 验证未通过 (score={validation['score']})")

                # 保存运行输出到 demo 目录
                run_output = validation.get("run_output", "")
                if run_output:
                    output_path = os.path.join(demo_dir, "run_output.txt")
                    with open(output_path, "w") as f:
                        f.write(run_output)
                    print(f"📋 运行输出已保存到 run_output.txt")
                    for c in validation["checks"]:
                        icon = {"pass": "✅", "fail": "❌", "warn": "⚠️"}.get(c["status"], "?")
                        print(f"  {icon} {c['name']}: {c['message']}")

                    # 自动修复循环（最多 2 次）
                    # 只对简单错误触发自动修复（语法/import/配置错误）
                    # 复杂错误（LLM调用失败、网络超时等）跳过，节省 token
                    simple_errors = []
                    complex_errors = []
                    for c in validation.get("checks", []):
                        if c["status"] == "fail":
                            msg = c["message"]
                            if any(k in msg for k in ["SyntaxError", "ModuleNotFoundError",
                                    "ImportError", "config", "temperature", "not a valid"]):
                                simple_errors.append(msg)
                            else:
                                complex_errors.append(msg)

                    if simple_errors and not complex_errors:
                        if progress_queue:
                            progress_queue.put({
                                "type": "status", "agent": "mvp_generator",
                                "message": f"⚠️ Demo 验证未通过（简单错误），尝试自动修复..."
                            })

                        fix_result = _auto_fix_demo(demo_dir, mvp_content, repo_name, validation)
                        if fix_result:
                            print(f"🔧 自动修复成功")
                            if progress_queue:
                                progress_queue.put({
                                    "type": "status", "agent": "mvp_generator",
                                    "message": f"🔧 Demo 修复成功，重新验证..."
                                })
                            # 重新验证
                            validation2 = validate_demo(demo_dir)
                            with get_db_ctx() as conn:
                                conn.execute(
                                    """UPDATE demo_validations SET passed=?, score=?, checks_json=?
                                       WHERE task_id=?""",
                                    (validation2["passed"], validation2["score"],
                                     json.dumps(validation2["checks"], ensure_ascii=False),
                                     task_id),
                                )
                            if validation2["passed"]:
                                print(f"✅ 修复后验证通过 (score={validation2['score']})")
                            else:
                                print(f"⚠️ 修复后仍未通过 (score={validation2['score']})")
                        else:
                            print(f"🔧 自动修复失败")
                    elif complex_errors:
                        print(f"⚠️ 复杂错误，跳过自动修复: {complex_errors[0][:80]}")

        # 记录 token 用量和成本估算
        if hasattr(result, 'token_usage') and result.token_usage:
            tu = result.token_usage
            model = os.getenv("LLM_MODEL", "moonshot-v1-8k")
            cost = _estimate_cost(
                getattr(tu, 'prompt_tokens', 0),
                getattr(tu, 'completion_tokens', 0),
                model
            )
            with get_db_ctx() as conn:
                conn.execute(
                    """INSERT INTO token_usage (task_id, model, total_tokens, prompt_tokens,
                       completion_tokens, successful_requests, estimated_cost)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (task_id, model,
                     getattr(tu, 'total_tokens', 0),
                     getattr(tu, 'prompt_tokens', 0),
                     getattr(tu, 'completion_tokens', 0),
                     getattr(tu, 'successful_requests', 0),
                     cost),
                )
            print(f"💰 Token: {getattr(tu, 'total_tokens', 0)} | 估算成本: ¥{cost:.4f}")

        # 自动导出报告到 output/reports/{repo-name}/
        try:
            _export_report(task_id, repo_name)
        except Exception as e:
            print(f"⚠️ 报告导出失败: {e}")

        with get_db_ctx() as conn:
            conn.execute(
                "UPDATE tasks SET status = 'done', finished_at = CURRENT_TIMESTAMP WHERE id = ?",
                (task_id,),
            )

        print(f"✅ 任务 #{task_id} 完成，耗时 {elapsed:.1f}s")
        return task_id

    except Exception as e:
        with get_db_ctx() as conn:
            conn.execute(
                "UPDATE tasks SET status = 'failed', error_msg = ?, finished_at = CURRENT_TIMESTAMP WHERE id = ?",
                (str(e)[:500], task_id),
            )
        raise


def _cleanup_demo_artifacts(demo_dir: str):
    """清理 demo 目录中的非代码产物（视频、音频、临时数据等）"""
    _ARTIFACT_EXTS = {'.mp4', '.webm', '.mkv', '.mov', '.avi', '.flv', '.mp3', '.wav',
                      '.ogg', '.png', '.jpg', '.jpeg', '.gif'}
    cleaned = []
    for root, dirs, files in os.walk(demo_dir):
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext in _ARTIFACT_EXTS:
                path = os.path.join(root, f)
                os.remove(path)
                cleaned.append(f)
        # 删除空目录
        for d in dirs:
            dirpath = os.path.join(root, d)
            if not os.listdir(dirpath):
                os.rmdir(dirpath)
    if cleaned:
        print(f"🧹 清理了 {len(cleaned)} 个产物文件: {', '.join(cleaned[:3])}")


def _agent_name_from_task(idx: int) -> str:
    """根据 task 顺序推断 Agent 名称（顺序流水线固定映射）"""
    names = ["researcher", "analyst", "scenario_designer", "mvp_generator", "reviewer"]
    return names[idx] if idx < len(names) else "unknown"


def _parse_evaluation(content: str) -> dict:
    """从评审输出中提取关键信息"""
    verdict = "[需观望]"
    for v in ["[可落地]", "[需观望]", "[玩具级]", "[纯理论陷阱]"]:
        if v in content:
            verdict = v
            break

    # 提取评分
    score = None
    score_match = re.search(r'评分[：:]\s*(\d+)', content)
    if not score_match:
        score_match = re.search(r'[：:]\s*(\d{1,2})\s*分', content)
    if not score_match:
        score_match = re.search(r'(\d{1,2})[/／]10', content)
    if score_match:
        score = int(score_match.group(1))

    # 提取一句话总结
    summary = ""
    for pat in [
        r'一句话总结\s*\n\s*(.+)',
        r'一句话总结[：:]\s*(.+?)(?:\n|$)',
        r'总结[：:]\s*(.{5,40}?)(?:\n|$)',
    ]:
        m = re.search(pat, content)
        if m:
            summary = m.group(1).strip()
            break

    # 提取成本
    cost = {}
    gpu_match = re.search(r'GPU需求[：:]\s*(.+?)(?:\n|$)', content)
    if gpu_match:
        cost["gpu"] = gpu_match.group(1).strip()

    # 提取避坑
    pitfalls = re.findall(r'⚠️\s*(.+?)(?:\n|$)', content)

    # 提取替代方案
    alternatives = []
    alt_section = re.search(r'替代方案[：:]?\s*\n(.+?)(?:\n#{2,}\s|\n\s*适用|$)', content, re.DOTALL)
    if alt_section:
        alternatives = [line.strip().lstrip('0123456789. ') for line in alt_section.group(1).strip().split('\n') if line.strip()]

    return {
        "verdict": verdict,
        "score": score,
        "one_liner": summary,
        "cost_estimate": cost,
        "pitfalls": pitfalls,
        "alternatives": alternatives,
    }


# === 报告导出 ===

def _export_report(task_id: int, repo_name: str):
    """自动导出完整报告 + Demo 到 output/reports/{repo-name}/"""
    import shutil as _shutil
    output_dir = os.path.join("output", "reports", repo_name.replace("/", "-"))
    os.makedirs(output_dir, exist_ok=True)

    with get_db_ctx() as conn:
        lines = [f"# {repo_name} 分析报告", ""]
        names = {"researcher": "🔍 Researcher", "analyst": "📊 Analyst",
                 "scenario_designer": "🎯 Scenario Designer",
                 "mvp_generator": "🛠️ MVP Generator", "reviewer": "📝 Reviewer"}
        for r in conn.execute("SELECT agent_name, content FROM agent_reports WHERE task_id=? ORDER BY id", (task_id,)).fetchall():
            lines.append(f"## {names.get(r[0], r[0])}")
            lines.append("")
            lines.append(r[1])
            lines.append("")

        ev = conn.execute("SELECT verdict, score, summary FROM evaluations WHERE task_id=?", (task_id,)).fetchone()
        if ev:
            lines.append("## 📋 最终评估")
            lines.append(f"- 标签: {ev[0]}")
            lines.append(f"- 评分: {ev[1]}")
            lines.append(f"- 总结: {ev[2]}")
            lines.append("")

        v = conn.execute("SELECT passed, score, checks_json FROM demo_validations WHERE task_id=?", (task_id,)).fetchone()
        if v:
            lines.append("## 🧪 Demo 验证")
            lines.append(f"- 通过: {'✅' if v[0] else '❌'} (score={v[1]})")
            for c in json.loads(v[2]):
                icon = {"pass": "✅", "fail": "❌", "warn": "⚠️"}.get(c["status"], "?")
                lines.append(f"  {icon} {c['name']}: {c['message']}")
            lines.append("")

        # 运行输出
        run_output_path = os.path.join(output_dir, "demo", "run_output.txt")
        if os.path.exists(run_output_path):
            with open(run_output_path) as f:
                run_output = f.read()
            lines.append("## 📋 运行输出")
            lines.append("```")
            lines.append(run_output[:3000])
            if len(run_output) > 3000:
                lines.append(f"... (截断，共 {len(run_output)} 字符)")
            lines.append("```")
            lines.append("")

        tu = conn.execute("SELECT total_tokens, prompt_tokens, completion_tokens, estimated_cost FROM token_usage WHERE task_id=?", (task_id,)).fetchone()
        if tu:
            lines.append("## 💰 Token 消耗")
            lines.append(f"- Prompt: {tu[0]:,} / Completion: {tu[1]:,} / Total: {tu[2]:,}")
            lines.append(f"- 成本: ¥{tu[3]}")

    with open(os.path.join(output_dir, "report.md"), "w") as f:
        f.write("\n".join(lines))

    demo_src = os.path.join(DEMO_DIR, str(task_id))
    demo_dst = os.path.join(output_dir, "demo")
    if os.path.exists(demo_src):
        if os.path.exists(demo_dst):
            _shutil.rmtree(demo_dst)
        _shutil.copytree(demo_src, demo_dst)

    print(f"📄 报告已导出: {output_dir}/report.md")


def _save_demo_files(task_id: int, content: str) -> list:
    """从 MVP 输出中提取文件并保存"""
    demo_dir = os.path.join(DEMO_DIR, str(task_id))
    os.makedirs(demo_dir, exist_ok=True)

    pattern = r'```(\S+)\s*\n(.*?)```'
    matches = re.findall(pattern, content, re.DOTALL)
    saved = []

    if not matches:
        return saved

    with get_db_ctx() as conn:
        for filename, file_content in matches:
            filename = filename.strip().rstrip(":")
            if not filename or filename.startswith("{") or len(filename) > 100:
                continue

            file_path = os.path.join(demo_dir, filename)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(file_content.strip() + "\n")

            file_type = filename.split(".")[-1] if "." in filename else "unknown"
            conn.execute(
                "INSERT INTO mvp_files (task_id, file_path, file_type) VALUES (?, ?, ?)",
                (task_id, file_path, file_type),
            )
            saved.append(filename)

    return saved


# === 自动修复 ===

def _auto_fix_demo(demo_dir: str, original_content: str, repo_name: str,
                   validation: dict, max_retries: int = 1) -> bool:
    """
    自动修复 Demo：把错误信息 + 原始代码喂回 LLM 重新生成。
    """
    import os as _os
    from crewai import LLM

    # 收集错误信息
    errors = []
    for c in validation["checks"]:
        if c["status"] == "fail":
            errors.append(f"- {c['name']}: {c['message']}")
    if not errors:
        return False

    # 读取当前 app.py
    app_py_path = _os.path.join(demo_dir, "app.py")
    current_code = ""
    if _os.path.exists(app_py_path):
        with open(app_py_path) as f:
            current_code = f.read()

    # 获取真实源码示例
    real_code_hint = ""
    try:
        from config import GITHUB_TOKEN
        headers = {"Accept": "application/vnd.github.raw+json"}
        if GITHUB_TOKEN:
            headers["Authorization"] = f"token {GITHUB_TOKEN}"
        resp = requests.get(
            f"https://api.github.com/repos/{repo_name}/readme",
            headers=headers, timeout=10
        )
        if resp.ok:
            readme = resp.text[:5000]
            code_blocks = re.findall(r'```(?:python|bash)?\n(.*?)```', readme, re.DOTALL)
            if code_blocks:
                real_code_hint = "\n".join(code_blocks[:3])
    except Exception:
        pass

    fix_prompt = f"""你是 Python 代码修复专家。以下 Demo 运行失败了，请修复。

## 项目: {repo_name}
## 运行错误:
{chr(10).join(errors)}

## 当前 app.py:
```python
{current_code}
```

## 真实项目示例:
```python
{real_code_hint or '(无法获取)'}
```

## 要求:
1. 只修复代码，不改变文件结构
2. 修复所有运行错误
3. 如需新依赖，输出 requirements.txt
4. 基于真实 API，禁止编造
5. 输出格式: ```python\\n...``` 和 ```requirements.txt\\n...```

## 常见修复规则:
- Moonshot API: temperature 必须为 1（不支持其他值）
- Moonshot API: 不支持 embedding 模型调用（如 text-embedding-3-small）
- 端口冲突（Address already in use）: 不是代码错误，检查是否是 Web 服务
- sys.meta_path is None: Python shutdown 时的无害错误，不是代码问题

只输出代码，不解释。
"""

    try:
        llm = LLM(
            model=_os.getenv("LLM_MODEL_MVP", "moonshot-v1-32k"),
            api_key=_os.getenv("LLM_API_KEY"),
            base_url=_os.getenv("LLM_API_BASE", "https://api.moonshot.cn/v1"),
        )
        result = llm.call(messages=[{"role": "user", "content": fix_prompt}])
        fixed = str(result)

        pattern = r'```(\S+)\s*\n(.*?)```'
        matches = re.findall(pattern, fixed, re.DOTALL)

        updated = False
        for filename, file_content in matches:
            filename = filename.strip().rstrip(":")
            if not filename or len(filename) > 100:
                continue
            file_path = _os.path.join(demo_dir, filename)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(file_content.strip() + "\n")
            updated = True

        return updated

    except Exception as e:
        print(f"  🔧 修复失败: {str(e)[:200]}")
        return False


# === 成本估算 ===

# 价格表：每 1K tokens（人民币）
_PRICING = {
    "moonshot-v1-8k":  {"prompt": 0.012, "completion": 0.012},
    "moonshot-v1-32k": {"prompt": 0.024, "completion": 0.024},
    "moonshot-v1-128k": {"prompt": 0.060, "completion": 0.060},
    "deepseek-chat":    {"prompt": 0.001, "completion": 0.002},
    "deepseek-coder":   {"prompt": 0.001, "completion": 0.002},
    "gpt-4":            {"prompt": 0.210, "completion": 0.420},
    "gpt-4o":           {"prompt": 0.030, "completion": 0.060},
    "gpt-3.5-turbo":    {"prompt": 0.002, "completion": 0.002},
}


def _estimate_cost(prompt_tokens: int, completion_tokens: int, model: str) -> float:
    """根据模型和 token 数估算成本（人民币）"""
    prices = _PRICING.get(model, _PRICING["moonshot-v1-8k"])
    cost = (prompt_tokens / 1000) * prices["prompt"] + \
           (completion_tokens / 1000) * prices["completion"]
    return round(cost, 4)
