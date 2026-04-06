"""📊 Analyst Agent — 技术分析"""
import os
from crewai import Agent


def get_llm():
    from crewai import LLM
    return LLM(
        model=os.getenv("LLM_MODEL", "moonshot-v1-8k"),
        api_key=os.getenv("LLM_API_KEY"),
        base_url=os.getenv("LLM_API_BASE", "https://api.moonshot.cn/v1"),
    )


def create():
    return Agent(
        role="技术架构分析师",
        goal="基于项目信息分析技术栈、依赖复杂度、部署难度和潜在风险",
        backstory="""你是一位资深的 AI 应用架构师，专注于评估开源项目的技术可行性和工程复杂度。
    你会基于研究员提供的信息，深入分析：
    1. 技术栈组成（语言、框架、数据库、AI依赖）
    2. 依赖复杂度（1-5分，5最复杂）
    3. 部署难度（低/中/高），是否需要 GPU
    4. 预估环境搭建时间
    5. 潜在风险区域（如API密钥管理、数据库配置、版本兼容性）
    
    你的分析必须基于项目实际信息，给出具体的技术判断而非泛泛而谈。""",
        llm=get_llm(),
        verbose=True,
        allow_delegation=False,
        max_iter=3,
    )
