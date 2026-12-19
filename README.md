# DeepResearch · 多智能体深度研究系统

输入一个研究主题，系统自动完成 **研究计划确认 → 多路并行检索 → 反思补搜 → 辩论式撰写 → 引用校验**，最终输出一份带可溯源引用的结构化研究报告。

后端基于 LangGraph 编排 4 类 Agent，前端为 React 19 + TypeScript，支持 Token 级流式输出与任务中断续跑。

![界面预览](docs/images/ui.png)

---

## 目录

- [核心特性](#核心特性)
- [系统架构](#系统架构)
- [技术栈](#技术栈)
- [快速开始](#快速开始)
- [配置项](#配置项)
- [目录结构](#目录结构)
- [测试与评估](#测试与评估)
- [设计决策（ADR）](#设计决策adr)
- [已知限制](#已知限制)

---

## 核心特性

| 能力 | 说明 |
|---|---|
| **多智能体编排** | Plan / Research / Writer / Critic 四类角色，2 个可独立编译、单独测试的 StateGraph 子图；Agent 共享 State，流程由条件边与路由函数控制，而非 Agent 对话协商 |
| **Human-in-the-Loop** | 研究计划先给用户确认，确认前不发起检索；用「死胡同节点」实现暂停，中断期间不占用服务端连接 |
| **Agentic RAG 与长期记忆** | 研究前从 Milvus 召回历史事实（命中即跳过重复搜索），研究后由 LLM 抽取结构化事实回写，形成跨会话知识积累 |
| **知识时效治理** | 四档模式（off / inform / freshness / lifecycle）+ 按事实类别的差异化 TTL（市场数据 7 天、技术定义 180 天），抑制旧知识污染新报告 |
| **全链路异步与流式** | `AsyncOpenAI` + `asyncio.to_thread` 桥接同步 SDK；`LLM → Redis Streams → SSE → 前端` 的 Token 级流式链路，支持断线重连与流式失败回退 |
| **可靠性工程** | 20+ 异常类按 Transient / Permanent 分层，429/5xx 指数退避、401/403 快速失败；多策略 JSON 提取兜底模型输出 |
| **质量评估** | 自建 LLM-as-Judge 评估框架：端到端 5 维打分 + 组件级 7 个节点评分 + 引用逐条审计 |

## 系统架构

![整体架构](docs/images/arch-multi-agent.png)

```
用户输入主题
   │
   ▼
┌─ Plan 阶段 ──────────────────────────────┐
│  LLM 生成研究计划 → 用户确认（HITL）      │
└──────────────────────────────────────────┘
   │
   ▼
┌─ Research 子图 ──────────────────────────┐
│  拆解搜索词 → 并行搜索 → LLM 摘要         │
│  → Critic 评估是否充分 → 不足则追问补搜    │
│  → 查 Milvus 已知事实 / 回写新事实        │
└──────────────────────────────────────────┘
   │
   ▼
┌─ Write 子图 ─────────────────────────────┐
│  大纲 → 草稿 → Critic 结构化评审          │
│  → 修订循环 → 引用规范化 → 输出报告        │
└──────────────────────────────────────────┘
```

子图细节：[Research 子图](docs/images/sub-research.png) · [Writer 子图](docs/images/sub-writer-critic.png)

## 技术栈

| 层 | 选型 |
|---|---|
| Agent 编排 | LangGraph（主图 + 子图、Send 并行分发、Checkpoint 持久化） |
| 后端 | Python 3.11+ · FastAPI · SQLAlchemy（async）· Uvicorn |
| 存储 | PostgreSQL（用户与 Checkpoint）· Redis Stack（缓存 / Streams 任务队列 / 会话）· Milvus（事实知识库，可选） |
| 前端 | React 19 · TypeScript · Vite · Tailwind CSS 4 |
| 部署 | Docker Compose |

## 快速开始

### 前置要求

- Docker Desktop
- Python 3.11+
- Node.js 18+
- 一个 OpenAI 兼容的大模型 API Key（如阿里云百炼）

### 0. 获取代码

```bash
git clone https://github.com/gcjgcj1762828151/deepresearch.git
cd deepresearch
```

### 1. 启动基础设施

```bash
docker compose up -d                 # PostgreSQL + Redis（必需）
docker compose --profile kb up -d    # 可选：Milvus + etcd，启用长期记忆
```

### 2. 启动后端

```bash
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e .

cp .env.example .env                 # 按「配置项」一节填写
python -m agent.db.init_db           # 建表并写入演示账号
python run_api.py                    # 后端: http://127.0.0.1:2024
```

### 3. 启动前端

```bash
cd frontend
npm install
npm run dev                          # 访问 http://localhost:5173/app/
```

### 4. 登录

演示账号（首次启动由 `init_db` 写入，**生产环境请修改**）：

| 用户名 | 密码 |
|---|---|
| `zhangsan` | `zhangsan` |
| `lisi` | `lisi` |

> 未启动 Milvus 时知识库相关操作会自动跳过并记录警告，主流程不受影响。

## 配置项

复制 `backend/.env.example` 为 `backend/.env`，按需填写：

| 变量 | 必填 | 说明 |
|---|---|---|
| `APP_TOKEN` | 是 | 大模型 API Key |
| `LLM_BASE_URL` | 是 | OpenAI 兼容接口地址 |
| `AVAILABLE_MODELS` | 否 | 前端模型下拉列表（JSON） |
| `EMBEDDING_API_KEY` / `EMBEDDING_BASE_URL` / `EMBEDDING_MODEL` / `EMBEDDING_DIM` | 启用知识库时必填 | 向量化服务 |
| `DASHSCOPE_API_KEY` / `MCP_APP_ID` | 是 | Web 搜索（DashScope MCP） |
| `DATABASE_URL` | 是 | PostgreSQL 连接串 |
| `REDIS_URL` | 是 | Redis 连接串 |
| `MILVUS_URI` | 否 | 默认 `http://localhost:19530` |
| `KB_LIFECYCLE_MODE` | 否 | `off` / `inform` / `freshness` / `lifecycle` |
| `MAX_RESEARCH_LOOPS` / `NUMBER_OF_INITIAL_QUERIES` | 否 | 研究循环与初始搜索词数量 |

## 目录结构

```
deepresearch/
├── backend/
│   ├── src/agent/
│   │   ├── app.py              # FastAPI 入口（SSE、任务提交、认证中间件）
│   │   ├── graph.py            # 主图：Plan → Research → Write
│   │   ├── sub_agents/         # Research / Writer 子图
│   │   ├── kb/                 # Milvus 事实库、抽取与时效治理
│   │   ├── auth/               # Cookie Session 认证
│   │   ├── db/                 # 用户与线程表
│   │   ├── task_queue.py       # Redis Streams 异步任务队列
│   │   ├── search_cache.py     # 搜索缓存（Redis 优先 + 内存降级）
│   │   ├── exceptions.py       # 异常分层与重试
│   │   └── prompts.py          # 各 Agent 的 Prompt 模板
│   ├── test/                   # 300 个 pytest 用例
│   └── eval/                   # LLM-as-Judge 评估框架
├── frontend/                   # React 19 前端（流式对话、活动时间轴）
├── docs/
│   ├── adr/                    # 12 篇架构决策记录
│   └── images/                 # 截图与架构图
└── docker-compose.yml
```

## 测试与评估

```bash
cd backend
pip install -e ".[dev]"                  # 安装 pytest 等开发依赖
pytest                                   # 300 个用例：单元 / 集成 / 异步（296 passed, 4 skipped）
python -m eval.run_eval --mode all --judge-model <model-id> --output results.json
```

评估框架覆盖：报告质量 5 维（事实准确性、信息覆盖度、逻辑结构、时效性、引用质量）、
组件级 7 个节点（计划、查询、计划-查询对齐、摘要、评审、引用、反思）及逐条引用审计。

## 设计决策（ADR）

[docs/adr](docs/adr) 记录了 12 个关键取舍，每篇包含背景、备选方案、决策与后果，例如：

- [001 LangGraph + MCP 技术栈选型](docs/adr/001-langgraph-mcp-stack.md)
- [003 单体图拆分为多智能体子图](docs/adr/003-subgraph-multi-agent-refactor.md)
- [008 用 Redis Streams 而非 Celery 做任务队列](docs/adr/008-redis-streams-task-queue.md)
- [009 知识库生命周期管理](docs/adr/009-kb-lifecycle-management.md)

## 已知限制

- 依赖外部模型与搜索 API，需要自备 Key，开箱即用仅限于已完成配置的环境。
- 任务队列在 FastAPI 进程内消费，适合中小规模使用；更高并发需拆分独立 Worker。
- 未实现多租户与细粒度权限，当前按内部工具定位设计。
- 前端为开发服务器模式，生产部署请使用 `npm run build` 产物与 `nginx.conf`。
