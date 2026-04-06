"""基础测试 — 解析函数 + API 接口"""
import os
import sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.analyzer_service import _parse_evaluation


# === _parse_evaluation 测试 ===

SAMPLE_REPORT = """### 最终工程评估报告

#### 结论标签
[可落地]

#### 评分
8/10

#### 一句话总结
CrewAI 是一个成熟、可部署的 AI 代理框架。

#### 成本估算
- **GPU需求**：中等
- **API成本（月）**：$10-$100

#### 避坑警告
⚠️ API密钥管理不善可能导致泄露
⚠️ 版本兼容性问题

#### 替代方案
1. LangChain
2. AutoGen

#### 适用/不适用场景
适用：多代理协作
不适用：简单单任务
"""


class TestParseEvaluation:
    def test_verdict(self):
        assert _parse_evaluation(SAMPLE_REPORT)["verdict"] == "[可落地]"

    def test_score(self):
        assert _parse_evaluation(SAMPLE_REPORT)["score"] == 8

    def test_summary(self):
        assert "成熟" in _parse_evaluation(SAMPLE_REPORT)["one_liner"]

    def test_pitfalls(self):
        pits = _parse_evaluation(SAMPLE_REPORT)["pitfalls"]
        assert len(pits) == 2
        assert any("密钥" in p for p in pits)

    def test_alternatives(self):
        alts = _parse_evaluation(SAMPLE_REPORT)["alternatives"]
        assert len(alts) >= 1
        assert any("LangChain" in a for a in alts)

    def test_score_slash(self):
        assert _parse_evaluation("评分\n7/10")["score"] == 7

    def test_score_colon(self):
        assert _parse_evaluation("评分: 9 分")["score"] == 9

    def test_no_score(self):
        assert _parse_evaluation("没有评分")["score"] is None

    def test_verdict_watch(self):
        assert _parse_evaluation("[需观望]")["verdict"] == "[需观望]"

    def test_verdict_toy(self):
        assert _parse_evaluation("[玩具级]")["verdict"] == "[玩具级]"

    def test_verdict_theory(self):
        assert _parse_evaluation("[纯理论陷阱]")["verdict"] == "[纯理论陷阱]"

    def test_no_verdict(self):
        assert _parse_evaluation("无结论")["verdict"] == "[需观望]"


# === GitHub Tools 测试 ===

class TestGitHubTools:
    """测试工具初始化（不调用 API）"""

    def test_tools_import(self):
        from tools.github_tools import (
            search_repo, fetch_readme, fetch_issues,
            fetch_releases, fetch_languages, fetch_file, list_repo_tree
        )
        assert search_repo.name == "search_repo"
        assert fetch_file.name == "fetch_file"
        assert list_repo_tree.name == "list_repo_tree"

    def test_tool_descriptions(self):
        from tools.github_tools import fetch_file, list_repo_tree
        assert "文件" in fetch_file.description
        assert "目录" in list_repo_tree.description


# === Agent 创建测试 ===

class TestAgentCreation:
    """测试 Agent 能正常创建"""

    def test_create_researcher(self):
        from agents.researcher import create
        agent = create()
        assert agent.role == "GitHub 项目研究员"

    def test_create_analyst(self):
        from agents.analyst import create
        agent = create()
        assert agent.role == "技术架构分析师"

    def test_create_mvp_generator(self):
        from agents.mvp_generator import create
        agent = create()
        assert agent.role == "MVP Demo 生成工程师"

    def test_create_reviewer(self):
        from agents.reviewer import create
        agent = create()
        assert agent.role == "工程评审专家"

    def test_create_crew(self):
        from agents.crew import create_crew
        crew = create_crew("test/repo")
        assert len(crew.agents) == 5
        assert len(crew.tasks) == 5


# === Demo Validator 测试 ===

class TestDemoValidator:
    """Demo 验证器测试"""

    def test_validate_good_demo(self, tmp_path):
        from services.demo_validator import validate_demo
        demo = tmp_path / "demo"
        demo.mkdir()
        (demo / "app.py").write_text('print("hello")\n')
        (demo / "requirements.txt").write_text("flask>=2.0\n")
        (demo / "Dockerfile").write_text("FROM python:3.10\nCOPY . .\nCMD [\"python\", \"app.py\"]\n")
        (demo / "docker-compose.yml").write_text("services:\n  app:\n    build: .\n")
        (demo / "README.md").write_text("# Demo\n")

        result = validate_demo(str(demo))
        assert result["passed"] is True
        assert result["score"] >= 0.6
        names = [c["name"] for c in result["checks"]]
        assert "文件完整性" in names
        assert "语法检查" in names
        assert "运行验证" in names
        assert "Docker 配置" in names
        assert "环境变量" in names

    def test_validate_missing_files(self, tmp_path):
        from services.demo_validator import validate_demo
        demo = tmp_path / "demo"
        demo.mkdir()
        (demo / "app.py").write_text('print("hi")\n')

        result = validate_demo(str(demo))
        assert result["passed"] is False

    def test_validate_syntax_error(self, tmp_path):
        from services.demo_validator import validate_demo
        demo = tmp_path / "demo"
        demo.mkdir()
        (demo / "app.py").write_text('def broken(\n')
        (demo / "requirements.txt").write_text("flask\n")
        (demo / "Dockerfile").write_text("FROM python:3.10\nCMD [\"python\", \"app.py\"]\n")
        (demo / "docker-compose.yml").write_text("services:\n  app:\n    build: .\n")
        (demo / "README.md").write_text("# Demo\n")

        result = validate_demo(str(demo))
        assert result["passed"] is False
        syntax_check = next(c for c in result["checks"] if c["name"] == "语法检查")
        assert syntax_check["status"] == "fail"

    def test_env_var_detection(self, tmp_path):
        from services.demo_validator import validate_demo, _detect_env_vars
        code = '''
import os
key = os.getenv("OPENAI_API_KEY")
db = os.getenv("DATABASE_URL", "sqlite:///default.db")
path = os.environ["HOME"]
'''
        vars_found = _detect_env_vars(code)
        assert "OPENAI_API_KEY" in vars_found
        assert "DATABASE_URL" in vars_found
        assert "HOME" not in vars_found  # 在 skip 列表中
