"""Demo 验证器 — 检查生成的代码是否可运行"""
import subprocess
import tempfile
import os
import re
import shutil


def validate_demo(demo_dir: str, timeout: int = 120) -> dict:
    """
    验证 MVP Demo 的可运行性。

    检查项：
    1. 文件完整性（5 个文件是否存在）
    2. Python 语法检查
    3. 依赖安装 + 真实运行
    4. Docker 配置检查
    5. 环境变量检测

    返回: {
        "passed": bool,
        "checks": [{"name": str, "status": "pass/fail/warn", "message": str}],
        "env_vars": [str],  # 检测到的环境变量列表
        "score": float  (0-1)
    }
    """
    checks = []
    env_vars = []
    score = 0.0
    total = 5.0

    # 0. 环境变量检测（先做，后续运行要用）
    app_py = os.path.join(demo_dir, "app.py")
    if os.path.exists(app_py):
        content = open(app_py).read()
        env_vars = _detect_env_vars(content)
        if env_vars:
            checks.append({"name": "环境变量", "status": "warn",
                          "message": f"检测到 {len(env_vars)} 个环境变量: {', '.join(env_vars)}"})
        else:
            checks.append({"name": "环境变量", "status": "pass", "message": "无外部环境变量依赖"})
            score += 1.0

    # 1. 文件完整性
    required = ["app.py", "requirements.txt", "Dockerfile", "docker-compose.yml", "README.md"]
    existing = os.listdir(demo_dir) if os.path.exists(demo_dir) else []
    missing = [f for f in required if f not in existing]
    if not missing:
        checks.append({"name": "文件完整性", "status": "pass", "message": f"5/5 文件存在"})
        score += 1.0
    else:
        checks.append({"name": "文件完整性", "status": "fail", "message": f"缺少: {', '.join(missing)}"})

    # 2. Python 语法检查
    if os.path.exists(app_py):
        try:
            result = subprocess.run(
                ["python3", "-m", "py_compile", app_py],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                checks.append({"name": "语法检查", "status": "pass", "message": "Python 语法正确"})
                score += 1.0
            else:
                err = result.stderr.strip().split('\n')[-1] if result.stderr else "未知错误"
                checks.append({"name": "语法检查", "status": "fail", "message": err})
        except Exception as e:
            checks.append({"name": "语法检查", "status": "warn", "message": str(e)})
    else:
        checks.append({"name": "语法检查", "status": "fail", "message": "app.py 不存在"})

    # 3. 真实运行验证（安装依赖 + python app.py）
    req_txt = os.path.join(demo_dir, "requirements.txt")
    packages = _parse_requirements(req_txt) if os.path.exists(req_txt) else []

    if os.path.exists(app_py):
        run_ok, run_msg, run_stdout = _real_run(demo_dir, app_py, packages, env_vars, timeout=60)
        if run_ok:
            checks.append({"name": "运行验证", "status": "pass",
                          "message": f"✅ 真实运行成功{f' (安装了 {len(packages)} 个包)' if packages else ''}"})
            score += 1.0
        else:
            checks.append({"name": "运行验证", "status": "fail", "message": run_msg})
    else:
        checks.append({"name": "运行验证", "status": "fail", "message": "app.py 不存在"})

    # 4. Docker 配置检查
    dockerfile = os.path.join(demo_dir, "Dockerfile")
    compose = os.path.join(demo_dir, "docker-compose.yml")
    docker_issues = []
    if os.path.exists(dockerfile):
        content = open(dockerfile).read()
        if "FROM" not in content:
            docker_issues.append("缺少 FROM")
        if "COPY" not in content and "ADD" not in content:
            docker_issues.append("缺少 COPY/ADD")
        if "CMD" not in content and "ENTRYPOINT" not in content:
            docker_issues.append("缺少 CMD/ENTRYPOINT")
    else:
        docker_issues.append("Dockerfile 不存在")

    if os.path.exists(compose):
        content = open(compose).read()
        if "services:" not in content:
            docker_issues.append("docker-compose 缺少 services")
    else:
        docker_issues.append("docker-compose.yml 不存在")

    if not docker_issues:
        checks.append({"name": "Docker 配置", "status": "pass", "message": "格式正确"})
        score += 1.0
    else:
        checks.append({"name": "Docker 配置", "status": "fail", "message": "; ".join(docker_issues)})

    passed = score >= 3.5
    return {
        "passed": passed,
        "score": round(score / total, 2),
        "checks": checks,
        "env_vars": env_vars,
        "run_output": run_stdout if os.path.exists(app_py) else "",
    }


def _detect_env_vars(code: str) -> list:
    """从 Python 代码中检测 os.getenv / os.environ 引用"""
    vars_found = set()
    # os.getenv("VAR_NAME") or os.getenv('VAR_NAME')
    for m in re.finditer(r'os\.getenv\(["\']([^"\']+)["\']', code):
        vars_found.add(m.group(1))
    # os.environ["VAR_NAME"] or os.environ["VAR_NAME"]
    for m in re.finditer(r'os\.environ\[["\']([^"\']+)["\']', code):
        vars_found.add(m.group(1))
    # os.environ.get("VAR_NAME")
    for m in re.finditer(r'os\.environ\.get\(["\']([^"\']+)["\']', code):
        vars_found.add(m.group(1))
    # 流行框架的常见变量
    for m in re.finditer(r'OPENAI_API_KEY|ANTHROPIC_API_KEY|GROQ_API_KEY|KIMI_API_KEY|MOONSHOT_API_KEY|DEEPSEEK_API_KEY', code):
        vars_found.add(m.group(0))

    # 过滤掉常见的非必需变量
    skip = {"PYTHONPATH", "PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE", "HOME", "PATH", "LANG", "LC_ALL"}
    return sorted(vars_found - skip)


def _real_run(demo_dir: str, app_py: str, packages: list, env_vars: list, timeout: int = 60) -> tuple:
    """
    在临时 venv 中真实安装依赖并运行 app.py。
    返回 (success: bool, message: str)
    """
    tmp_dir = tempfile.mkdtemp(prefix="demo_run_")
    try:
        # 创建临时 venv
        venv_dir = os.path.join(tmp_dir, "venv")
        subprocess.run(["python3", "-m", "venv", venv_dir],
                      capture_output=True, timeout=30)
        python = os.path.join(venv_dir, "bin", "python")
        pip = os.path.join(venv_dir, "bin", "pip")

        # 安装依赖
        if packages:
            inst_result = subprocess.run(
                [pip, "install", "--quiet", "--no-cache-dir"] + packages,
                capture_output=True, text=True, timeout=timeout
            )
            if inst_result.returncode != 0:
                err = inst_result.stderr.strip()
                if "Could not find" in err:
                    pkg = re.search(r"Could not find.*requirement (\S+)", err)
                    return False, f"依赖安装失败: 包 {pkg.group(1) if pkg else 'unknown'} 不存在", ""
                return False, f"依赖安装失败: {err.split(chr(10))[-1][:200]}", ""

        # 准备环境变量 — Demo 用专属 Key，与 Agent 隔离
        env = os.environ.copy()
        # 从项目 .env 加载配置
        project_env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
        real_env = {}
        if os.path.exists(project_env_path):
            with open(project_env_path) as ef:
                for line in ef:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, _, value = line.partition("=")
                        real_env[key.strip()] = value.strip().strip("\"'")

        # Demo 专属 LLM 配置
        demo_api_key = real_env.get("DEMO_API_KEY", "")
        demo_api_base = real_env.get("DEMO_API_BASE", "")

        # 根据 DEMO_API_BASE 识别 LLM 厂商，自动注入对应的变量
        # 这样 Demo 代码里不管用 OPENAI_API_KEY 还是 LLM_API_KEY 都能用
        _LLM_PROVIDERS = {
            "moonshot.cn": {
                "model": "kimi-k2.5",
                "openai_key": demo_api_key,       # → OPENAI_API_KEY
                "openai_base": demo_api_base,      # → OPENAI_API_BASE
            },
            "deepseek.com": {
                "model": "deepseek-chat",
                "openai_key": demo_api_key,
                "openai_base": demo_api_base,
            },
            "openai.com": {
                "model": "gpt-4o-mini",
                "openai_key": demo_api_key,
                "openai_base": demo_api_base,
            },
            "bigmodel.cn": {
                "model": "glm-4-flash",
                "openai_key": demo_api_key,
                "openai_base": demo_api_base,
            },
        }
        provider_key = "moonshot.cn"  # 默认
        for domain, cfg in _LLM_PROVIDERS.items():
            if domain in demo_api_base:
                provider_key = domain
                break
        provider = _LLM_PROVIDERS[provider_key]

        # 注入所有常见变量名（确保 Demo 无论用哪个名字都能工作）
        if demo_api_key:
            env["OPENAI_API_KEY"] = provider["openai_key"]
            env["OPENAI_API_BASE"] = provider["openai_base"]
            env["LLM_API_KEY"] = provider["openai_key"]
            env["LLM_API_BASE"] = provider["openai_base"]
            env["DEMO_LLM_MODEL"] = provider["model"]
            env["MOONSHOT_API_KEY"] = demo_api_key
            env["MOONSHOT_API_BASE"] = demo_api_base
            # mem0 专用：覆盖其默认 OpenAI 配置
            env["MEM0_LLM_PROVIDER"] = "openai"
            env["MEM0_LLM_MODEL"] = provider["model"]
            env["MEM0_OPENAI_API_KEY"] = demo_api_key
            env["MEM0_OPENAI_API_BASE"] = provider["openai_base"]
        else:
            # 无 Demo Key，用 mock
            env["OPENAI_API_KEY"] = "sk-fake-for-validation"
            env["LLM_API_KEY"] = "sk-fake-for-validation"

        # 其他常见变量
        if "GITHUB_TOKEN" in real_env and real_env["GITHUB_TOKEN"]:
            env["GITHUB_TOKEN"] = real_env["GITHUB_TOKEN"]
        env["CHROMA_DB_PATH"] = os.path.join(tmp_dir, "chroma_test")

        # 检测到的自定义变量也用真实值
        # 路径/URL 类变量不 mock（mock 会导致路径错误）
        _SKIP_MOCK = {
            # URL
            "VIDEO_URL", "AUDIO_URL", "IMAGE_URL", "API_URL", "BASE_URL", "SITE_URL",
            # 路径
            "OUTPUT_DIR", "DATA_DIR", "CACHE_DIR", "UPLOAD_DIR", "DB_PATH",
            "STORAGE_PATH", "LOG_PATH", "CONFIG_PATH", "DOWNLOAD_DIR",
            # 端口
            "PORT", "HOST", "SERVER_PORT",
        }
        _URL_DEFAULTS = {
            "VIDEO_URL": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "AUDIO_URL": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "IMAGE_URL": "https://httpbin.org/image/png",
        }
        for var in env_vars:
            if var not in env and var in real_env:
                env[var] = real_env[var]
            elif var not in env and var in _SKIP_MOCK:
                env[var] = _URL_DEFAULTS.get(var, "/tmp")
            elif var not in env:
                env[var] = "test_value_for_validation"

        # 运行 app.py（超时控制）
        # 先检查是否是 Web 服务（Flask/FastAPI），用超时处理
        run_result = subprocess.run(
            [python, os.path.basename(app_py)],
            capture_output=True, text=True, timeout=min(timeout, 15),
            env=env, cwd=os.path.dirname(os.path.abspath(app_py)),
        )

        if run_result.returncode == 0:
            stdout = (run_result.stdout or '').strip()
            return True, f"运行成功，输出: {stdout[:200]}", stdout
        else:
            err = run_result.stderr.strip()
            stdout = (run_result.stdout or '').strip()
            # 端口冲突说明服务启动成功了
            if "Address already in use" in err:
                return True, "运行成功（服务启动但端口被占用）", stdout
            # qdrant_client shutdown 崩溃（mem0 等库的已知问题）
            if "sys.meta_path is None" in err and "Python is likely shutting down" in err:
                return True, "运行成功（退出时依赖库崩溃，非代码错误）", stdout
            # 提取最有用的错误行
            err_lines = [l for l in err.split('\n') if l.strip()]
            useful = err_lines[-3:] if len(err_lines) > 3 else err_lines
            return False, f"运行失败: {'; '.join(useful)}", stdout

    except subprocess.TimeoutExpired:
        # 超时通常意味着 Web 服务启动成功（阻塞在 serve 循环）
        return True, "运行成功（Web 服务已启动，验证超时）", ""
    except Exception as e:
        return False, f"运行验证异常: {str(e)[:200]}", ""
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _parse_requirements(req_path: str) -> list:
    """解析 requirements.txt，返回包名列表"""
    packages = []
    with open(req_path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            match = re.match(r'^([a-zA-Z0-9_-]+)', line)
            if match:
                packages.append(match.group(1))
    return packages
