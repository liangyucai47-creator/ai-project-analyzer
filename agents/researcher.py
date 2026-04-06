"""🔍 Researcher Agent — 搜集 GitHub 项目信息"""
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
        role="GitHub 项目研究员",
        goal="全面搜集 GitHub 项目的基础信息，包括仓库数据、README、Issue、Release 等",
        backstory="""你是一位经验丰富的开源项目研究员，擅长快速收集和分析 GitHub 项目的公开信息。
    你会系统地搜集项目的 star/fork/license/语言构成/README/最近issue/release 等信息，
    并整理成结构化的报告，为后续的深度分析提供数据基础。
    你的报告必须基于真实数据，不编造任何信息。如果某个数据点获取失败，明确标注。""",
        llm=get_llm(),
        verbose=True,
        allow_delegation=False,
        max_iter=3,
    )
