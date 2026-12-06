# TradePilot AI｜11 月 20–23 日 AI 负责人整合交付包

> 对照用户提供的两张开发任务表编制。源项目只有 Vue 前端 ZIP，**未提供后端规则引擎或真实 API 凭证**。
> 本包提供 AI 解释服务、知乎官方适配器、10 组纯模拟测试数据、Prompt V1、接口契约和自动化测试。
> 不虚构任何真实客户规则计算结果、节假日事实或第三方接口调用成功记录。

## 当前完成情况（截至 2026-11-23）

- ✅ AI 模型调用方案：DeepSeek Chat Completions JSON Mode，服务端密钥，可选启用。
- ✅ Prompt V1：只能解释后端计算结果，不能修改规则、时间、节假日与结果颜色。
- ✅ 规则输入 / AI 返回 JSON 合同：沿用原前端 `status`、`data_quality`、`reasons`。
- ✅ 返回字段和越权输出校验：不合格时自动使用可审计的模板解释。
- ✅ 10 组模拟规则结果、10 组标准解释、演示脚本。
- ✅ AI 超时/鉴权失败/空响应/无效 JSON/越权建议等降级。
- ✅ 知乎**官方**站内搜索及额度查询的接口封装，保留作者、URL、摘要、编辑时间等溯源字段。
- ✅ 72 项本地单元测试通过（其中使用模拟模型响应，未触发商业 API）。
- ⏳ 真实模型调用、余额核实、知乎账户授权/配额、真实搜索联调：**尚未验证**（需要用户本人配置密钥）。
- ⏳ 与后端真实规则引擎的业务联调：**尚未验证**（项目 ZIP 未包含规则引擎）。
- ⏳ FastAPI 实际部署、前端真实页面端到端验证：待联调。

## 文件导航

```text
ai_service/
  contracts.py       输入数据结构及强校验
  templates.py       规则驱动的保底中文解释（不依赖 AI）
  prompt.py          Prompt V1、消息构建
  model.py           DeepSeek JSON Mode 适配器
  service.py         AI 输出验证 + 降级编排
  zhihu.py           知乎官方站内搜索 + 配额查询
  api.py             可选 FastAPI 内部接口（强制内部 token）
fixtures/
  day2_10_cases.json          10 组模拟输入
  day2_expected_outputs.json  10 组标准解释输出
scripts/
  demo.py             不联网演示
  verify_model.py     显式执行真实模型验证（可计费）
  verify_zhihu.py     先查额度，--search 才触发搜索
tests/
  test_ai.py          单元测试
docs/
  Day1_AI任务交付.md
  Day2_AI任务交付.md
  Prompt_V1.txt
  知乎官方接口验证记录.md
  前后端对接指南.md
  rule_result_v1.schema.json
  explanation_response_v1.schema.json
frontend_integration/
  ai.types.ts         可拷贝到 Vue 项目的返回类型
```

## 立即验证，无需第三方依赖、密钥或网络

在本包根目录运行：

```bash
python -m unittest discover -s tests -v
python scripts/demo.py
```

`demo.py` 读取 10 组**模拟规则输出**，展示解释并更新 `fixtures/day2_expected_outputs.json`。
注意：不执行规则计算，不推断真实假日/夏令时，只处理预先给出的规则结果。

## 可选：本地启动 FastAPI 适配器

需 Python 3.10+（建议 3.11+；时区库依赖操作系统 IANA 数据）。

```bash
python -m pip install -r requirements-api.txt
# 复制 .env.example 为 .env 并在运行进程环境中配置；本项目不自动加载 .env
# 示例（macOS / Linux）：
export AI_INTERNAL_TOKEN='请更换为强随机密钥'
export AI_ENABLED=false
uvicorn ai_service.api:app --host 127.0.0.1 --port 8010
```

内部接口（由**你的后端服务**调用，切勿在 Vue 中发送或保存内部 token）：

```bash
curl -X POST http://127.0.0.1:8010/api/ai/explain \
  -H 'Content-Type: application/json' \
  -H "X-Internal-Token: $AI_INTERNAL_TOKEN" \
  -d '{"rule_result":{"status":"RED","data_quality":"verified","reasons":["规则引擎标记不在允许联系窗口"]}}'
```

调用结果默认走 `generator="template"`；设置 `AI_ENABLED=true` 和 `DEEPSEEK_API_KEY` 后
才会尝试真实模型请求。若模型失败，**业务字段仍然返回原规则引擎状态**。

## 接入现有前端

用户 ZIP 中 `src/types/time.ts` 已定义：
`ContactTimingResult { status, data_quality, reasons, checked_at? }`。
请让后端 `/api/customer/time-check` 首先返回这个真实结果，再在服务端调用 `/api/ai/explain`，
将 AI 解释附着到响应或由另一个经过认证的业务接口返回。详见 `docs/前后端对接指南.md`。

禁止把 `DEEPSEEK_API_KEY`、`ZHIHU_ACCESS_SECRET` 或 `AI_INTERNAL_TOKEN` 暴露为 `VITE_` 变量。

## 知乎授权说明

官方文档已核实站内搜索、额度查询端点，但这个包**没有也不能替代账户授权**。
没有 Access Secret 时返回 `ZHIHU_NOT_CONFIGURED`，不得显示伪造的文章来源。
实时额度和商业价格以用户账户实际结果及官方价格页为准。

## Windows CMD 运行方式

```cmd
cd /d "解压后的交付包路径"
py -m unittest discover -s tests -v
py scripts\demo.py

REM 可选，需联网安装 FastAPI：
py -m pip install -r requirements-api.txt
set AI_INTERNAL_TOKEN=换成你自己的强随机内部密钥
set AI_ENABLED=false
py -m uvicorn ai_service.api:app --host 127.0.0.1 --port 8010
```

如要使用真实模型，请在**后端进程**设置 `AI_ENABLED=true` 和
`DEEPSEEK_API_KEY=...`。只在自己了解账号配额与费用后运行。


---

## 11 月 22 日（第 3 天）新增：不可改写时间事实和 Prompt V2

第 3 天对应 AI / 知乎集成负责人的三项任务已并入此包：

1. 在 `ai_service/time_guard.py` / `contracts.py` 为后端时间事实提供数据结构与输入完整性校验。
   `local_datetime`、`timezone`、`utc_offset`、`utc_datetime`、`dst_fold`、`crosses_date`
   及生效/失效时间等都由后端提供，AI 不能修改或自行计算。
2. `ai_service/prompt.py` 运行时默认 **Prompt V2**（V1 内容仍保存用于追溯）。
   模型生成的 `intro` 不能包含具体时间或日期；后端时间通过 `time_facts` 对象原样展示。
   模型擅自加时刻、改 `utc_offset` 或返回非法 JSON 时，自动使用基础解释。
3. `fixtures/day3_12_time_scenarios.json` 提供 **12 组模拟输入**，
   `fixtures/day3_expected_outputs.json` 提供全部对应的确定性标准输出。
   跨日、美国/欧洲 DST、美国重复/不存在时刻、时间规则未生效/已过期和缺失时区都已覆盖。
4. `tests/test_day3_time.py` 新增 22 项测试，总计 **47 项本地单元测试通过**。
5. `docs/Day3_AI任务交付.md` 和 `docs/AI输出限制_时间场景.md` 描述交付状态与责任边界。

**Day3 单独运行演示：**

```bash
python scripts/demo_day3.py
python -m unittest discover -s tests -v
```

注意：`scripts/demo_day3.py` **不连接真实 `time-convert` API**。
这只是对后端已提供时间事实的“AI 不改写”演示，不应据此宣称后端功能验收通过。

Python 官方资料（用于离线 fixture 的 DST 合理性验证）：
- https://docs.python.org/3/library/zoneinfo.html
- https://www.nist.gov/pml/time-and-frequency-division/popular-links/daylight-saving-time-dst

### Day3 新增文件索引

```text
ai_service/time_guard.py
tests/test_day3_time.py
scripts/demo_day3.py
fixtures/day3_12_time_scenarios.json
fixtures/day3_expected_outputs.json
docs/Day3_AI任务交付.md
docs/AI输出限制_时间场景.md
docs/Prompt_V2_不可改写时间字段.txt
docs/Day3_本地验收记录.md
```

之前的 Day1、Day2 原有接口、知乎封装、Prompt V1 文档及测试依旧保留。


---

## 11 月 23 日（Day4）新增 + Day3 时间转换入口合同校验

本包包含从原始 Day1–2 ZIP、已交付 Day3 AI 代码，再扩展 Day4 只读机器解释流程的完整项目。

- `ai_service/machine_bridge.py`：后端授权后的 `check_id` 快照映射，不允许模型更改原始业务结论。
- `ai_service/prompt.py`：新增 Prompt V3（保留 V1/V2 以供审计）。
- `fixtures/day4_12_machine_results.json`：12 组仅供测试的规则 JSON，涵盖工作日、周末、官方假日证据、客户禁扰、桥假和缺失数据。**绝非实时日历事实。**
- `tests/test_day4_machine.py`：AI/知乎降级、提示词约束、状态不可改写、拒绝不可信快照等测试。
- `backend_reference/time_convert.py`：独立的参考时间转换器；DST 不存在或重复未消歧的输入应在接口层 422，不进入正常规则 AI 解释流程。
- `frontend_integration/TradePilotRulePanel.vue`：可拷贝的前端只读展示示例，未经实际 Vue 项目构建/联调。
- `.github/workflows/tests.yml`：GitHub Actions 上离线测试。

**本地运行：**

```bash
python -m unittest discover -s tests -v
python scripts/demo_day3.py
python scripts/demo_day4.py
python scripts/demo_time_convert.py
```

**请先读：** `README_GitHub上传说明.md`、`docs/Day4_AI任务交付.md` 和 `docs/Day4_接口联调速查.md`。

**仍需接入：** 真实业务后端的官方节假日/工作时间/客户禁扰判断、客户持久化、14 天候选窗口算法、数据库中已授权快照的读取及正式前端联调。本交付**不声称这些环节已完成**。
