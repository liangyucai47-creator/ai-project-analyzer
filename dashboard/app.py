"""Streamlit 管理面板"""
import sys
import os
import streamlit as st
import pandas as pd
import zipfile
import tempfile

# 将项目根目录加入路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

from models.database import init_db, get_db_ctx
from config import FLASK_PORT

API_BASE = f"http://localhost:{FLASK_PORT}/api"

st.set_page_config(page_title="AI 项目分析团队", page_icon="🔍", layout="wide")

# 初始化数据库
init_db()

st.title("🔍 GitHub 项目 Demo 轻实现和测评")
st.caption("输入仓库名 → 自动生成可运行 Demo + 工程落地评分 | CrewAI 4 Agent 流水线")

# === 项目对比 ===
with st.expander("📊 项目对比（2-5 个仓库）"):
    compare_input = st.text_area(
        "输入多个仓库（每行一个）",
        placeholder="crewAIInc/crewAI\nlangchain-ai/langchain\nmicrosoft/autogen",
        height=120
    )
    if st.button("开始对比", key="compare_btn"):
        repos = [r.strip() for r in compare_input.strip().split('\n') if r.strip()]
        if len(repos) < 2:
            st.warning("至少需要 2 个仓库")
        elif len(repos) > 5:
            st.warning("最多支持 5 个仓库")
        else:
            from services.analyzer_service import run_analysis
            import pandas as pd
            progress = st.progress(0, text="分析中...")
            rows = []
            for i, repo in enumerate(repos):
                progress.progress((i + 1) / len(repos), text=f"正在分析 {repo}...")
                try:
                    tid = run_analysis(repo)
                    with get_db_ctx() as conn:
                        ev = conn.execute("SELECT verdict, score, summary FROM evaluations WHERE task_id=?", (tid,)).fetchone()
                        tu = conn.execute("SELECT total_tokens, estimated_cost FROM token_usage WHERE task_id=?", (tid,)).fetchone()
                        val = conn.execute("SELECT passed FROM demo_validations WHERE task_id=?", (tid,)).fetchone()
                    rows.append({
                        "仓库": repo,
                        "评分": dict(ev)["score"] if ev else "N/A",
                        "标签": dict(ev)["verdict"] if ev else "N/A",
                        "总结": dict(ev)["summary"] if ev else "N/A",
                        "Demo可运行": "✅" if val and dict(val)["passed"] else "❌",
                        "成本(¥)": f'{dict(tu)["estimated_cost"]:.4f}' if tu else "N/A",
                        "Token": dict(tu)["total_tokens"] if tu else 0,
                    })
                except Exception as e:
                    rows.append({"仓库": repo, "评分": "❌", "标签": "失败", "总结": str(e)[:100], "Demo可运行": "N/A", "成本(¥)": "N/A", "Token": 0})
            progress.empty()
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            progress.progress(1.0, text="对比完成")

# === 分析入口 ===
st.header("🎯 分析新项目")
col1, col2 = st.columns([3, 1])
with col1:
    repo_name = st.text_input("GitHub 仓库", placeholder="例如: langchain-ai/langchain")
with col2:
    st.markdown("<br>", unsafe_allow_html=True)
    analyze_btn = st.button("开始分析", type="primary", use_container_width=True)

if analyze_btn and repo_name:
    # 异步启动分析
    from services.task_executor import start_analysis
    task_id = start_analysis(repo_name)

    # 实时显示进度
    from services.task_executor import get_task_queue, cleanup_task
    q = get_task_queue(task_id)

    if q:
        progress_placeholder = st.empty()
        with progress_placeholder.container():
            st.info(f"🔄 正在分析 {repo_name}...")

        while True:
            try:
                event = q.get(timeout=120)
            except Exception:
                break

            if event is None:
                break

            with progress_placeholder.container():
                if event["type"] == "status":
                    st.code(f"🤖 {event['agent']}: {event['message']}")
                elif event["type"] == "done":
                    st.success(f"✅ 分析完成！任务 #{event['task_id']}")
                elif event["type"] == "error":
                    st.error(f"❌ {event['message']}")

        cleanup_task(task_id)
        st.rerun()

elif analyze_btn and not repo_name:
    st.warning("请输入仓库名称")

# === 统计面板 ===
st.header("📊 统计概览")
with get_db_ctx() as conn:
    total = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    done = conn.execute("SELECT COUNT(*) FROM tasks WHERE status='done'").fetchone()[0]
    failed = conn.execute("SELECT COUNT(*) FROM tasks WHERE status='failed'").fetchone()[0]
    verdicts = conn.execute("SELECT verdict, COUNT(*) as cnt FROM evaluations GROUP BY verdict").fetchall()

c1, c2, c3 = st.columns(3)
c1.metric("总任务数", total)
c2.metric("已完成", done)
c3.metric("失败", failed)

if verdicts:
    vdict = {dict(v)["verdict"]: dict(v)["cnt"] for v in verdicts}
    st.bar_chart(vdict)

# Token 成本汇总
with get_db_ctx() as conn:
    ts = conn.execute("""
        SELECT SUM(total_tokens) as total_tokens, SUM(estimated_cost) as total_cost,
               SUM(successful_requests) as total_requests
        FROM token_usage
    """).fetchone()

if ts and (ts["total_tokens"] or 0) > 0:
    st.subheader("💰 Token 用量汇总")
    c_t1, c_t2, c_t3 = st.columns(3)
    c_t1.metric("累计 Token", f"{ts['total_tokens'] or 0:,}")
    c_t2.metric("累计成本", f"¥{ts['total_cost'] or 0:.4f}")
    c_t3.metric("API 请求", f"{ts['total_requests'] or 0:,}")

# === 任务列表 ===
st.header("📋 任务列表")
with get_db_ctx() as conn:
    tasks = [dict(r) for r in conn.execute(
        "SELECT id, repo_name, status, created_at, finished_at FROM tasks ORDER BY id DESC"
    ).fetchall()]

if not tasks:
    st.info("暂无分析任务，输入仓库名称开始分析")
else:
    for task in tasks:
        status_emoji = {
            "pending": "⏳", "running": "🔄", "done": "✅", "failed": "❌"
        }.get(task["status"], "❓")

        with st.expander(f"{status_emoji} #{task['id']} {task['repo_name']} — {task['status']}"):
            with get_db_ctx() as conn:
                reports = [dict(r) for r in conn.execute(
                    "SELECT agent_name, content, duration_sec FROM agent_reports WHERE task_id = ? ORDER BY id",
                    (task["id"],),
                ).fetchall()]

                evaluation = conn.execute(
                    "SELECT * FROM evaluations WHERE task_id = ?", (task["id"],)
                ).fetchone()

            if reports:
                agent_labels = {
                    "researcher": "🔍 研究员",
                    "analyst": "📊 分析师",
                    "mvp_generator": "🛠️ MVP 工程师",
                    "reviewer": "📝 评审专家",
                }
                tabs = st.tabs([agent_labels.get(r["agent_name"], r["agent_name"]) for r in reports])
                for tab, r in zip(tabs, reports):
                    with tab:
                        st.markdown(r["content"])
                        if r.get("duration_sec"):
                            st.caption(f"耗时: {r['duration_sec']:.1f}s")

            if evaluation:
                ev = dict(evaluation)
                st.divider()
                st.subheader("📋 最终评估")

                col_a, col_b = st.columns(2)
                col_a.metric("结论", ev.get("verdict", "N/A"))
                col_b.metric("评分", f"{ev.get('score', 'N/A')}/10")

                if ev.get("summary"):
                    st.info(f"💡 {ev['summary']}")

                if ev.get("pitfalls"):
                    import json
                    pitfalls = json.loads(ev["pitfalls"]) if isinstance(ev["pitfalls"], str) else ev["pitfalls"]
                    if pitfalls:
                        st.warning("⚠️ 避坑警告:\n" + "\n".join(f"- {p}" for p in pitfalls))

                if ev.get("alternatives"):
                    import json
                    alts = json.loads(ev["alternatives"]) if isinstance(ev["alternatives"], str) else ev["alternatives"]
                    if alts:
                        st.caption("🔄 替代方案: " + " | ".join(alts))

            # Demo 验证结果
            with get_db_ctx() as conn:
                validation = conn.execute(
                    "SELECT passed, score, checks_json FROM demo_validations WHERE task_id = ?",
                    (task["id"],),
                ).fetchone()

            if validation:
                vd = dict(validation)
                st.divider()
                val_passed = vd["passed"]
                st.subheader("🧪 Demo 验证")

                col_v1, col_v2 = st.columns(2)
                if val_passed:
                    col_v1.metric("验证状态", "✅ 通过")
                else:
                    col_v1.metric("验证状态", "❌ 未通过")
                col_v2.metric("验证评分", f"{vd['score']*100:.0f}%")

                if vd.get("checks_json"):
                    import json
                    checks = json.loads(vd["checks_json"])
                    for c in checks:
                        icon = {"pass": "✅", "fail": "❌", "warn": "⚠️"}.get(c["status"], "❓")
                        st.markdown(f"{icon} **{c['name']}**: {c['message']}")

            # Token 用量
            with get_db_ctx() as conn:
                tu = conn.execute(
                    "SELECT model, total_tokens, prompt_tokens, completion_tokens, successful_requests, estimated_cost FROM token_usage WHERE task_id = ?",
                    (task["id"],),
                ).fetchone()

            if tu:
                st.divider()
                st.subheader("💰 Token 用量")
                col_t1, col_t2, col_t3, col_t4 = st.columns(4)
                col_t1.metric("模型", dict(tu)["model"])
                col_t2.metric("总 Token", f"{dict(tu)['total_tokens']:,}")
                col_t3.metric("请求数", dict(tu)["successful_requests"])
                col_t4.metric("估算成本", f"¥{dict(tu)['estimated_cost']:.4f}")

            # 下载 Demo
            demo_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "storage", "demos", str(task["id"])
            )
            if os.path.exists(demo_path):
                # 打包为 ZIP
                zip_buf = tempfile.SpooledTemporaryFile()
                with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                    for root, dirs, files in os.walk(demo_path):
                        for file in files:
                            file_path = os.path.join(root, file)
                            arcname = os.path.relpath(file_path, demo_path)
                            zf.write(file_path, arcname)
                zip_buf.seek(0)

                st.download_button(
                    "📥 下载 MVP Demo (ZIP)",
                    data=zip_buf,
                    file_name=f"demo-{task['id']}.zip",
                    mime="application/zip",
                )
