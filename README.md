# GitHub 项目 Demo 轻实现和测评

> 输入 GitHub 仓库名 → 自动生成可运行 Demo + 工程落地评分

## 解决什么问题？

看到一个好玩的 GitHub 项目，想快速判断：

1. **能不能跑起来？** → 读真实源码，生成最小可运行 Demo，**真实运行验证**
2. **值不值得学？** → 工程落地评分 + 成本估算 + 避坑警告
3. **有没有替代品？** → 推荐 1-3 个同类项目对比

省去手动读文档、装环境、踩坑的时间。

## 架构

```
用户输入: "mem0ai/mem0"
         │
         ▼
┌─────────────────────────────────────┐
│  🔍 Researcher（GitHub 项目研究员）    │  ← 5个GitHub API工具
│  star/fork/license/README/           │
│  issue/release/语言构成              │
└──────────────┬──────────────────────┘
               ▼
┌─────────────────────────────────────┐
│  📊 Analyst（技术架构分析师）          │
│  技术栈/依赖复杂度/部署难度/风险      │
└──────────────┬──────────────────────┘
               ▼
┌─────────────────────────────────────┐
│  🎯 Scenario Designer（场景设计师）   │  ← 新增
│  设计最小验证场景 + 成功标准          │
└──────────────┬──────────────────────┘
               ▼
┌─────────────────────────────────────┐
│  🛠️ MVP Generator（Demo 生成工程师）  │  ← fetch_file + list_repo_tree
│  按场景规格读源码 → 生成 5 个文件      │
└──────────────┬──────────────────────┘
               ▼
┌─────────────────────────────────────┐
│  📝 Reviewer（工程评审专家）           │
│  [可落地] 标签 + 评分 + 成本 + 避坑   │
└──────────────┬──────────────────────┘
               ▼
┌─────────────────────────────────────┐
│  🧪 Demo 验证器（5 项检查）           │
│  ✅ 环境变量检测                     │
│  ✅ 文件完整性                       │
│  ✅ Python 语法                     │
│  ✅ 真实运行（临时 venv）              │
│  ✅ Docker 配置                     │
└──────────────┬──────────────────────┘
               ▼
    💾 SQLite 持久化 + 报告自动导出 + Token 成本统计
```

## 技术栈

| 组件 | 技术 | 说明 |
|------|------|------|
| Agent 框架 | CrewAI 1.13 | 5 Agent 顺序流水线 |
| LLM | Moonshot v1-8k + kimi-k2.5 | MVP Generator 用 k2.5（强代码能力） |
| 后端 | Flask | REST API + SSE 实时推送 |
| 数据库 | SQLite (WAL) | 6 张表 |
| 缓存 | diskcache | GitHub API 缓存 |
| 验证 | subprocess + tempfile | 临时 venv 真实运行 |
| 前端 | Streamlit | 实时进度仪表盘 |
| 部署 | Docker Compose | API + Dashboard |

## 快速开始

```bash
# 1. 安装依赖
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. 配置环境变量
cp .env.example .env
# 填入 LLM_API_KEY (Moonshot) 和 GITHUB_TOKEN

# 3. 启动
streamlit run dashboard/app.py
# 或
python app.py
```

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/analyze` | 异步触发分析（202 立即返回） |
| GET | `/api/progress/:id` | SSE 实时进度推送 |
| GET | `/api/tasks` | 任务列表 |
| GET | `/api/report/:id` | 完整报告（4份Agent报告+评估+验证+Token） |
| GET | `/api/demo/:id/download` | 下载 MVP Demo (ZIP) |
| POST | `/api/compare` | 批量对比 2-5 个仓库 |
| GET | `/api/stats` | 统计（任务数+verdict分布+Token成本） |

## 分析报告使用指南

### 方式一：Python 脚本（推荐）

```bash
# 激活环境
source .venv/bin/activate

# 分析一个项目（~2分钟出结果）
python3 -c "
from dotenv import load_dotenv; load_dotenv('.env')
from models.database import init_db
init_db()
from services.task_executor import start_analysis, get_task_queue

task_id = start_analysis('mem0ai/mem0')
q = get_task_queue(task_id)
while True:
    try:
        event = q.get(timeout=300)
    except:
        break
    if event is None:
        break
    t = event.get('type', '')
    if t == 'status':
        print(f'[{event[\"agent\"]}] {event[\"message\"]}')
    elif t in ('done', 'error'):
        break
"
```

分析完成后，报告自动导出到：
```
output/reports/{仓库名}/
├── report.md          ← 完整分析报告
│   ├── 🔍 Researcher   GitHub 真实数据
│   ├── 📊 Analyst       技术分析 + 核心能力
│   ├── 🎯 Scenario      场景设计（用户故事+验证流程）
│   ├── 🛠️ MVP           生成的代码
│   ├── 📝 Reviewer      工程评估（标签+评分+避坑）
│   ├── 🧪 验证结果      5项检查通过情况
│   └── 📋 运行输出      Demo 真实运行时的打印输出
└── demo/              ← 可直接运行的 Demo 代码
    ├── app.py
    ├── requirements.txt
    ├── Dockerfile
    ├── docker-compose.yml
    ├── README.md
    └── run_output.txt
```

### 方式二：Streamlit 仪表盘

```bash
streamlit run dashboard/app.py
```

输入仓库名 → 实时显示 Agent 进度 → 查看完整报告 → 下载 Demo ZIP

### 方式三：API 调用

```bash
# 触发分析
curl -X POST http://localhost:5000/api/analyze \
  -H "Content-Type: application/json" \
  -d '{"repo_name": "mem0ai/mem0"}'
# 返回 {"task_id": 1, "status": "running"}

# 查看进度（SSE）
curl http://localhost:5000/api/progress/1

# 获取报告
curl http://localhost:5000/api/report/1

# 下载 Demo
curl -o demo.zip http://localhost:5000/api/demo/1/download
```

### 方式四：批量对比

```bash
curl -X POST http://localhost:5000/api/compare \
  -H "Content-Type: application/json" \
  -d '{"repos": ["crewAIInc/crewAI", "langchain-ai/langchain", "mem0ai/mem0"]}'
```

## 运行生成的 Demo

分析完成后，你可以直接运行生成的 Demo 代码：

### 方式一：本地运行

```bash
cd output/reports/mem0ai-mem0/demo/

# 创建虚拟环境
python3 -m venv .venv
source .venv/bin/activate

# 安装依赖
pip install -r requirements.txt

# 设置 API Key（如果需要）
export OPENAI_API_KEY="your-key-here"

# 运行
python app.py
```

### 方式二：Docker 运行

```bash
cd output/reports/mem0ai-mem0/demo/

# 设置 API Key
export OPENAI_API_KEY="your-key-here"

# 一键启动
docker-compose up --build
```

### 查看 Demo 运行效果

每次分析完成后，验证器会在临时 venv 中**真实运行** Demo 代码。
运行输出保存在 `demo/run_output.txt` 中，报告的 `📋 运行输出` 章节也会展示。

> ⚠️ **注意**：验证器运行时会自动 mock API Key（设为 `test_value_for_validation`），
> 如果项目强依赖真实的 API Key 才能工作（如 mem0 需要 OpenAI 做记忆提取），
> 部分功能可能无法完整执行。自己运行时请填入真实 Key。

## Demo 验证流程

```
生成的 app.py + requirements.txt
         │
         ▼
┌─ 环境变量检测 ──→ 扫描 os.getenv/environ，列出所需变量
│
├─ 文件完整性 ────→ 5 个文件是否齐全
│
├─ 语法检查 ──────→ py_compile
│
├─ 真实运行 ──────→ 临时 venv: pip install → python app.py (15s 超时)
│                    自动 mock 常见 API Key
│                    Web 服务超时 = 启动成功
│
└─ Docker 配置 ──→ FROM/COPY/CMD 格式校验
```

## Token 成本统计

支持 8 种模型定价估算：

| 模型 | Prompt (¥/1K) | Completion (¥/1K) |
|------|:---:|:---:|
| Moonshot v1-8k | 0.012 | 0.012 |
| Moonshot v1-32k | 0.024 | 0.024 |
| DeepSeek Chat | 0.001 | 0.002 |
| GPT-4o | 0.030 | 0.060 |

实测：分析一个项目约 ¥0.25 / 21K tokens（Moonshot v1-8k）。

## 项目结构

```
ai-project-analyzer/
├── agents/                      # 5 个 Agent 定义
│   ├── crew.py                  # 流水线编排 + 工具绑定
│   ├── researcher.py            # 🔍 GitHub 研究员
│   ├── analyst.py               # 📊 技术分析师
│   ├── scenario_designer.py     # 🎯 场景设计师
│   ├── mvp_generator.py         # 🛠️ Demo 生成器（k2.5）
│   └── reviewer.py              # 📝 工程评审
├── api/routes.py                # Flask REST API + SSE
├── services/
│   ├── analyzer_service.py      # 核心编排 + 持久化 + 成本估算
│   ├── task_executor.py         # 后台线程 + 事件队列
│   └── demo_validator.py        # 5 项验证 + 真实运行
├── tools/github_tools.py        # 7 个 GitHub API 工具
├── models/database.py           # SQLite 6 表
├── dashboard/app.py             # Streamlit 实时仪表盘
├── tests/test_basic.py          # 23 个测试
├── Dockerfile + Dockerfile.dashboard + docker-compose.yml
└── requirements.txt
```

## 工程评估标签

- **[可落地]**: 带开源代码、有文档、24小时内可跑通Demo
- **[需观望]**: 概念有趣但依赖未发布 API/硬件，或成本过高
- **[玩具级]**: PoC 级别，仅适合学习
- **[纯理论陷阱]**: 自动过滤

## License

MIT
