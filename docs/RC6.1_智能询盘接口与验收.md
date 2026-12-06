# TradePilot AI · RC6.1 | Day12 交付与验收

## 1. 合并依据
- 1号 `TradePilot_AI_RC5.1_前端显示修正版.zip` 与2号 `TradePilot_AI_RC5.1_前端与启动修正版.zip`：逐文件 SHA-256 比较，业务前端相同。2号修改 Launch_TradePilot.vbs、README.md、launch_gui.pyw、start-backend.cmd、start-local.cmd，新增 backend/prepare-venv.cmd。采用2号为前端及启动基线。
- 3号 `那一头_Day12后端代码_20261201.zip`：覆盖正式 backend 同名文件，保留2号独有的环境准备脚本；Day12 后端含 inquiries 迁移、经验聚合、规则关注点和新测试。
- 保留原迁移链 0001–0007，不另造迁移；新增询盘结果元数据保存在原 reply_draft JSON 中，不改规则引擎代码。
- 修复启动器的 RC5.1/0006 硬编码版本门槛为 RC6.1/0007；Windows 备选脚本改为已测试依赖集。

## 2. 12月1日 AI 负责人任务
| 任务 | 实现 |
|---|---|
| 提示词模板 | `backend/app/inquiries/generation.py`，PROMPT_VERSION=tradepilot-inquiry-v2.0 |
| 摘要、回复、注意事项 | 本地原文抽取 + 单次模型选择 A/B/C + 后端生成，英文/中文/自动识别；模板降级 |
| 企业知识库、知乎经验 | `references.py`，本地原文片段、引用ID、版本与字符位置；可选通用主题知乎检索、本地演示参考 |
| JSON Schema / Pydantic | 严格 Choice 模型，仅 A/B/C，拒绝额外字段、重复键、非批准输出；接口响应模型与来源标签 |
| 多场景测试 | 询价、采购、样品、规格、跟单、信息不足；外部失败、隐私、规则隔离、记录持久化 |

AI 设计决策：不发送原始客户邮件和企业资料到外部模型，也不允许模型自由生成未经核验的价格、库存、交期等。真实 AI 输出是受约束的表达结构选择，不是自由文本抽取；字段抽取由 Day12 的本地正则规则完成。复杂、模糊、多产品或多数量询盘仍需人工校对。知识库引用是检索匹配，不保证资料已核实或完整覆盖问题。
`parse_source=RULE` 始终表示本地抽取，`reply_draft.source=AI` 仅在模型成功返回合规结构选择时出现；否则 TEMPLATE。AI 不写规则 status、日期、时区和证据。注意事项不进入外发草稿正文。

## 3. API 协议（沿用 Day12）
请求 `POST /api/inquiry/parse`，JSON 示例：
```json
{
  "inquiry_text": "Please quote 5000 pcs of LED panel light, target price USD 3.5/pc FOB Shenzhen, delivery by 2026-12-20.",
  "customer_id": "cus_001",
  "scheduled_at": "2026-11-25T23:00:00+08:00",
  "source_timezone": "Asia/Shanghai",
  "save": true,
  "reply_language": "auto",
  "use_ai": false,
  "use_knowledge": true,
  "use_zhihu": false
}
```
保留旧字段，新增可选请求字段：
- `reply_language`: zh（兼容旧默认）、en、auto；页面默认 auto。
- `use_ai`: 默认 false；需配置 AI_ENABLED=true 和有效模型密钥。
- `use_knowledge`: 默认 true，本地检索。
- `use_zhihu`: 默认 false；开启后仅用通用业务主题及国家类别搜索。默认展示明确标记的本地演示参考（若开启 fallback）。
- `scheduled_at`: 必须关联 customer_id；北京时间使用 +08:00，不把交货日期当联系时间。

返回统一信封 `success/data/error/request_id/timestamp`。`data.structured` 包含 intent、product、quantity、delivery_date、delivery_text、price、trade_term、destination、specifications、summary；`pending_items` 是缺项；`timing` 只读规则快照。`reply_draft` 保留 subject/body/source/language/editable，并新增 cautions、knowledge_references、experience_references、knowledge_status、experience_status、fallback_code、prompt_version、summary_source、choice。外部失败在 degradation 中标记。
知识库引用含 document_id、citation_id、snippet、snippet_start、snippet_end、updated_at、source_name、source_url、is_demo；used_for_decision=false。知乎检索标明 source_type 和未核验可靠性。历史记录中保存回复 JSON 和规则快照，便于追溯。
- GET `/api/inquiry/records`：customer_id/status/page/page_size。
- GET `/api/inquiry/records/{inquiry_id}`：读取原文、生成结果及引用。
- PATCH `/api/inquiry/records/{inquiry_id}/status`：NEW/IN_PROGRESS/CLOSED。
- POST `/api/inquiry/records/{inquiry_id}/timing`：customer_id/scheduled_at/source_timezone，可选 deadline_at；服务端复用规则窗口并按截止时间剪裁。该接口只复查时机快照，不重生成历史邮件。
- DELETE `/api/inquiry/records/{inquiry_id}`：删除记录。
当前完整 OpenAPI：同目录 `openapi_rc61.json`。

## 4. 测试与局限
实际环境 Python 3.13.5 / Linux，依赖版本以 backend/requirements-tested.txt 为准。真实 HTTP 用临时 SQLite 数据库，未携带用户数据和密钥。
- 6 个现有及新增功能页面 HTTP GET 200，已检查实际分发 JS 包包含询盘入口。
- 6 种样例：产品、数量、意图、回复语言、保存，及未配置 AI/知乎时降级；读取、状态修改、删除、引用持久化通过。
- 四态真实 HTTP：BLUE 2026-11-25 23:00、YELLOW 2026-11-20 14:30、RED 2026-11-26 23:00（演示 Michael Brown），UNKNOWN（新建非演示美国客户，缺少已核验资料）。与 `/api/customer/time-check` 状态和原因码一致。
- 启动器 check_ready 函数已通过运行中的真实 HTTP 服务检查。
- 新询盘页面及修改后主 JS bundle 的 `node --check` 通过；Vue 源码导航同步更新，但未重新完整 npm 构建。
- Chromium 真机式 UI 自动化被环境管理策略拦截 (`ERR_BLOCKED_BY_ADMINISTRATOR`)；复制按钮、交互布局与 Windows 启动器图形窗口仍需真机复验。
- 未调用真实知乎直答或搜索，无密钥/额度实测，不冒充模型实测。AI 成功及异常路径通过模拟 provider 单元/接口测试。
- 未发布云端；现有 Render 配置仅供团队演示。公开部署须自行确认服务费用、授权与数据安全。

## 5. 本次最终回归结果

- 全量后端及 AI 测试：**507 passed in 93.58s**。
- 智能询盘专项：**49 passed in 9.08s**（包含在507项中，不重复计数）。
- 六功能页面 HTTP：6/6；六类询盘 HTTP：6/6；四态与权威规则接口比对：4/4。
- 保存、查询、状态修改、删除、知识库引用、AI / 知乎降级：实际 HTTP 通过。
- 无真实外部模型、Windows UI 或公网部署验收结论。Chromium 本地访问被环境策略阻断。

### 四态实际联调数据

| 状态 | 北京时间 | 后端原因码 |
|---|---|---|
| BLUE | 2026-11-25T23:00:00+08:00 | INSIDE_BUSINESS_HOURS |
| YELLOW | 2026-11-20T14:30:00+08:00 | OUTSIDE_BUSINESS_HOURS |
| RED | 2026-11-26T23:00:00+08:00 | OFFICIAL_PUBLIC_HOLIDAY |
| UNKNOWN | 2026-11-25T23:00:00+08:00 | REGION_MAPPING_INCOMPLETE, HOLIDAY_DATA_MISSING, INSUFFICIENT_EVIDENCE |

### 六场景实际联调数据

| 场景 | 提取产品 | 数量 | 回复语言 |
|---|---|---|---|
| 询价 | LED panel light | 5000 pcs | en |
| 采购 | 铝合金支架 | 500 件 | zh |
| 样品 | cotton bag | 2 samples | en |
| 规格 | stainless steel bottle | 3000 sets | en |
| 跟进 | 待确认 | 1200 cartons | en |
| 信息不足 | 待确认 | 待确认 | en |
