# AI Project Analyzer — 技术总结

## 项目定位

**GitHub 项目 Demo 轻实现和测评** — 输入 GitHub 仓库名，5 个 Agent 协作分析，生成可运行的 MVP Demo + 工程落地评分。

---

## 技术栈

### 核心框架

| 技术 | 版本 | 用途 |
|------|------|------|
| Python | 3.13.2 | 运行时 |
| CrewAI | 1.13.0 | Multi-Agent 编排 |
| Flask | 3.0+ | Web API + SSE |
| SQLite | WAL 模式 | 持久化（6 张表） |
| Streamlit | 1.38+ | 可视化仪表盘 |
| pytest | 8.0+ | 测试（23 cases） |

### LLM 配置

| 用途 | 模型 | 厂商 | 选择理由 |
|------|------|------|----------|
| Agent 推理（4个） | moonshot-v1-8k | Moonshot | 便宜，结构化输出够用 |
| MVP 代码生成 | kimi-k2.5 | Moonshot | 代码理解力强，32k+ 上下文 |
| Demo 运行验证 | 按配置自动选 | 可配置 | 通过 DEMO_API_BASE 识别厂商 |

### 工具链

| 工具 | 用途 |
|------|------|
| GitHub REST API | 7 个工具：search/fetch_readme/issues/releases/languages/fetch_file/list_repo_tree |
| diskcache | GitHub API 响应缓存 |
| openai SDK | Demo 中的 LLM 调用（OpenAI 兼容格式） |
| Docker + Compose | Demo 容器化部署 |

---

## 5 Agent 流水线

```
Researcher → Analyst → Scenario Designer → MVP Generator → Reviewer
   (8k)       (8k)          (8k)              (k2.5)          (8k)
```

### 各 Agent 职责与工具

| Agent | 输入 | 输出 | 工具 | LLM |
|-------|------|------|------|-----|
| Researcher | 仓库名 | GitHub 数据报告 | 5 个 GitHub API | 8k |
| Analyst | Researcher 报告 | 技术分析 + 核心能力 | 无 | 8k |
| Scenario Designer | 前两份报告 | 场景规格文档 | 无 | 8k |
| MVP Generator | 全部报告 + 真实源码 | 5 个 Demo 文件 | fetch_file, list_repo_tree | k2.5 |
| Reviewer | 全部报告 + Demo | 评分 + 避坑 | 无 | 8k |

### 数据流

```
GitHub API ──→ Researcher ──→ Analyst ──→ Scenario Designer
                                              │
                     GitHub 源码 ──→ fetch_file ──┘
                                              │
                                              ▼
                                        MVP Generator ──→ 5 个文件
                                              │
                                              ▼
                                        验证器（5 项检查）
                                              │
                                              ▼
                                        Reviewer ──→ 评分
                                              │
                                              ▼
                                    SQLite + 报告导出
```

---

## Demo 验证器（核心亮点）

### 5 项检查

| 检查 | 实现方式 | 分值 |
|------|----------|------|
| 环境变量检测 | AST 扫描 os.getenv/environ | 0.2 |
| 文件完整性 | 检查 5 个文件存在 | 0.2 |
| Python 语法 | py_compile.compile | 0.2 |
| 真实运行 | 临时 venv: pip install → python app.py（15s 超时） | 0.2 |
| Docker 配置 | 解析 Dockerfile 格式 | 0.2 |

### 真实运行机制

```
1. mkdtemp() 创建临时目录
2. python3 -m venv venv（临时虚拟环境）
3. venv/bin/pip install -r requirements.txt（15s 超时）
4. 设置环境变量（从 .env 注入真实 Key + 按 API Base 识别 LLM 厂商）
5. venv/bin/python app.py（15s 超时）
6. 捕获 stdout + exit code
7. 特殊处理：端口冲突=成功，shutdown 崩溃=成功
8. shutil.rmtree() 清理临时目录
```

### 环境变量注入策略

```
DEMO_API_BASE=moonshot.cn → 注入:
  OPENAI_API_KEY=DEMO_API_KEY
  LLM_API_KEY=DEMO_API_KEY
  DEMO_LLM_MODEL=kimi-k2.5
  MEM0_OPENAI_API_KEY=DEMO_API_KEY  ← 兼容第三方库

DEMO_API_BASE=deepseek.com → DEMO_LLM_MODEL=deepseek-chat
DEMO_API_BASE=openai.com → DEMO_LLM_MODEL=gpt-4o-mini
DEMO_API_BASE=bigmodel.cn → DEMO_LLM_MODEL=glm-4-flash

路径/URL 类变量不 mock，给合理默认值（20+ 个变量）
```

---

## 数据库设计（SQLite 6 张表）

```sql
tasks           -- 分析任务（id, repo_name, status, timestamps）
agent_reports   -- Agent 输出（task_id, agent_name, content）
evaluations     -- 评审结果（task_id, verdict, score, summary）
mvp_files       -- 生成的文件（task_id, file_path, content）
demo_validations -- 验证结果（task_id, passed, score, checks_json, env_vars, run_output）
token_usage     -- Token 消耗（task_id, model, prompt/completion/total_tokens, estimated_cost）
```

---

## 难点与解决方案

### 1. LLM 代码幻觉
**问题：** MVP Generator 不读源码就写代码，API 全是编的。
**解决：** 给 MVP Generator 绑定 `fetch_file` + `list_repo_tree` 工具，强制先读源码再生成。Prompt 明确要求"禁止编造，基于真实 API"。

### 2. Demo 验证环境隔离
**问题：** 直接 pip install 到系统环境会污染，pip 冲突导致后续分析失败。
**解决：** 每次验证创建临时 venv，用完即删。临时目录用 mkdtemp()。

### 3. LLM 厂商兼容性
**问题：** Moonshot 不支持 temperature≠1、embedding 模型名不同、部分端点不兼容。
**解决：**
- Prompt 加 Moonshot 专属规则（temperature=1）
- 验证器按 DEMO_API_BASE 自动选模型名
- 特殊错误识别（端口冲突=成功，shutdown 崩溃=成功）

### 4. CrewAI f-string 模板冲突
**问题：** Task description 是 f-string，Python 代码示例里的 `{variable}` 被 Python 先解析，导致 CrewAI 报"Template variable not found"。
**解决：** 不在 f-string 内放包含 `{var}` 的代码示例。降级说明改为纯文字描述。

### 5. 环境变量 mock 策略
**问题：** 验证器把所有检测到的变量都 mock 成 `test_value_for_validation`，导致 URL 变量无效、路径变量错误。
**解决：**
- 20+ 个 URL/路径/端口变量不 mock，给合理默认值
- Demo 专属 Key（DEMO_API_KEY）与 Agent Key 隔离
- 从 .env 读取真实值注入

### 6. Agent 输出不稳定
**问题：** 同一个项目每次跑场景设计都不同（mem0 跑了 3 次出 3 个场景）。
**解决：** 给 Scenario Designer 加 few-shot 示例，约束输出格式（用户故事 + 验证流程 + 成功标准）。

### 7. 自动修复 ROI 低
**问题：** 3 次自动修复全部失败，白花 token。
**解决：** 只对简单错误触发（SyntaxError/ImportError/配置错误），复杂错误（LLM 调用失败/网络超时）跳过。

### 8. 验证产物污染 Git
**问题：** yt-dlp 下载了 11MB mp4 到 storage/demos/，差点被 commit。
**解决：** 验证后自动清理非代码文件（mp4/webm/json 等），.gitignore 忽略 storage/。

### 9. kimi-k2.5 vs moonshot-v1-32k
**问题：** moonshot-v1-32k 生成代码质量差（空参数 Memory()，缺 README.md）。
**解决：** 切换到 kimi-k2.5，代码质量显著提升（正确参数、完整文件、中文注释）。

### 10. 场景设计 → 代码断裂
**问题：** 原来 4 Agent 流程，MVP Generator 没有"用来干什么"的指导，自己编场景。
**解决：** 插入 Scenario Designer Agent，先设计场景再写代码，形成"理解→分析→设计→实现→验证"完整链路。

---

## 成本分析

| 项目 | Agent 数 | Token 消耗 | 估算成本 | 耗时 |
|------|---------|-----------|---------|------|
| mem0 | 5 | 32K | ¥0.38 | 147s |
| yt-dlp | 5 | 30K | ¥0.36 | 163s |
| langflow | 5 | 49K | ¥0.59 | 214s |

**成本构成：**
- Researcher: ~5K tokens（GitHub API 结构化数据）
- Analyst: ~3K tokens（技术分析）
- Scenario Designer: ~2K tokens（场景规格）
- MVP Generator: ~15-30K tokens（读源码 + 生成代码）
- Reviewer: ~2K tokens（评分）

**优化空间：** MVP Generator 占 60-70% token，是最主要的成本来源。

---

## 项目统计

| 指标 | 数值 |
|------|------|
| Python 文件 | 22 个 |
| 代码行数 | 2,406 行 |
| Git 提交 | 19 次 |
| 测试用例 | 23 个 |
| Agent 数 | 5 个 |
| GitHub 工具 | 7 个 |
| API 端点 | 7 个 |
| 数据库表 | 6 张 |
| 开发耗时 | ~8 小时 |

---

## 与简历中其他两个项目的对比

| 维度 | RAG 智能客服 | Dify Agent 系统 | 项目分析团队 |
|------|------------|---------------|------------|
| 核心框架 | FastAPI | Dify | **CrewAI** |
| 数据库 | ChromaDB + Redis | Dify 内置 | **SQLite** |
| 核心能力 | 向量检索 | 可视化编排 | **Multi-Agent 协作** |
| 亮点 | 多轮对话 + 知识库 | 工作流搭建 | **源码读取 + 真实运行验证** |
| 难点 | Embedding 切片策略 | OpenAPI 集成 | LLM 厂商兼容性 |
| 技术差异 | NLP + 检索 | 低代码 | AI 工程 + 自动化 |
