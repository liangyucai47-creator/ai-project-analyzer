# Mem0 跨代理记忆共享 Demo

本 Demo 验证 mem0ai/mem0 作为 AI Agent 通用记忆层的核心能力：存储特定信息并支持跨代理记忆共享。

## 场景说明

模拟数据分析师使用场景：
1. **Agent 1 (market_collector_001)**: 收集并存储市场数据
2. **Agent 2 (analyst_002)**: 检索 Agent 1 存储的数据进行分析
3. **验证点**: Agent 2 能否成功获取 Agent 1 的记忆

## 快速开始

### 方式一：Docker 一键启动（推荐）
