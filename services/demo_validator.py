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
    2. requirements.txt 中的包是否真实存在
    3. Python 语法检查
    4. pip install 是否成功（dry-run）
    
    返回: {
        "passed": bool,
        "checks": [{"name": str, "status": "pass/fail/warn", "message": str}],
        "score": float  (0-1)
    }
    """
    checks = []
    score = 0.0
    total = 4.0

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
    app_py = os.path.join(demo_dir, "app.py")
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
                # 提取错误行
                err = result.stderr.strip().split('\n')[-1] if result.stderr else "未知错误"
                checks.append({"name": "语法检查", "status": "fail", "message": err})
        except Exception as e:
            checks.append({"name": "语法检查", "status": "warn", "message": str(e)})
    else:
        checks.append({"name": "语法检查", "status": "fail", "message": "app.py 不存在"})

    # 3. requirements.txt 依赖检查（pip install --dry-run）
    req_txt = os.path.join(demo_dir, "requirements.txt")
    if os.path.exists(req_txt):
        packages = _parse_requirements(req_txt)
        if not packages:
            checks.append({"name": "依赖检查", "status": "warn", "message": "requirements.txt 为空"})
            score += 0.5
        else:
            # 用临时 venv 测试安装
            try:
                install_ok, msg = _dry_install(packages, timeout)
                if install_ok:
                    checks.append({"name": "依赖检查", "status": "pass", "message": f"{len(packages)} 个包可安装: {', '.join(packages[:5])}"})
                    score += 1.0
                else:
                    checks.append({"name": "依赖检查", "status": "fail", "message": msg})
            except Exception as e:
                checks.append({"name": "依赖检查", "status": "warn", "message": f"安装检查超时或失败: {str(e)[:100]}"})
    else:
        checks.append({"name": "依赖检查", "status": "fail", "message": "requirements.txt 不存在"})

    # 4. Docker 配置检查
    dockerfile = os.path.join(demo_dir, "Dockerfile")
    compose = os.path.join(demo_dir, "docker-compose.yml")
    docker_issues = []
    if os.path.exists(dockerfile):
        content = open(dockerfile).read()
        if "FROM" not in content:
            docker_issues.append("Dockerfile 缺少 FROM 指令")
        if "COPY" not in content and "ADD" not in content:
            docker_issues.append("Dockerfile 缺少 COPY/ADD 指令")
        if "CMD" not in content and "ENTRYPOINT" not in content:
            docker_issues.append("Dockerfile 缺少 CMD/ENTRYPOINT")
    else:
        docker_issues.append("Dockerfile 不存在")

    if os.path.exists(compose):
        content = open(compose).read()
        if "services:" not in content:
            docker_issues.append("docker-compose.yml 缺少 services")
    else:
        docker_issues.append("docker-compose.yml 不存在")

    if not docker_issues:
        checks.append({"name": "Docker 配置", "status": "pass", "message": "Dockerfile + docker-compose.yml 格式正确"})
        score += 1.0
    else:
        checks.append({"name": "Docker 配置", "status": "fail", "message": "; ".join(docker_issues)})

    passed = score >= 3.0
    return {
        "passed": passed,
        "score": round(score / total, 2),
        "checks": checks,
    }


def _parse_requirements(req_path: str) -> list:
    """解析 requirements.txt，返回包名列表"""
    packages = []
    with open(req_path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            # 提取包名（去掉版本号）
            match = re.match(r'^([a-zA-Z0-9_-]+)', line)
            if match:
                packages.append(match.group(1))
    return packages


def _dry_install(packages: list, timeout: int = 60) -> tuple:
    """在临时 venv 中 dry-run 安装，检查包是否存在"""
    tmp_dir = tempfile.mkdtemp(prefix="demo_validate_")
    try:
        venv_dir = os.path.join(tmp_dir, "venv")
        subprocess.run(["python3", "-m", "venv", venv_dir], capture_output=True, timeout=30)
        pip = os.path.join(venv_dir, "bin", "pip")

        result = subprocess.run(
            [pip, "install", "--dry-run", "--quiet"] + packages,
            capture_output=True, text=True, timeout=timeout
        )
        if result.returncode == 0:
            return True, ""
        else:
            err = result.stderr.strip()
            # 提取关键错误
            if "Could not find" in err:
                pkg = re.search(r"Could not find a version that satisfies the requirement (\S+)", err)
                msg = f"包不存在: {pkg.group(1) if pkg else 'unknown'}"
            else:
                msg = err.split('\n')[-1][:200]
            return False, msg
    except subprocess.TimeoutExpired:
        return False, f"安装检查超时 ({timeout}s)"
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
