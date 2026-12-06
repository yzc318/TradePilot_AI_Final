# TradePilot AI｜11 月 22 日（项目第 3 天）AI 负责人交付报告

> 依据用户提供的 **2026-11-22 开发安排**。本交付仅覆盖 **AI / 知乎集成负责人** 的 3 项工作；
> 不代表前端“双时钟”界面或后端 `time-convert API` 已完成。

## 一、AI 三项任务逐项验收

| 图片中的任务 | 本次交付 | 验收结论 |
|---|---|---|
| 明确时间字段不可改写（`local_datetime` / `timezone` / `utc_offset` 等） | `ai_service/time_guard.py`、`contracts.py`、扩展 JSON Schema、TS 返回类型 | **已实现代码约束** |
| 更新 AI 提示词：只基于规则时间事实解释，不能重新换算时间 | `ai_service/prompt.py` 的 `SYSTEM_PROMPT_V2`、`docs/Prompt_V2_不可改写时间字段.txt`，以及 `service.py` 的输出校验 | **已实现 Prompt V2 和输出保护** |
| 至少 5 组时间测试样例，跨日 / DST / 生效失效 | `fixtures/day3_12_time_scenarios.json`、标准输出、`tests/test_day3_time.py` | **12 组模拟样例已验收** |

## 二、只读时间字段的责任边界

唯一权威是 **后端 time-convert API + 规则引擎**。模型不得新增、删除、替换、
重新换算或修复如下信息：

| 字段 | 含义 | 修改权限 |
|---|---|---|
| `local_datetime` | 后端计算的客户当地 ISO 日期时间（带 UTC 偏移） | **仅后端** |
| `timezone` | 客户时区 IANA 名称（如 `America/New_York`） | **仅后端** |
| `utc_offset` | `-05:00` / `+09:00` 等已解析 UTC 偏移 | **仅后端** |
| `utc_datetime` | 对应的 UTC 时间 | **仅后端** |
| `source_datetime` / `source_timezone` | 原始输入及来源时区 | **仅后端/来源数据** |
| `requested_local_datetime` | 尚未解析的输入本地时间（可表示 02:30 不存在） | **仅后端** |
| `time_resolution` | `valid` / `ambiguous` / `nonexistent` / `unknown` | **仅后端** |
| `dst_state` / `dst_fold` | DST 状态 / 秋季重复时刻的 0 或 1 分支 | **仅后端** |
| `crosses_date` | 后端给出的是否跨日标志 | **仅后端** |
| `rule_effective_at` / `rule_expires_at` | 规则生效 / 失效边界 | **仅后端** |
| `rule_time_state` | `effective` / `not_yet_effective` / `expired` / `unknown` | **仅后端** |
| `checked_at` | 后端校验时刻 | **仅后端** |

**保留历史 V1 字段兼容性**：`status`、`data_quality`、`reasons` 仍为必需字段；
新时间字段均为扩展可选字段。
新增 `time_facts` 在后端解释响应中按原值整体回传（缺失为 `null`），
模型**完全不能生成**这个对象。
`status`、`data_quality`、`reason_texts`、`reason_codes`、`evidence` 也不是模型生成的。

### 强制边界示例（全为模拟值）

后端给出：

```json
{
  "status": "UNKNOWN",
  "data_quality": "verified",
  "reasons": ["模拟规则：春季 DST 切换日的 02:30 在当地不存在。"],
  "timezone": "America/New_York",
  "requested_local_datetime": "2026-03-08T02:30:00",
  "local_datetime": null,
  "utc_datetime": null,
  "utc_offset": null,
  "time_resolution": "nonexistent",
  "dst_state": "unknown"
}
```

AI 不可以把 02:30 自动转换为 03:30，也不能生成 UTC 偏移或改为 BLUE。
只能说明规则数据无法支持联系决定，展示真实的后端规则原因。
若模型失败，仍保留 UNKNOWN 和时间事实，并使用基础说明。

## 三、12 组时间场景

| ID | 测试场景 | 预期检查点 |
|---|---|---|
| D3-01 | 北京 11 月 23 日 00:30 → 纽约 11 月 22 日 11:30 | 向前跨日期，保留 `-05:00` |
| D3-02 | 纽约 11 月 22 日 23:30 → 东京 11 月 23 日 13:30 | 向后跨日期，保留 `+09:00` |
| D3-03 | 纽约 2026-03-08 01:30（春季 DST 前） | `-05:00` 原样展示 |
| D3-04 | 纽约 2026-03-08 03:30（春季 DST 后） | `-04:00` 原样展示 |
| D3-05 | 纽约 2026-03-08 02:30（不存在的本地时刻） | 不应生成 `local_datetime` 或偏移，保持 UNKNOWN |
| D3-06 | 纽约 2026-11-01 01:30（fold=0） | 保留 `-04:00`，不擅自选择另一分支 |
| D3-07 | 纽约 2026-11-01 01:30（fold=1） | 保留 `-05:00`，与 D3-06 是不同 UTC 时刻 |
| D3-08 | 柏林春季 DST 后 03:30 | 保留 `+02:00` |
| D3-09 | 东京普通日期（全年无 DST） | 保留 `+09:00`、not_applicable |
| D3-10 | 规则 `not_yet_effective` | 不提前宣布规则已生效 |
| D3-11 | 规则 `expired` | 不把失效规则解释为依然有效 |
| D3-12 | 客户时区未知 | 不推测本地时间、偏移，保留 UNKNOWN |

覆盖 **美国、日本、德国、中国** 4 个国家/地区使用的时区，
并涵盖跨日、DST 跳时、DST 重复时刻、缺失时区、生效/失效时间。

**重要：** 全部场景为预制模拟后端数据，并非实时客户或真实节假日规则结果。
样例的时区计算由离线参考 Oracle 验证；**AI 解释模块从不进行时区计算**。

## 四、Prompt V2 相比 V1 的更新

- 提示词显式列出所有时间事实的不可改写字段。
- 禁止模型自主补齐、校正、调时、解析不存在时间、选择 fold。
- 模型 JSON 输出仍严格只有 `status`、`data_quality`、`intro`。
- `intro` 不允许包括具体数字、日期、时刻、DST 状态、时区缩写、地域、节假日或客户行为。
- 真实时间由后端按原样展示 `time_facts`，而不是从模型自由文本提取。
- 如发现模型扩展 `utc_offset` 字段、捏造时间、修改状态等，返回 `AI_BAD_OUTPUT`，
  显示模板解释，其他后端事实保持原值。

输出校验中包含保守式文本规则，可以捕获常见越权说法，
**但这不是对任意自然语言幻觉的形式化证明**。
部署时请默认将权威事实区与 AI 润色区分开显示。

## 五、测试与验收结论

运行：

```bash
python -m unittest discover -s tests -v
python scripts/demo_day3.py
```

- 前两天 25 项单测依然通过。
- 第 3 天新增 22 项单测；合计 **47 项通过**。
- 12 组模拟场景生成了权威字段未变的标准解释输出。
- 对模型擅自改写时刻、追加 `utc_offset`、修改状态等情形均做降级验证。

**本次完成的是 AI 负责人的开发交付**，未运行真实的第三方模型、
没有访问用户的知乎账户，也未与不存在于压缩包中的真实后端 `time-convert` 服务联调。
前端双时钟页面、后端 DST 错误处理、真实接口测试仍归对应负责人。
