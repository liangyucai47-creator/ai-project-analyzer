"""
Mem0 AI 最小可运行 Demo - 市场数据分析场景
验证 Mem0 作为通用内存层存储和检索市场数据的能力
"""

import os
import time
from datetime import datetime
from mem0 import Memory

# 从环境变量获取配置
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

def main():
    """主函数：演示存储和检索市场数据"""
    
    # 初始化 Memory（使用本地内存存储）
    # 场景步骤1：初始化 Mem0 SDK
    print("🚀 初始化 Mem0 内存层...")
    memory = Memory()
    
    # 场景步骤2：存储市场数据（股票价格）
    print("\n📊 步骤2：存储市场数据到 Mem0 内存层")
    
    stock_data = [
        {"symbol": "AAPL", "price": 175.50, "timestamp": datetime.now().isoformat()},
        {"symbol": "GOOGL", "price": 142.30, "timestamp": datetime.now().isoformat()},
        {"symbol": "MSFT", "price": 380.20, "timestamp": datetime.now().isoformat()},
    ]
    
    # 存储股票信息到内存层
    for stock in stock_data:
        message = f"股票 {stock['symbol']} 当前价格为 ${stock['price']}，记录时间: {stock['timestamp']}"
        result = memory.add(message, user_id="analyst_001")
        print(f"✅ 已存储: {stock['symbol']} - {stock['price']} (Memory ID: {result['id']})")
    
    # 模拟市场变化 - 更新价格
    print("\n📈 模拟市场变化，更新股票价格...")
    updated_stock = {"symbol": "AAPL", "price": 178.25, "timestamp": datetime.now().isoformat()}
    message = f"股票 {updated_stock['symbol']} 价格更新为 ${updated_stock['price']}，记录时间: {updated_stock['timestamp']}"
    result = memory.add(message, user_id="analyst_001")
    print(f"✅ 已更新: AAPL - 178.25 (Memory ID: {result['id']})")
    
    # 场景步骤3：从内存层检索最新股票价格
    print("\n🔍 步骤3：从 Mem0 内存层检索 AAPL 最新价格...")
    
    start_time = time.time()
    # 搜索 AAPL 相关记忆
    search_results = memory.search("AAPL 股票价格", user_id="analyst_001", limit=5)
    retrieval_time = (time.time() - start_time) * 1000  # 转换为毫秒
    
    print(f"⏱️ 检索耗时: {retrieval_time:.2f}ms")
    print(f"📋 找到 {len(search_results)} 条相关记忆:")
    
    aapl_prices = []
    for idx, mem in enumerate(search_results, 1):
        print(f"  {idx}. [{mem['created_at']}] {mem['memory'][:80]}...")
        # 简单提取价格（实际项目中可用正则表达式）
        if "AAPL" in mem['memory']:
            try:
                price_str = mem['memory'].split('$')[1].split('，')[0]
                aapl_prices.append(float(price_str))
            except (IndexError, ValueError):
                pass
    
    # 场景步骤4：基于检索数据进行分析（计算价格变动百分比）
    print("\n📉 步骤4：基于检索数据进行简单分析")
    
    if len(aapl_prices) >= 2:
        old_price = aapl_prices[-2]  # 倒数第二个价格
        new_price = aapl_prices[-1]  # 最新价格
        
        change_percent = ((new_price - old_price) / old_price) * 100
        print(f"📊 AAPL 价格变动分析:")
        print(f"   旧价格: ${old_price}")
        print(f"   新价格: ${new_price}")
        print(f"   变动: ${new_price - old_price:.2f}")
        print(f"   变动百分比: {change_percent:+.2f}%")
        
        # 根据变动给出建议
        if change_percent > 2:
            print("   💡 建议: 涨幅较大，可考虑卖出")
        elif change_percent < -2:
            print("   💡 建议: 跌幅较大，可考虑买入")
        else:
            print("   💡 建议: 价格稳定，可继续持有")
    else:
        print("⚠️ 数据不足，无法进行分析")
    
    # 获取所有记忆（验证存储完整性）
    print("\n📚 验证：获取该用户的所有记忆...")
    all_memories = memory.get_all(user_id="analyst_001")
    print(f"✅ 用户 analyst_001 共有 {len(all_memories)} 条记忆")
    
    print("\n✨ Demo 运行完成！Mem0 成功作为通用内存层支持实时决策。")

if __name__ == "__main__":
    main()
