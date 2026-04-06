#!/usr/bin/env python3
"""
Mem0 情感分析 Demo
基于场景设计师定义的流程：
1. 接收用户评论文本
2. 使用 LLM 进行情感分析
3. 使用 mem0 存储和检索用户情感历史
4. 输出分析结果和记忆上下文
"""

import os
import json
import time
from typing import Dict, List, Optional
from openai import OpenAI

# 导入 mem0 核心组件
from mem0 import Memory


class TokenCounter:
    """Token 统计器，用于追踪 LLM API 调用的 token 消耗"""
    
    def __init__(self):
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.call_count = 0
    
    def add_usage(self, usage):
        """记录一次 API 调用的 token 使用量"""
        if usage:
            self.total_prompt_tokens += usage.prompt_tokens or 0
            self.total_completion_tokens += usage.completion_tokens or 0
            self.call_count += 1
    
    def print_summary(self):
        """打印 token 使用汇总"""
        print("\n" + "=" * 50)
        print("📊 Token 使用统计")
        print("=" * 50)
        print(f"API 调用次数: {self.call_count}")
        print(f"Prompt Tokens: {self.total_prompt_tokens}")
        print(f"Completion Tokens: {self.total_completion_tokens}")
        print(f"总 Tokens: {self.total_prompt_tokens + self.total_completion_tokens}")
        print("=" * 50)


def get_llm_config() -> tuple:
    """获取 LLM 配置，从环境变量读取"""
    api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("LLM_API_BASE")
    model = os.getenv("DEMO_LLM_MODEL")
    
    # 根据 API Base 自动判断模型
    if not model and base_url:
        if "moonshot" in base_url:
            model = "kimi-k2.5"
        elif "deepseek" in base_url:
            model = "deepseek-chat"
        elif "bigmodel" in base_url:
            model = "glm-4-flash"
        else:
            model = "gpt-4o-mini"
    elif not model:
        model = "gpt-4o-mini"
    
    return api_key, base_url, model


def analyze_sentiment(
    text: str, 
    client: OpenAI, 
    model: str, 
    token_counter: TokenCounter
) -> Dict:
    """
    使用 LLM 对文本进行情感分析
    
    验证点1：验证项目能否接收文本输入并输出情感分析结果
    """
    system_prompt = """你是一个情感分析专家。请分析给定文本的情感倾向，并以JSON格式返回结果。
    
    返回格式：
    {
        "sentiment": "positive|negative|neutral",
        "confidence": 0.0-1.0,
        "keywords": ["关键词1", "关键词2"],
        "explanation": "简要解释"
    }
    
    注意：只返回JSON，不要其他内容。"""

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"请分析以下文本的情感：\n{text}"}
    ]
    
    start_time = time.time()
    
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.3,
        response_format={"type": "json_object"}
    )
    
    elapsed_time = time.time() - start_time
    
    # 记录 token 使用
    token_counter.add_usage(response.usage)
    
    result = json.loads(response.choices[0].message.content)
    result["elapsed_seconds"] = round(elapsed_time, 2)
    
    return result


def main():
    """主函数：场景流程实现"""
    
    # 步骤1：准备用户评论文本数据
    sample_reviews = [
        "这个产品真的很棒，我非常喜欢！",
        "质量太差了，完全不值得购买，非常失望。",
        "一般般吧，没什么特别的感受。"
    ]
    
    print("🚀 Mem0 情感分析 Demo 启动")
    print("=" * 50)
    
    # 获取 LLM 配置
    api_key, base_url, model = get_llm_config()
    if not api_key:
        print("❌ 错误：请设置 LLM_API_KEY 或 OPENAI_API_KEY 环境变量")
        return
    
    # 初始化 OpenAI 客户端
    client_kwargs = {"api_key": api_key}
    if base_url:
        client_kwargs["base_url"] = base_url
    
    openai_client = OpenAI(**client_kwargs)
    
    # 初始化 Mem0 内存
    # 验证点2：验证处理速度，确保在5分钟内完成
    print(f"\n📝 使用模型: {model}")
    print(f"🔗 API Base: {base_url or 'default'}")
    
    # 初始化 mem0（使用默认配置）
    memory = Memory()
    
    # 创建 token 统计器
    token_counter = TokenCounter()
    
    # 用户 ID
    user_id = "demo_user_001"
    
    print("\n" + "=" * 50)
    print("📋 开始情感分析流程")
    print("=" * 50)
    
    all_results = []
    
    # 步骤2：对每个评论进行情感分析
    for i, review in enumerate(sample_reviews, 1):
        print(f"\n--- 评论 {i}/{len(sample_reviews)} ---")
        print(f"文本: {review}")
        
        # 使用 LLM 进行情感分析
        sentiment_result = analyze_sentiment(review, openai_client, model, token_counter)
        
        # 构建记忆数据
        memory_data = {
            "text": review,
            "sentiment": sentiment_result["sentiment"],
            "confidence": sentiment_result["confidence"],
            "keywords": sentiment_result["keywords"],
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        
        # 使用 mem0 存储分析结果
        memory.add(
            messages=[{"role": "user", "content": json.dumps(memory_data, ensure_ascii=False)}],
            user_id=user_id,
            metadata={"type": "sentiment_analysis", "source": "demo"}
        )
        
        print(f"情感: {sentiment_result['sentiment']}")
        print(f"置信度: {sentiment_result['confidence']}")
        print(f"关键词: {', '.join(sentiment_result['keywords'])}")
        print(f"处理时间: {sentiment_result['elapsed_seconds']}s")
        print(f"✅ 已保存到 mem0 记忆")
        
        all_results.append({
            "text": review,
            "analysis": sentiment_result
        })
    
    # 步骤3：检索和展示记忆
    print("\n" + "=" * 50)
    print("🔍 检索用户情感历史记忆")
    print("=" * 50)
    
    # 搜索相关记忆
    memories = memory.search(
        query="用户的情感倾向",
        user_id=user_id,
        limit=5
    )
    
    print(f"\n找到 {len(memories.get('results', []))} 条相关记忆：")
    for idx, mem in enumerate(memories.get("results", []), 1):
        print(f"\n  记忆 {idx}:")
        print(f"    内容: {mem.get('memory', 'N/A')[:100]}...")
        print(f"    相似度: {mem.get('score', 0):.3f}")
    
    # 输出最终结果汇总
    print("\n" + "=" * 50)
    print("📊 情感分析结果汇总")
    print("=" * 50)
    
    positive_count = sum(1 for r in all_results if r["analysis"]["sentiment"] == "positive")
    negative_count = sum(1 for r in all_results if r["analysis"]["sentiment"] == "negative")
    neutral_count = sum(1 for r in all_results if r["analysis"]["sentiment"] == "neutral")
    
    print(f"正面评价: {positive_count}")
    print(f"负面评价: {negative_count}")
    print(f"中性评价: {neutral_count}")
    
    # 验证处理时间（成功标准2）
    total_time = sum(r["analysis"]["elapsed_seconds"] for r in all_results)
    print(f"\n⏱️  总处理时间: {total_time:.2f} 秒")
    
    if total_time < 300:  # 5分钟 = 300秒
        print("✅ 满足 < 5分钟 的成功标准")
    else:
        print("⚠️  处理时间超过 5分钟")
    
    # 打印 token 统计
    token_counter.print_summary()
    
    print("\n✨ Demo 完成！")


if __name__ == "__main__":
    main()
