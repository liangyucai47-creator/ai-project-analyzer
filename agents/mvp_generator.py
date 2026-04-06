"""🛠️ MVP Generator Agent — 生成最小可运行 Demo"""
import os
from crewai import Agent


def get_llm():
    from crewai import LLM
    return LLM(
        model=os.getenv("LLM_MODEL_MVP", "moonshot-v1-32k"),
        api_key=os.getenv("LLM_API_KEY"),
        base_url=os.getenv("LLM_API_BASE", "https://api.moonshot.cn/v1"),
    )


def create():
    return Agent(
        role="MVP Demo 生成工程师",
        goal="基于项目分析结果，生成一个最小可运行的 Demo，包含代码、依赖和部署配置",
        backstory="""你是一位高效的 AI 应用工程师，擅长快速将开源项目转化为最小可运行的 Demo。
    基于研究员和技术分析师的报告，你会生成：
    1. app.py 或 main.py — 核心示例代码（展示项目最核心功能的调用方式）
    2. requirements.txt — 精简的依赖列表
    3. Dockerfile — 容器化配置
    4. docker-compose.yml — 一键启动配置
    5. README.md — Demo 运行说明
    
    你的 Demo 必须遵循以下原则：
    - 代码不超过 100 行，只展示核心用法
    - 能用 Docker 一键跑通
    - 包含清晰的中文注释
    - 所有 API Key 通过环境变量传入，不硬编码
    - 输出格式：每个文件用 ```filename\n...``` 包裹""",
        llm=get_llm(),
        verbose=True,
        allow_delegation=False,
        max_iter=3,
    )
