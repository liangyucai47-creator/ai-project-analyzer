"""
Mem0 AI 最小可运行 Demo
展示核心功能：添加记忆、搜索记忆、获取记忆历史
"""
import os
from mem0 import Memory
from mem0.configs.base import MemoryConfig

# 从环境变量获取配置
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "your-api-key")

def main():
    # 配置 Mem0 (使用默认的本地 SQLite + Qdrant 向量存储)
    config = MemoryConfig(
        llm={
            "provider": "openai",
            "config": {
                "model": "gpt-4o-mini",
                "api_key": OPENAI_API_KEY,
            }
        },
        vector_store={
            "provider": "qdrant",
            "config": {
                "collection_name": "memories",
                "embedding_model_dims": 1536,
            }
        }
    )
    
    # 初始化 Memory 实例
    memory = Memory(config)
    
    # 模拟用户 ID
    user_id = "demo_user_001"
    
    print("=" * 50)
    print("Mem0 AI 记忆层演示")
    print("=" * 50)
    
    # 1. 添加记忆 - 用户自我介绍
    print("\n[1] 添加记忆...")
    result = memory.add(
        messages="你好，我叫张三，我喜欢编程和人工智能。",
        user_id=user_id
    )
    print(f"✓ 添加了 {len(result['results'])} 条记忆")
    
    # 2. 继续添加对话记忆
    print("\n[2] 添加更多记忆...")
    memory.add(
        messages=[{"role": "user", "content": "我最近在学 Python 和 Docker"},
                  {"role": "assistant", "content": "太棒了！这些技能对 AI 开发很有帮助。"}],
        user_id=user_id
    )
    print("✓ 对话记忆已保存")
    
    # 3. 搜索记忆
    print("\n[3] 搜索记忆 (查询: '张三的兴趣')...")
    search_results = memory.search(query="张三的兴趣是什么", user_id=user_id)
    for i, item in enumerate(search_results, 1):
        print(f"  {i}. {item['memory']} (相关度: {item['score']:.2f})")
    
    # 4. 获取所有记忆
    print("\n[4] 获取用户所有记忆...")
    all_memories = memory.get(user_id=user_id)
    for item in all_memories:
        print(f"  - {item['memory']}")
    
    # 5. 获取记忆历史 (显示记忆变更记录)
    print("\n[5] 查看记忆历史...")
    if all_memories:
        memory_id = all_memories[0]['id']
        history = memory.history(memory_id=memory_id)
        print(f"  记忆 '{memory_id}' 的历史记录数: {len(history)}")
    
    print("\n" + "=" * 50)
    print("演示完成！记忆已持久化存储。")
    print("=" * 50)

if __name__ == "__main__":
    main()
