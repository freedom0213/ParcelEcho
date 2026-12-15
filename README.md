# 件有回音 · ParcelEcho

订单物流 AI 客服助手。买家端查订单、看物流、向 AI 客服提问；客服端在工单工作台用 AI 调查取证、起草回复。

一句话设计原则：**AI 负责查证与起草，人负责确认与发布。**

技术栈：Python 3.13 · FastAPI · SQLAlchemy 2 / SQLite · LangChain 1.x · LangGraph · DeepSeek · Milvus + BGE-M3 · 高德 JS API ｜ Vue 3.5 · TypeScript · Vite 7 · Tailwind CSS 4

## 演示

买家选中一笔订单，问「这单现在运到哪里了？」。主 Agent 调用物流工具读取记录并流式作答，右侧「本轮执行记录」标出调了什么工具、哪一步完成。

![AI 客服查物流：选择订单、输入问题，流式答复并列出本轮执行记录](assets/readme/ai-logistics.gif)

## 买家端

- **首页**：包裹概览（待收货 / 运输中 / 待取件 / 物流异常）、高德地图上的包裹分布、当前关注包裹与最近订单。
- **物流追踪**：配送阶段进度、地图节点与路线、逐条扫描时间线。
- **AI 客服**：自然语言查订单与物流、核对签收记录，答复附业务卡片与本轮执行记录。
- **服务工单 / 消息中心**：提交问题、查看客服回复与处理进度。

![买家首页：包裹概览、地图上的包裹分布与当前关注卡片](assets/readme/buyer-home.png)

![物流追踪：配送阶段、地图节点与扫描时间线](assets/readme/buyer-tracking.png)

![AI 客服：答复下方附订单卡片，右侧列出本轮执行记录](assets/readme/buyer-assistant.png)

![服务工单：提交订单问题，查看客服回复与处理进度](assets/readme/buyer-tickets.png)

## 客服端

- **工作台**：待处理队列按「买家有新进展 / 我在跟进 / 公共待领取」分组。
- **工单详情**：买家原话、物流证据、公开进展，与右侧 **AI 助手**并排。
- **AI 签收调查**：读物流扫描与凭证，给出「已查到 / 待核实 / 建议下一步」，可展开「查看实际工具调用」。
- **回复草稿**：AI 起草的回复仅供客服审核；草稿绑定证据版本，证据更新后旧稿不可发布。

![客服工作台：待处理队列与最近活动](assets/readme/support-home.png)

![工单详情：右侧 AI 助手给出签收调查结果，可展开实际工具调用](assets/readme/support-ticket.png)

## Agent 设计

- **主 Agent**（LangChain `create_agent`）：绑定 4 个只读工具——`list_my_orders`、`query_tracking`、`investigate_signature`、`search_logistics_faq`。买家身份取自服务端会话，工具只能查本人订单。
- **签收调查子 Agent**（LangGraph `StateGraph`）：读最新签收扫描，按「驿站代收 / 本人签收 / 无签收记录」三路条件分支，各支路只查对应凭证（驿站入库与取件记录、签收凭证），最后汇总结论。子图只接收订单号，不接对话历史。
- **作用边界**：主图递归上限 12 步；主 Agent 只负责回复与决策，工单创建、回复发布仍由买家确认与客服操作。
- **流式输出**：只向页面推送主 Agent 的文本增量；工具调用轮不输出中间文字。

## 知识库混合检索

片段原文与生效版本保留在 SQLite，Milvus 存向量，Ollama 的 BGE-M3 生成向量。检索时全文与向量两路召回、按 RRF 融合，回表校验生效版本与可见范围；向量服务异常时自动退回全文检索。

启动依赖（Docker Desktop）：

```powershell
docker compose -f compose.knowledge.yml up -d --wait
docker compose -f compose.knowledge.yml exec ollama ollama pull bge-m3
$env:KNOWLEDGE_MILVUS_URL = 'http://127.0.0.1:19530'
.\start.ps1 -Setup
```

已有生效文档在更换嵌入模型后需补建向量：`backend` 下执行 `python -m app.knowledge.indexing`。更多环境变量（Ollama 地址、模型、相似度下限、Milvus 前缀）见文末文档。

## 快速开始

环境：Windows、Python 3.13、Node.js 24、Docker Desktop（知识库可选）。在项目根目录：

```powershell
Set-Location -LiteralPath 'D:\Vibe-coding\E-commerce-multi-agent'
.\start.ps1
```

首次运行会创建虚拟环境、安装依赖并构建前端，需要联网。日常启动由 FastAPI 在 `http://127.0.0.1:8765` 同源提供页面与 API。改过前端代码后用 `.\start.ps1 -Setup` 重新构建。

| 角色 | 账号 | 密码 | 说明 |
| --- | --- | --- | --- |
| 买家 | `buyer01` | `ParcelDemo123` | 5 笔演示订单 PE-1001 – PE-1005 |
| 买家 | `buyer02` | `ParcelDemo123` | 仅 1 笔订单，用于验证数据隔离 |
| 客服 | `support01` | `ParcelDemo123` | 进入工单工作台 |

买家入口 `http://127.0.0.1:8765/login`，客服入口 `http://127.0.0.1:8765/manage/login`。

**外部凭证**（均在本机文件，已被 Git 忽略）：

- `backend/.env.deepseek`：一行 DeepSeek API Key，模型 `deepseek-flash`。
- `backend/.env.amap`：`AMAP_WEB_KEY` 与 `AMAP_SECURITY_CODE` 的 JSON；网页只拿 Web Key，安全密钥由 FastAPI 同源代理附加。未配置时页面保留物流时间线，不显示在线地图。

**演示数据脚本**（在项目根目录另开终端）：

```powershell
.\logistics.ps1 reset                            # 重置 PE-1001 物流轨迹
.\logistics.ps1 advance                          # 推进一条扫描（如推进到「驿站代收」）
.\logistics.ps1 advance -Order PE-1002           # 指定订单
.\station-feedback.ps1 -Ticket 2 -Result found   # 模拟驿站核实反馈
```

**测试**：

```powershell
Push-Location backend
try { & .\.venv\Scripts\python.exe -m pytest -q } finally { Pop-Location }
```

共 71 项后端测试，使用独立临时数据库；数据文件在 `backend/data/parcel.db`，普通重启会补齐缺少的样例并保留已有记录。

**管理员**（维护知识库、Prompt、查看全局 AI 调查）：

```powershell
Push-Location backend
try { & .\.venv\Scripts\python.exe -m app.auth.bootstrap_admin your-admin '管理员姓名' } finally { Pop-Location }
```

## 演示路径

| 场景 | 怎么演 |
| --- | --- |
| AI 查物流 | `buyer01` 打开 PE-1001 →「问问这笔订单」→ 发送「这单现在运到哪里了？」；答复附「本次查询 · 查询物流」与「本轮执行记录」。用 `logistics.ps1 advance` 推进后再问一次，答复随最新扫描变化。 |
| 签收争议 | PE-1002 有驿站待取件回执，发「显示签收了，但我没收到」→ 答复说明可前往领取；PE-1001 推到「驿站代收」后发同一句 → 答复指出缺少入库记录，需人工核实。 |
| 人工核实工单 | 从 AI 回复点「提交人工核实」→ 提交工单；`support01` 领取并在工单右侧用「AI 签收调查」查看证据与工具调用 →「用本次调查起草」→ 审核后发布；买家确认解决后结单。 |
| 草稿保护 | 先核对证据并生成草稿，再用 `logistics.ps1 advance` 推进物流后发布——旧草稿不会发给买家，需「重新核对当前依据」再发布。 |

## 目录

```
backend/app/
  assistant/    主 Agent、签收调查子图、回复草稿、运行追踪
  auth/         会话与角色
  knowledge/    知识库、分块、向量检索、混合排序
  logistics/    物流事件、签收凭证
  orders/       订单与包裹
  tickets/      工单、证据版本、队列
  prompts/      Prompt 模板管理
frontend/src/
  views/buyer/    买家端页面
  views/support/  客服端页面
  api/            接口与高德封装
docs/             设计与验收文档
```

## 文档

| 文档 | 内容 |
| --- | --- |
| [第一版设计与开发规范](docs/第一版设计与开发规范.md) | 页面范围、权限、后端分层、分阶段验收 |
| [客服端阶段交接](docs/客服端阶段交接.md) | 客服端范围与交接说明 |
| [需求追踪矩阵](docs/REQUIREMENTS_TRACEABILITY.md) | 需求与实现、验收的对应关系 |
| [PHASE_1_ACCEPTANCE](docs/PHASE_1_ACCEPTANCE.md) | 第一阶段验收记录 |

客服端部分图标、表格、按钮与弹窗沿用了 [TailAdmin Vue 免费版](https://github.com/TailAdmin/vue-tailwind-admin-dashboard/tree/a129ef53946f24eb69cd19bd1819bac869cc27de)，MIT 许可见 `frontend/public/licenses/tailadmin-vue.txt`。
