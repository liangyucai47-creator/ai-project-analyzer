# AI 项目分析团队

> GitHub 项目 Demo 轻实现和测评

输入 GitHub 仓库名，4 个 AI Agent 自动协作，**60 秒内**输出可运行的 MVP Demo + 工程落地测评。

## 这个项目解决什么问题？

看到一个好玩的 GitHub 项目，想快速判断：

1. **能不能跑起来？** → 自动读源码，生成最小可运行 Demo（Docker 一键启动）
2. **值不值得学？** → 工程落地评分 + 成本估算 + 避坑警告
3. **有没有替代品？** → 推荐 1-3 个同类项目对比

省去手动读文档、装环境、踩坑的时间。

## 架构

```
用户输入: "crewAIInc/crewAI"
         │
         ▼
┌─────────────────────────────────────┐
│  🔍 Researcher（GitHub 项目研究员）    │  ← 5个GitHub API工具
│  搜集: star/fork/license/README/     │
│        issue/release/语言构成         │
└──────────────┬──────────────────────┘
               ▼
┌─────────────────────────────────────┐
│  📊 Analyst（技术架构分析师）          │
│  分析: 技术栈/依赖复杂度/部署难度/     │
│        环境搭建时间/风险区域           │
└──────────────┬──────────────────────┘
               ▼
┌─────────────────────────────────────┐
│  🛠️ MVP Generator（Demo 生成工程师）  │  ← fetch_file + list_repo_tree
│  读取真实源码，生成:                   │
│  app.py/Dockerfile/docker-compose.yml │
└──────────────┬──────────────────────┘
               ▼
┌─────────────────────────────────────┐
│  📝 Reviewer（工程评审专家）           │
│  输出: [可落地] 标签 + 评分 +          │
│        成本估算 + 避坑警告 + 替代方案  │
└──────────────┬──────────────────────┘
               ▼
        💾 SQLite 持久化 + Demo 文件保存
```

## 技术栈

| 组件 | 技术 |
|------|------|
| Agent 框架 | CrewAI 1.13 |
| LLM | Moonshot (v1-8k + v1-32k) |
| 后端 | Flask |
| 数据库 | SQLite (WAL模式) |
| 缓存 | diskcache |
| 前端 | Streamlit |
| 部署 | Docker Compose |

## 快速开始

### 1. 安装依赖

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 填入 API Key
```

必填:
- `LLM_API_KEY`: Moonshot API Key
- `GITHUB_TOKEN`: GitHub Personal Access Token（public_repo 权限）

### 3. 启动服务

**方式一：Streamlit 仪表盘（推荐）**
```bash
streamlit run dashboard/app.py
```
浏览器打开 http://localhost:8501

**方式二：Flask API**
```bash
python app.py
```
API 文档: http://localhost:5000/api/

### 4. Docker Compose

```bash
docker-compose up --build
```

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/analyze` | 触发分析，body: `{"repo_name": "owner/repo"}` |
| GET | `/api/tasks` | 任务列表 |
| GET | `/api/report/:id` | 查看分析报告（4份Agent报告 + 评估） |
| GET | `/api/demo/:id/download` | 下载 MVP Demo (ZIP) |
| GET | `/api/stats` | 统计数据 |

## 项目结构

```
ai-project-analyzer/
├── agents/                  # 4 个 Agent 定义
│   ├── crew.py              # 流水线编排
│   ├── researcher.py        # 🔍 GitHub 研究员
│   ├── analyst.py           # 📊 技术分析师
│   ├── mvp_generator.py     # 🛠️ Demo 生成器
│   └── reviewer.py          # 📝 工程评审
├── api/routes.py            # Flask REST API
├── services/analyzer_service.py  # 核心编排 + 持久化
├── tools/github_tools.py    # 7 个 GitHub API 工具
├── models/database.py       # SQLite 数据模型
├── dashboard/app.py         # Streamlit 仪表盘
├── config.py                # 配置
├── app.py                   # Flask 入口
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env                     # API Keys（不入库）
```

## 工程评估标签

- **[可落地]**: 带开源代码、有文档、24小时内可跑通 Demo
- **[需观望]**: 概念有趣但依赖未发布 API/硬件，或成本过高
- **[玩具级]**: PoC 级别，仅适合学习
- **[纯理论陷阱]**: 自动过滤

## License

MIT
