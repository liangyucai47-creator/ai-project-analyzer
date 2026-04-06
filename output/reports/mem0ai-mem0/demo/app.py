"""
mem0ai 最小可运行 Demo
场景：数据分析师跨会话复用历史分析结果
功能：存储和检索数据分析结果记忆
"""

import os
import json
from mem0 import Memory


def main():
    # 从环境变量获取 API Key（OpenAI 用于 LLM 处理）
    openai_api_key = os.getenv("OPENAI_API_KEY")
    if not openai_api_key:
        print("⚠️ 请设置 OPENAI_API_KEY 环境变量")
        return

    # 初始化记忆层（使用默认配置：本地 SQLite + Qdrant 内存向量存储）
    print("🚀 初始化记忆层...")
    memory = Memory()
    
    # 定义用户 ID（模拟数据分析师身份）
    user_id = "data_analyst_001"
    
    # ===== 会话 1：存储数据分析结果 =====
    print("\n📊 会话 1：存储数据分析结果")
    
    # 模拟数据分析结果（JSON 格式报告）
    analysis_result = {
        "report_name": "Q3 销售数据分析",
        "key_findings": [
            "电子产品销售额同比增长 25%",
            "客户复购率提升至 68%",
            "华东地区贡献最大营收占比 35%"
        ],
        "recommendations": [
            "加大电子产品库存投入",
            "针对华东区域推出专属促销活动"
        ]
    }
    
    # 将分析结果作为记忆存储
    messages = [
        {"role": "user", "content": f"请保存以下分析结果：{json.dumps(analysis_result, ensure_ascii=False)}"}
    ]
    
    # 存储记忆（自动提取关键事实）
    result = memory.add(
        messages=messages,
        user_id=user_id,
        metadata={"type": "data_analysis", "project": "sales_q3"}
    )
    print(f"✅ 记忆存储成功：{len(result.get('results', []))} 条记忆")
    
    # ===== 会话 2：检索历史分析结果 =====
    print("\n🔍 会话 2：检索历史分析结果（模拟新会话）")
    
    # 创建新的 Memory 实例（模拟跨会话）
    memory_new_session = Memory()
    
    # 查询与"销售数据"相关的记忆
    query = "Q3 销售数据的分析结果是什么？"
    search_results = memory_new_session.search(
        query=query,
        user_id=user_id,
        limit=3
    )
    
    print(f"🔎 查询: {query}")
    print(f"📋 检索到 {len(search_results.get('results', []))} 条相关记忆：")
    
    # 验证检索结果
    retrieved_memories = search_results.get('results', [])
    for idx, mem in enumerate(retrieved_memories, 1):
        print(f"  {idx}. {mem.get('memory', 'N/A')}")
    
    # ===== 验证成功标准 =====
    print("\n✅ 验证结果：")
    if len(retrieved_memories) > 0:
        memory_content = json.dumps(retrieved_memories)
        checks = [
            ("存储记忆", "sales_q3" in str(result)),
            ("检索记忆", len(retrieved_memories) > 0),
            ("内容匹配", "销售" in memory_content or "电子产品" in memory_content),
        ]
        for check_name, passed in checks:
            status = "✅" if passed else "❌"
            print(f"  {status} {check_name}")
    else:
        print("  ❌ 未检索到任何记忆")

    # 清理资源
    memory.close()
    memory_new_session.close()
    print("\n🎉 Demo 执行完成！")


if __name__ == "__main__":
    main()
