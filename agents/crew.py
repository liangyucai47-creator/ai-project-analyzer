"""CrewAI Crew 编排 — 4 Agent 流水线"""
import os
from crewai import Task, Crew, Process
from agents.researcher import create as create_researcher
from agents.analyst import create as create_analyst
from agents.mvp_generator import create as create_mvp_generator
from agents.reviewer import create as create_reviewer
from tools.github_tools import (
    search_repo, fetch_readme, fetch_issues, fetch_releases, fetch_languages,
    fetch_file, list_repo_tree
)


def create_crew(repo_name: str) -> Crew:
    """创建 CrewAI 流水线"""

    researcher = create_researcher()
    analyst = create_analyst()
    mvp_generator = create_mvp_generator()
    reviewer = create_reviewer()

    # Task 1: 研究员搜集信息（带工具）
    research_task = Task(
        description=f"""搜集 GitHub 项目 {repo_name} 的完整信息。
        
        请使用可用工具获取以下数据：
        1. 基础仓库信息（star/fork/license等）
        2. README 内容
        3. 最近 20 个 Issue
        4. 最近 5 个 Release
        5. 语言构成
        
        输出结构化报告，包含：
        - 仓库名称、描述、star/fork/license
        - 语言构成和技术栈
        - 最近 issue 摘要
        - release 活跃度
        - README 中的快速开始信息
        """,
        agent=researcher,
        expected_output="结构化的项目信息报告",
        tools=[search_repo, fetch_readme, fetch_issues, fetch_releases, fetch_languages],
    )

    # Task 2: 分析师评估
    analysis_task = Task(
        description=f"""基于研究员的 {repo_name} 项目报告，进行深度技术分析。
        
        分析以下维度：
        1. 技术栈组成（语言、框架、数据库、AI依赖）
        2. 依赖复杂度（1-5分）
        3. 部署难度（低/中/高），是否需要 GPU
        4. 预估环境搭建时间
        5. 潜在风险区域
        """,
        agent=analyst,
        expected_output="技术分析报告",
    )

    # Task 3: MVP 生成（带工具，可读取真实源码）
    mvp_task = Task(
        description=f"""基于研究员和分析师的报告，为 {repo_name} 生成最小可运行 Demo。
        
        ⚠️ 重要：你必须先使用 fetch_file 和 list_repo_tree 工具阅读项目的真实代码！
        不要凭记忆猜测 API，必须从以下文件中获取真实用法：
        1. 用 list_repo_tree 查看 examples/ 或 quickstart/ 目录
        2. 用 fetch_file 读取 README 中的快速开始示例
        3. 用 fetch_file 读取 pyproject.toml 或 setup.py 获取真实依赖
        
        生成以下文件（每个文件用 ```filename\\n...``` 包裹）：
        1. app.py — 核心示例代码（不超过100行，必须基于真实 API）
        2. requirements.txt — 精简依赖（从 pyproject.toml 提取核心依赖）
        3. Dockerfile — 容器化配置
        4. docker-compose.yml — 一键启动
        5. README.md — Demo 运行说明（中文）
        
        原则：
        - 代码必须基于你用工具读到的真实 API，禁止编造不存在的类/方法
        - 只展示项目最核心的功能调用
        - API Key 通过环境变量传入
        - 包含中文注释
        - 能 docker-compose up 一键跑通
        """,
        agent=mvp_generator,
        expected_output="MVP Demo 代码（多文件格式）",
        tools=[fetch_file, list_repo_tree],
    )

    # Task 4: 评审员综合评估
    review_task = Task(
        description=f"""综合研究员、分析师和 MVP 工程师的三份报告，对 {repo_name} 进行最终工程评估。
        
        必须包含：
        1. 结论标签：[可落地]/[需观望]/[玩具级]/[纯理论陷阱]
        2. 评分：1-10分
        3. 一句话总结（30字以内）
        4. 成本估算（GPU/API/基础设施）
        5. 避坑警告（至少2个，⚠️标记）
        6. 替代方案（1-3个）
        7. 适用/不适用场景
        8. MVP Demo 可运行性评估
        """,
        agent=reviewer,
        expected_output="最终工程评估报告",
    )

    crew = Crew(
        agents=[researcher, analyst, mvp_generator, reviewer],
        tasks=[research_task, analysis_task, mvp_task, review_task],
        process=Process.sequential,
        verbose=True,
    )

    return crew
