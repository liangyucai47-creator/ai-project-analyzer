"""CrewAI Crew 编排 — 5 Agent 流水线（含场景设计）"""
import os
from crewai import Task, Crew, Process
from agents.researcher import create as create_researcher
from agents.analyst import create as create_analyst
from agents.scenario_designer import get_scenario_designer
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
    scenario_designer = get_scenario_designer()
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
        6. 项目核心能力提取（1-3个，这个项目最擅长干什么）
        """,
        agent=analyst,
        expected_output="技术分析报告（含核心能力提取）",
    )

    # Task 3: 场景设计师 — 设计验证场景
    scenario_task = Task(
        description=f"""基于研究员和分析师对 {repo_name} 的报告，设计一个最小可验证的应用场景。
        
        你的任务是：
        1. 从报告中提取项目的核心能力（1-3个）
        2. 设计一个5分钟内可验证的简单应用场景
        3. 场景必须能验证项目的核心价值，而不是简单演示API
        
        要求：
        - 场景要有实际意义（模拟真实使用场景，不是"调用5个API"）
        - 定义清晰的用户故事（作为X，我想要Y，以便Z）
        - 定义明确的成功标准（怎么判断场景跑通了）
        - 考虑外部依赖，尽量不需要付费API（或可用mock）
        - 输出格式化的场景规格文档
        
        不要只是罗列API用法，要设计一个连贯的故事线。
        """,
        agent=scenario_designer,
        expected_output="场景规格文档（含用户故事、验证流程、成功标准）",
    )

    # Task 4: MVP 生成（带工具，基于场景设计）
    mvp_task = Task(
        description=f"""基于研究员、分析师和场景设计师的报告，为 {repo_name} 生成最小可运行 Demo。
        
        ⚠️ 核心原则：严格按照场景设计师定义的场景来写代码，不要自己发明场景！
        
        你必须：
        1. 先使用 fetch_file 和 list_repo_tree 工具阅读项目的真实代码
        2. 从真实代码中获取 API 用法（不要凭记忆猜测）
        3. 按场景设计师定义的流程编写 Demo
        
        具体步骤：
        1. 用 list_repo_tree 查看 examples/ 或 quickstart/ 目录结构
        2. 用 fetch_file 读取 README 中的快速开始示例
        3. 用 fetch_file 读取核心模块的源码（如 __init__.py）
        
        生成以下文件（每个文件用 ```filename\\n...``` 包裹）：
        1. app.py — 按场景规格实现的代码（不超过150行）
        2. requirements.txt — 精简依赖
        3. Dockerfile — 容器化配置
        4. docker-compose.yml — 一键启动（如需外部服务）
        5. README.md — Demo 运行说明（中文）
        
        原则：
        - 代码必须基于真实 API，禁止编造
        - 严格遵循场景规格文档定义的流程
        - 包含中文注释
        - 必须包含 Token 统计功能：统计 LLM API 调用的 token 消耗，结束时打印汇总
        - LLM 调用方式：
          a. 使用 openai 库的 OpenAI 客户端（所有主流 LLM 都兼容 OpenAI API 格式）
          b. API Key: os.getenv("LLM_API_KEY") 或 os.getenv("OPENAI_API_KEY")
          c. API Base: os.getenv("LLM_API_BASE")（如 https://api.moonshot.cn/v1）
          d. 模型名: os.getenv("DEMO_LLM_MODEL")（运行时自动注入正确模型名）
             或根据 LLM_API_BASE 自行判断：
             - moonshot.cn → "kimi-k2.5"
             - deepseek.com → "deepseek-chat"
             - openai.com → "gpt-4o-mini"
             - bigmodel.cn → "glm-4-flash"
          e. 如果项目本身内置了 LLM 调用（如 mem0），它也会自动使用注入的变量
          f. ⚠️ Moonshot API 的 temperature 必须为 1（不支持其他值）
          g. 所有 LLM API 调用必须包裹在 try/except 中，失败时打印错误并降级为 mock 数据
             （不要让 Demo 因 LLM 调用失败而整体崩溃）
             降级示例：
             ```python
             try:
                 response = client.chat.completions.create(...)
                 result = response.choices[0].message.content
             except Exception as e:
                 print(f"⚠️ LLM 调用失败: {{e}}，使用 mock 数据")
                 result = "[mock] 这是模拟的 LLM 响应"
             ```
        - 如果场景不需要 LLM（纯本地计算），则在 README 中说明无需 LLM
        """,
        agent=mvp_generator,
        expected_output="MVP Demo 代码（多文件格式，基于场景规格）",
        tools=[fetch_file, list_repo_tree],
    )

    # Task 5: 评审员综合评估
    review_task = Task(
        description=f"""综合所有报告，对 {repo_name} 进行最终工程评估。
        
        必须包含：
        1. 结论标签：[可落地]/[需观望]/[玩具级]/[纯理论陷阱]
        2. 评分：1-10分
        3. 一句话总结（30字以内）
        4. 成本估算（GPU/API/基础设施）
        5. 避坑警告（至少2个，⚠️标记）
        6. 替代方案（1-3个）
        7. 适用/不适用场景
        8. 场景设计评价（场景是否合理验证了核心价值）
        9. MVP Demo 可运行性评估（是否实现了场景规格）
        """,
        agent=reviewer,
        expected_output="最终工程评估报告",
    )

    crew = Crew(
        agents=[researcher, analyst, scenario_designer, mvp_generator, reviewer],
        tasks=[research_task, analysis_task, scenario_task, mvp_task, review_task],
        process=Process.sequential,
        verbose=True,
    )

    return crew
