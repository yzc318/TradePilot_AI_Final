# 那一头后端 · 部署与运行说明

「那一头 / TradePilot AI」的规则判断后端，基于 FastAPI + SQLite + Alembic。

负责：客户持久化、双时区换算与 DST 校验、R01–R10 四态裁决（BLUE / YELLOW / RED / UNKNOWN）、14 天替代窗口、判断历史快照、客户偏好备注、解释文案落地、知乎经验检索与降级。

## 1. 环境要求

- Python 3.11 以上，当前验证版本 3.13
- 规则判断、时间换算、历史与备注不依赖外网
- 知乎检索与真实 AI 解释需要外部配置，未配置时自动降级，不影响主流程
- 时区数据依赖 `tzdata`，已写入 requirements，Windows 下不需要手动装

## 2. 本地启动

### 2.1 创建虚拟环境

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

macOS / Linux 把激活命令换成 `source .venv/bin/activate`。

### 2.2 初始化数据库

```bash
python init_db.py
```

该脚本做三件事：

1. 执行 Alembic 迁移到 head，当前为 `0005`。
2. 客户表为空时写入 3 个演示客户：`cus_001`（纽约）、`cus_002`（柏林）、`cus_003`（东京），全部 `is_demo=true`。
3. 写入演示用地区配置和 2026 / 2027 节假日日历，标记 `data_source=demo_seed`。

已有客户不会被覆盖，删掉的演示客户不会在重启后自动恢复。

### 2.3 启动服务

```bash
python run.py
```

默认监听 `127.0.0.1:8000`。服务启动时也会自动迁移并补种子，所以 2.2 可以省略，但首次部署建议显式跑一次，便于看到初始化结果。

启动后：

- Swagger 文档：`http://127.0.0.1:8000/docs`
- 健康检查：`http://127.0.0.1:8000/health`
- 就绪检查：`http://127.0.0.1:8000/ready`，会校验数据库连接和迁移版本是否等于 head

### 2.4 PyCharm 运行

解释器选 `backend/.venv/Scripts/python.exe`，运行脚本选 `backend/run.py`，工作目录设为 `backend`。仓库内的 `.idea` 已按这个方式配好。

## 3. 演示数据说明

演示客户：

| 客户 ID | 姓名 | 地区 | 时区 | 用途 |
| --- | --- | --- | --- | --- |
| cus_001 | Michael Brown | 美国 · 纽约 | America/New_York | BLUE / RED / UNKNOWN 场景 |
| cus_002 | Sophie Weber | 德国 · 柏林 | Europe/Berlin | YELLOW 桥假场景 |
| cus_003 | 田中健太 | 日本 · 东京 | Asia/Tokyo | RED 节假日场景 |

节假日数据来源：

| 国家 | 来源 | 说明 |
| --- | --- | --- |
| 美国 | https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/ | 联邦法定假日 |
| 德国 | https://www.berlin.de/sen/inneres/buerger-und-staat/feiertage/ | 柏林州假日 |
| 日本 | https://www8.cao.go.jp/chosei/shukujitsu/gaiyou.html | 内阁府法定假日 |

工作时间是演示约定，不是各国法定标准。所有演示数据都带 `is_demo=true` 和 `data_source=demo_seed`，`data_quality` 最高为 `partial`，不能当作生产事实。

## 4. 环境变量

复制 `.env.example` 为 `.env` 后按需修改：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| APP_ENV | local | `local` 才开放 `/docs` 和 `/openapi.json` |
| DATABASE_URL | sqlite:///data/tradepilot.db | 只支持无查询参数的 SQLite 文件 |
| CORS_ORIGINS | ["http://localhost:5173","http://127.0.0.1:5173"] | 不允许通配符 |
| SEED_DEMO_DATA | true | 正式环境必须为 false，否则启动报错 |
| API_KEY | 空 | 配置后所有接口（除 /health）要求 `X-API-Key`，正式环境至少 24 字符 |
| HOST / PORT | 127.0.0.1 / 8000 | 容器内用 0.0.0.0 |
| LOG_LEVEL | INFO | JSON 结构化日志 |
| ZHIHU_ACCESS_SECRET | 空 | 空则知乎检索降级到内置索引 |
| ZHIHU_BASE_URL | https://developer.zhihu.com | 必须是明确的 https 来源 |
| ZHIHU_TIMEOUT_SECONDS | 6 | 1–15 秒 |
| ZHIHU_CACHE_TTL_SECONDS | 604800 | 7 天 |
| ZHIHU_SEARCH_COUNT | 5 | 1–10 条 |

正式环境启动前会校验：`SEED_DEMO_DATA` 必须为 false，`API_KEY` 必须存在且不少于 24 字符。

## 5. Docker 部署

```bash
cd backend
docker build -t tradepilot-backend .
docker run -p 8000:8000 -v $(pwd)/data:/app/data -e API_KEY=<至少24字符> -e APP_ENV=production -e SEED_DEMO_DATA=false tradepilot-backend
```

镜像内数据目录为 `/app/data`，挂载卷后客户、历史、反馈都能保留。容器默认 `HOST=0.0.0.0`。

## 6. 核心接口

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | /api/customer/list | 客户列表 |
| POST | /api/customer/time-check | 规则裁决，返回四态、证据、数据质量、14 天窗口 |
| POST | /api/time/convert | 墙上时间转绝对时刻，处理 DST 跳变与回拨 |
| POST | /api/advice/generate | 按 check_id 生成解释，只读快照 |
| POST | /api/experience/search | 知乎经验检索，带缓存与降级 |
| POST | /api/experience/feedback | 反馈记录，只追加证据，不改历史 |
| GET | /api/customer/history | 判断历史分页 |
| GET | /api/customer/memory | 客户偏好与备注 |

另有客户增删改（POST / PUT / PATCH / DELETE `/api/customer`）与健康检查 `/health`、`/ready`。

### 6.1 企业知识库（Day 11 新增）

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| POST | /api/knowledge/documents | 新增资料 |
| GET | /api/knowledge/documents | 列表，支持 `keyword`、`category`、分页 |
| GET | /api/knowledge/documents/{document_id} | 详情 |
| PUT | /api/knowledge/documents/{document_id} | 整体替换 |
| PATCH | /api/knowledge/documents/{document_id} | 局部更新 |
| DELETE | /api/knowledge/documents/{document_id} | 删除 |
| POST | /api/knowledge/search | 关键词检索，返回 `query_status` 与命中条目 |

字段：`title`、`category`、`content`、`source_name`、`source_url`、`tags`、`is_demo`、`created_at`、`updated_at`。

边界：知识库只是文本资料库，所有返回都带 `used_for_decision=false`，不参与 BLUE/YELLOW/RED 裁决，也不能替代官方节假日日历。检索为 SQLite 关键词匹配（标题、正文、分类、标签），不做向量检索。修改或删除后立即影响检索结果，无需重建索引。

## 7. 统一响应与错误码

所有接口返回同一信封：

```json
{
  "success": true,
  "data": {},
  "error": null,
  "request_id": "abc123",
  "timestamp": "2026-11-28T04:00:00Z"
}
```

失败时 `success=false`、`data=null`，`error` 为 `{code, message, details, retryable}`。

请求头带 `X-Request-ID` 会原样透传，非法则服务端生成；响应头一定回写 `X-Request-ID`，与 body 中 `request_id` 一致。

常见错误码：

| 错误码 | 状态码 | 含义 |
| --- | --- | --- |
| CUSTOMER_NOT_FOUND | 404 | 客户不存在 |
| CHECK_NOT_FOUND | 404 | 判断记录不存在 |
| KNOWLEDGE_DOCUMENT_NOT_FOUND | 404 | 知识库资料不存在 |
| VALIDATION_ERROR | 422 | 请求参数不合法 |
| INVALID_TIMEZONE | 422 | 非法 IANA 时区 |
| INVALID_DATETIME | 422 | 时间格式或取值不合法 |
| OFFSET_MISMATCH | 422 | 时间偏移与来源时区不一致 |
| INPUT_CONFLICT | 422 | 输入互相冲突 |
| UNAUTHORIZED | 401 | 缺少或错误 API Key |
| DATABASE_UNAVAILABLE | 503 | 数据库不可用 |
| DATABASE_NOT_READY | 503 | 迁移未完成 |
| INTERNAL_ERROR | 500 | 未预期异常，凭 request_id 排查 |

## 8. 版本与可追溯

- 规则版本：`ruleset-2026.11-v2`，由 `/health` 返回，也写入每条判断历史。
- 时区数据版本：判断结果与历史记录带 `tzdata_version`。
- 节假日版本：日历表记录 `version`（如 `2026.2`）、`source_url`、`data_source`、`coverage.is_complete`。
- 判断历史不可改写：`judgment_history` 保存客户快照、输入快照、结果快照、规则版本与来源版本。
- AI 解释单独存 `advice_records`，同一 `check_id` 只生成一次，`read_only=true`。

日志为单行 JSON，失败请求带 `request_id`、`path`、`status_code`、`error_code`，可直接用 request_id 串起一次调用。

## 9. 测试与验收

```bash
cd backend
python -m pytest -q
```

353 项测试通过（rc.2 的 343 项 + Day 11 知识库 10 项；其中 4 条“工作日非工作时间”断言按协议校准为 YELLOW），覆盖时区与 DST、四态规则、14 天窗口、UNKNOWN 边界、历史不可变、备注可信度、知乎检索降级、知识库增删改查与检索同步、核心接口的统一信封与错误码。

注意：pytest 退出码在部分 Windows 环境会因清理临时目录被安全策略拦截而返回 1，但测试本身全部通过。用 `--junitxml` 输出报告看 `failures` 与 `errors` 更准确。


## 10. Day5–11 整合（rc.3）

本目录以用户本次上传的 backend (1).zip 为基线，保留迁移 0001–0005，规则引擎、时区换算、客户 CRUD 和历史模型不替换。新增 DeepSeek JSON provider、Prompt V4、输出白名单校验及降级；同 check_id 的解释保持首次生成结果，新增字段写入原有 snapshot JSON。

- `AI_ENABLED=false` 默认不联网；需要真实模型时在本目录 `.env` 填写 `AI_ENABLED=true`、`DEEPSEEK_API_KEY`、`AI_MODEL=deepseek-flash`。
- `python scripts/verify_external.py` 仅配置自查；`--live-ai`、`--live-zhihu`、`--zhihu-quota` 显式真实调用，可能消耗额度。真实 Key 未随包提供。
- 前端读取 advice 的 explanation/opening_message/generation_source；新增 decision_summary/human_reason/suggested_opening/caution/citation_ids/citations/prompt_version/fallback_code。fact_refs 保持原 reason_codes 语义。
- 新增 GET /api/customer/explanations?customer_id=...&check_id=...；PUT /api/customer/memory/{note_id}?customer_id=...；POST /api/customer/{customer_id}/memory 是原写入接口别名。
- 知乎真实上游结果与本地演示参考分开，后者为 DEMO_REFERENCE、is_demo=true、source_url=null；缓存仍为进程内 TTL。设置 ZHIHU_DEMO_FALLBACK=false 时无授权/失败返回空结果。客户关联经验请求仅发送通用检索词。
- 与 Vue 分仓时使用 8000 后端和 5173 Vite 代理 /api；如果本目录旁边有 dist，且 local 模式、SERVE_FRONTEND=true、未配置应用 API_KEY，可在同端口提供已有 Vue 构建产物。
- 正式后端旧库如果就是 0001–0004 链，可备份后升级到 0005（新增 `knowledge_documents`）；旧前端副本或 rc.1 里的 0005 与本包 0005 不是同一份迁移，不得直接混用。
- Day 11 规则校准：工作日非工作时间不再压成 UNKNOWN，改为 YELLOW 并给出 14 天候选窗口；周末缺可核验备注、官方假日数据缺失、未核实限制性备注仍按协议保持 UNKNOWN 或 RED。
- Day 11 输出增强：UNKNOWN 在节假日数据可用时同样返回 `recommended_windows` 与补充备注提示，页面不再只剩一句“无法判断”；四态结论与 `reason_codes` 不变，窗口只作参考建议。
- 验收：353 项 pytest，72 项历史 AI unittest（历史包仅在一体化目录中），5 组 HTTP 演练；未进行真实模型/知乎授权调用、未重建前端。
