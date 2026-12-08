# 件有回音 · ParcelEcho

件有回音是一款面向本机求职演示的订单物流 AI 客服助手。买家端支持订单、物流时间线和路线查询，客服端通过独立入口进入工单工作台。

## 本机启动与验收

客服端的单层布局、指标卡和图标基于 [TailAdmin Vue 免费版](https://github.com/TailAdmin/vue-tailwind-admin-dashboard/tree/a129ef53946f24eb69cd19bd1819bac869cc27de) 改造，工单和 AI 调查复用其表格、按钮及弹窗组件。原始 MIT 许可见 `frontend/public/licenses/tailadmin-vue.txt`。

在 Windows PowerShell 中进入项目根目录并运行启动脚本。已验证的本机环境为 Python 3.13.9、Node.js 24.13.0 和 npm 11.6.2。

```powershell
Set-Location -LiteralPath 'D:\Vibe-coding\E-commerce-multi-agent'
.\start.ps1
```

打开 [买家登录页](http://127.0.0.1:8765/login) 或 [客服登录页](http://127.0.0.1:8765/manage/login)。脚本首次运行时创建项目虚拟环境、安装锁定依赖并构建 Vue 页面，需要联网下载依赖。日常启动由 FastAPI 在同一个本机端口提供页面和 API。修改前端或更新依赖后，用 ` .\start.ps1 -Setup` 重新安装和构建。前台运行时按 Ctrl+C 停止。若登录地址已经可以打开，直接使用正在运行的实例即可。

| 演示账号 | 密码 | 预期结果 |
|---|---|---|
| buyer01（林禾） | ParcelDemo123 | 登录后进入买家首页，包含 PE-1001 至 PE-1005 五笔演示订单。 |
| buyer02（周予） | ParcelDemo123 | 只有 PE-2001；直接打开 [PE-1001](http://127.0.0.1:8765/buyer/orders/PE-1001) 显示“订单不存在或不可见”。 |
| support01（小舟） | ParcelDemo123 | 从客服入口登录后进入欢迎页，可直接打开工单管理，初始工单队列为空。 |

买家登录页可点击演示账号按钮填入凭证，客服登录页手动输入账号和密码。刷新页面可保留登录，访问受保护页面时，未登录会回到对应入口。普通窗口和无痕窗口可分别登录不同账号。

运行后端回归测试（在项目根目录）：

```powershell
Push-Location backend
try { & .\.venv\Scripts\python.exe -m pytest -q } finally { Pop-Location }
```

数据在首次启动时写入 `backend/data/parcel.db`，普通重启补齐缺少的样例并保留已有记录；测试使用独立临时数据库。可从 `backend/app/orders/router.py` 顺着 `service.py`、`repository.py` 查看一笔订单请求如何经过权限校验并读取 SQLite。

## 第二阶段 · 高德在线地图与物流联动

登录高德开放平台控制台，在「应用管理」创建应用并添加 Key，服务平台选「Web端（JS API）」。保存页面生成的 **Key** 和 **安全密钥**。如果配置了域名白名单，使用与浏览器访问地址一致且控制台允许的本地地址。 [高德申请指引](https://lbs.amap.com/api/javascript-api-v2/prerequisites)

新建 `backend/.env.amap`，按下列 JSON 格式填入凭证。保存后刷新订单详情即可。也可在启动服务的终端设置同名环境变量，环境变量优先。

```json
{
  "AMAP_WEB_KEY": "你的 Web 端 Key",
  "AMAP_SECURITY_CODE": "你的安全密钥"
}
```

网页只接收 Web Key，FastAPI 通过同源代理附加安全密钥。凭证留在本机环境中。缺少配置或地图服务不可用时，页面继续显示物流时间线和最后记录地点。 [高德安全密钥代理说明](https://lbs.amap.com/api/javascript-api-v2/guide/abc/jscode)

### 验收

1. 启动服务后，用 `buyer01` 登录，打开 [PE-1001 便携手冲咖啡壶](http://127.0.0.1:8765/buyer/orders/PE-1001)。在项目根目录另开一个 PowerShell 窗口。
2. 运行 `.\logistics.ps1 reset`，将这张演示订单恢复到“运输中 · 上海青浦转运中心”。时间线显示两条已发生记录，地图显示后续计划节点。
3. 保持物流追踪页打开，运行 `.\logistics.ps1 advance`。页面会补齐苏州、合肥和信阳的模拟中转扫描，最新节点变为“派送中 · 罗山江淮配送点”。
4. 再推进一次，运单阶段变为“待取件”，时间线出现“驿站代收 · 华北水利水电大学江淮校区菜鸟驿站”。地图终点使用校区点位。
5. 可继续推进到同一驿站的取件记录。此时状态变为“已签收”，地图位置保持在驿站；在最后节点继续推进不会产生重复记录。再次运行 reset 即可复演。

脚本默认只修改 PE-1001 的物流事件和订单状态。可用 `.\logistics.ps1 advance -Order PE-1002` 指定另一笔演示订单。高德提供在线底图，实线连接已扫描节点，浅色虚线连接已知的后续节点。卡车代表最近有坐标的扫描位置。PE-1003 可演示跨城运输，PE-1004 可演示上门签收，PE-1005 可演示运输异常。

## 第三阶段 · 用 AI 查物流

在 `backend/.env.deepseek` 写入一行新的 DeepSeek API Key（仅密钥本身）。该文件受 Git 忽略，保存后可以直接重新发送问题，也可以在启动后端前设置 `DEEPSEEK_API_KEY`。本机文件优先。模型使用 `deepseek-flash`，凭证只由后端读取。

1. 用 `buyer01` 登录。从首页问“你能做什么？”，进入「回音助手」查看答复。
2. 打开 PE-1001，点「问问这笔订单」，发送“这单现在运到哪里了？”。回复下方的「本次查询」应显示「查询物流」，答案应匹配订单详情的最新物流节点。
3. 在同一个终端项目目录运行 `.\logistics.ps1 advance` 推进一步，再问一次。用 `.\logistics.ps1 reset` 可恢复起点。

没有选择订单时，助手可以列出当前买家自己的订单以便确认。已完成的问答保存在本机数据库中，同一买家在不同浏览器登录后可读取同一份历史。回复生成时逐段显示，切换关联订单会开始新的会话。

## 第四阶段 · 验收签收争议

1. 用 `buyer01` 登录。打开 PE-1002，从「问问这笔订单」发送「显示签收了，但我没收到」。该运单有驿站待取件回执，答复应说明可前往领取。
2. 用 `.\logistics.ps1 advance` 将 PE-1001 推到「驿站代收」。若从起点开始，需要推进两次。对 PE-1001 发送同一句话，答复应指出缺少入库记录，仍需人工核实。
3. 用 `support01` 登录「AI 配置与调查」。输入订单号查看该订单的多次调查，或输入买家答复中的调查编号定位一次问答。留空展示最近 30 次。展开后可顺着主 Agent 发起、子 Agent 读签收扫描和补查、子 Agent 返回结论、主 Agent 生成答复查看。

## 第五阶段 · 验收人工核实工单

1. 用 `buyer01` 打开 PE-1001。物流需要停留在「驿站代收」。从起点推进两次即可到达这一步。点击「问问这笔订单」，输入「显示签收了，但我没收到」。
2. 在助手回复下点「提交人工核实」，检查工单描述后点「提交工单」，再打开「查看工单详情」。
3. 用无痕窗口登录 `support01`，在「工单管理」打开该工单。核对买家原话、运单、签收记录和待核实事项，点击「开始核实」。
4. 在项目根目录运行下面的脚本，将 `1` 替换为新工单号。然后在客服详情点击「刷新工单」，阅读模拟驿站反馈。

```powershell
.\station-feedback.ps1 -Ticket 1 -Result found
```

5. 客服在「订单与物流」点击「核对物流证据」，展开「查看原始记录」，核对签收扫描、凭证和最近驿站反馈。点击「按建议生成草稿」，审核后填入回复框，按需编辑并发布。也可以直接手写回复。买家刷新工单详情后，可以看到公开回复和「待买家确认」。
6. 买家点「确认已解决」，再点「确认结单」。两端刷新后显示「已解决」。物流时间线仍保留「驿站代收」记录。

可先用 `-Result missing` 验证另一条分支。客服发布「暂未找到」后，工单进入「待买家补充」。买家在工单详情留言后，工单回到「核实中」，客服刷新列表会看到「买家已补充」。此时可以再用 `found` 模拟新的核实结果。每次复演可重新发起一次 AI 调查。

也可用 PE-1005 新建「物流异常」工单，在客服端核对最近的运输异常扫描和上一条物流记录。没有承运方异常标记时，运输中满 48 小时未更新会提示客服核查交接。按建议发布「同步进展，继续核实」后，买家能看到公开回复，工单仍处于「核实中」。

## 签收争议演示场景

买家打开自己的模拟订单，在时间线和小地图上查看包裹最近一次有记录的地点，直接就这笔订单向 AI 提问。调查会区分快递签收、驿站入库和本人取件。若记录显示“驿站代收”，助手可以继续查这张运单的入库记录；若缺少能说明去向的凭证，则向买家说明已确认的事实与待核实的问题。

买家确认提交后，客服接手一张带有原话、证据和调查记录的工单。管理端可以查看当前生效的 AI 配置，并追踪每次工具调用。客服根据模拟驿站反馈发布进度，买家在原订单查看答复，确认问题解决后结单。

## 知识库混合检索

使用 Docker Desktop 在本机启动 Milvus 和 Ollama。片段原文和生效版本保留在 SQLite，Ollama 的 BGE-M3 生成向量，Milvus 存储和检索向量。应用用倒数排名融合（RRF）合并全文与向量结果。服务端再次核对版本和可见范围，旧版本或下架文档的向量不参与检索。

```powershell
docker compose -f compose.knowledge.yml up -d --wait
docker compose -f compose.knowledge.yml exec ollama ollama pull bge-m3
$env:KNOWLEDGE_MILVUS_URL = 'http://127.0.0.1:19530'
.\start.ps1 -Setup
```

首次拉取模型需要联网。已有后端实例时，先停止该实例，再从设置了环境变量的 PowerShell 窗口启动。首次构建新版页面后，后续启动可省略 `-Setup`。客服端可以通过「知识库 → 检索测试」对比全文、向量和混合三种方式。工单草稿助手和买家公开 FAQ 默认使用混合检索。未设置 `KNOWLEDGE_MILVUS_URL` 时继续使用 SQLite 全文检索。启用后若向量服务故障，混合查询会退回全文检索，新版本发布会保留原生效版本并提示重试。

已有 Windows 版 Ollama 时，也可用 `docker compose -f compose.knowledge.yml up -d --wait milvus` 仅启动 Milvus，然后用本机 Ollama 执行 `ollama pull bge-m3`。后端沿用默认的本机 Ollama 地址。

首次启用混合检索或更换嵌入模型后，为已有的生效文档补建向量。在设置了同样环境变量的 PowerShell 中，从仓库根目录运行：

```powershell
Push-Location backend
try { & .\.venv\Scripts\python.exe -m app.knowledge.indexing } finally { Pop-Location }
```

如需修改连接，可设置 `KNOWLEDGE_OLLAMA_URL`（默认 `http://127.0.0.1:11434`）、`KNOWLEDGE_EMBED_MODEL`（默认 `bge-m3`）、`KNOWLEDGE_EMBED_DIMENSION`（默认 `1024`）和 `KNOWLEDGE_MILVUS_TOKEN`（有鉴权时设置）。向量相似度下限由 `KNOWLEDGE_VECTOR_MIN_SIMILARITY` 控制，默认 `0.5`，可依据检索测试调整。如果多个 SQLite 数据库共用一个 Milvus 实例，应给每个库设置不同的 `KNOWLEDGE_MILVUS_COLLECTION` 前缀。文档发布或下架后 SQLite 会立即切换检索范围，Milvus 中的历史向量仍会保留。

## 开发计划

| 阶段 | 可验收的结果 |
|---|---|
| 买家登录与订单 | 两个演示买家各自登录，只能查看自己的订单和详情。 |
| 物流可视化与查件 | 脚本推进物流后，时间线、小地图和 AI 回复反映同一条最新记录。 |
| 签收争议调查 | 同一句“没收到”可触发不同的补查路径，并能追溯每次工具调用。 |
| 人工核实 | 客服跟进异常，买家查看公开回复，确认解决后结单。 |

## 技术方案与项目进度

前端采用 Vue 3，后端采用 Python、FastAPI 和 SQLite。计划使用 LangChain 与 LangGraph 编排主 Agent 和物流调查子 Agent，由后端调用 DeepSeek Flash。订单、运输事件和驿站反馈均使用模拟数据。

订单查询、物流展示、AI 查件、签收争议调查和人工核实已接入。页面范围、权限、后端分层和分阶段验收标准见[第一版设计与开发规范](docs/第一版设计与开发规范.md)。
