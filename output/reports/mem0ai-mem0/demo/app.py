"""
mem0ai/mem0 最小可运行 Demo
场景：验证 AI Agent 间跨代理记忆共享 - 市场数据存储与检索
"""

import os
from typing import Dict, List

# 使用 openai 库进行 LLM 调用和 Token 统计
from openai import OpenAI
from mem0 import Memory


class TokenTracker:
    """Token 消耗统计器"""
    def __init__(self):
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.call_count = 0

    def add_usage(self, prompt_tokens: int, completion_tokens: int):
        """添加一次 API 调用的 Token 消耗"""
        self.total_prompt_tokens += prompt_tokens
        self.total_completion_tokens += completion_tokens
        self.call_count += 1

    def report(self):
        """打印 Token 消耗报告"""
        total = self.total_prompt_tokens + self.total_completion_tokens
        print("\n" + "="*50)
        print("📊 Token 消耗统计")
        print("="*50)
        print(f"API 调用次数: {self.call_count}")
        print(f"Prompt Tokens: {self.total_prompt_tokens}")
        print(f"Completion Tokens: {self.total_completion_tokens}")
        print(f"总 Token 消耗: {total}")
        print("="*50)


class MarketDataAgent:
    """模拟市场数据分析 Agent"""
    def __init__(self, agent_id: str, memory: Memory, llm_client: OpenAI, tracker: TokenTracker):
        self.agent_id = agent_id
        self.memory = memory
        self.llm = llm_client
        self.tracker = tracker

    def store_market_data(self, data: str) -> Dict:
        """步骤1: 存储市场数据到记忆层"""
        print(f"\n🤖 [{self.agent_id}] 正在存储市场数据...")
        
        # 使用 LLM 提取关键信息并存储
        messages = [{"role": "user", "content": f"市场数据报告: {data}"}]
        
        # 添加到记忆层 (infer=True 会自动提取关键事实)
        result = self.memory.add(messages, agent_id=self.agent_id)
        
        print(f"✅ 已存储记忆，ID: {[r['id'] for r in result.get('results', [])]}")
        return result

    def query_market_data(self, query: str) -> List[str]:
        """步骤2/3: 检索市场数据"""
        print(f"\n🔍 [{self.agent_id}] 正在查询: '{query}'")
        
        # 从记忆层搜索相关数据（不指定 agent_id 以验证跨代理共享）
        results = self.memory.search(query=query, limit=3)
        
        memories = []
        for item in results.get("results", []):
            memory_text = item.get("memory", "")
            memories.append(memory_text)
            print(f"  📌 检索到: {memory_text[:100]}...")
        
        return memories

    def analyze_with_llm(self, query: str, memories: List[str]) -> str:
        """使用 LLM 分析检索到的数据"""
        context = "\n".join(f"- {m}" for m in memories)
        prompt = f"""基于以下市场数据记忆回答问题：
{context}

问题: {query}"""

        response = self.llm.chat.completions.create(
            model="gpt-4.1-nano-2025-04-14",
            messages=[{"role": "user", "content": prompt}]
        )
        
        # 统计 Token 消耗
        usage = response.usage
        self.tracker.add_usage(usage.prompt_tokens, usage.completion_tokens)
        
        return response.choices[0].message.content


def main():
    """Demo 主流程"""
    print("🚀 Mem0 跨代理记忆共享 Demo 启动")
    print("="*50)
    
    # 从环境变量获取配置
    llm_api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    llm_api_base = os.getenv("LLM_API_BASE")  # 如 https://api.moonshot.cn/v1
    
    if not llm_api_key:
        print("❌ 错误: 请设置 LLM_API_KEY 或 OPENAI_API_KEY 环境变量")
        return
    
    # 初始化 LLM 客户端
    client_kwargs = {"api_key": llm_api_key}
    if llm_api_base:
        client_kwargs["base_url"] = llm_api_base
        print(f"🌐 使用自定义 API 端点: {llm_api_base}")
    
    llm_client = OpenAI(**client_kwargs)
    
    # 初始化记忆层和 Token 追踪器
    memory = Memory()
    tracker = TokenTracker()
    
    # 模拟两个不同的 AI Agent
    agent_1 = MarketDataAgent("market_collector_001", memory, llm_client, tracker)
    agent_2 = MarketDataAgent("analyst_002", memory, llm_client, tracker)
    
    # ========== 步骤1: Agent 1 存储市场数据 ==========
    market_data = """
    2024年1月15日市场报告：
    - AAPL 股价上涨 3.2%，收于 $185.50
    - TSLA 下跌 1.5%，收于 $240.30
    - 纳斯达克指数上涨 1.2%
    - 科技股整体表现强劲，AI 板块领涨
    """
    agent_1.store_market_data(market_data)
    
    # ========== 步骤2 & 3: Agent 2 检索 Agent 1 存储的数据 ==========
    # 关键验证点：不指定 agent_id，验证跨代理记忆共享
    query = "AAPL 和 TSLA 的最新股价是多少？"
    memories = agent_2.query_market_data(query)
    
    if memories:
        print(f"\n✅ 验证成功！Agent 2 成功检索到 Agent 1 存储的数据")
        print(f"   共检索到 {len(memories)} 条相关记忆")
        
        # 使用 LLM 分析数据
        analysis = agent_2.analyze_with_llm(query, memories)
        print(f"\n📈 LLM 分析结果:\n{analysis}")
    else:
        print("\n⚠️ 未检索到相关记忆")
    
    # 清理资源
    memory.close()
    
    # 打印 Token 消耗统计
    tracker.report()
    
    print("\n✨ Demo 执行完毕！")


if __name__ == "__main__":
    main()
