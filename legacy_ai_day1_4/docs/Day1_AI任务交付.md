# 11 月 20 日（第 1 天）AI 负责人任务交付与验收

**当天目标对应任务表：** 完成 AI 接入方案、知乎官方授权/接口可用性检查、规则 JSON 到中文解释协议、Prompt V1、AI/知乎异常降级方案。

| 原任务 | 交付物 | 本地交付状态 | 尚需真实联调 |
|---|---|---|---|
| 确定 AI 模型、调用方式、API Key、额度 | `model.py` + `.env.example` + 本文 | 方案与安全配置完成 | 配置实际密钥、检查额度与成本 |
| 核查知乎官方接口授权、检索能力和额度 | `zhihu.py` + `知乎官方接口验证记录.md` | 官方端点/字段核对、封装完成 | 账号授权、真实搜素和配额实测 |
| 规则 JSON → 自然语言转换协议 | `contracts.py`、`service.py`、两份 JSON Schema | 完成 | 与规则负责人签署字段合同 |
| 编写 Prompt V1（职责、约束） | `prompt.py`、`docs/Prompt_V1.txt` | 完成 | 真实模型压力测试 |
| 设计 AI、知乎异常降级 | `templates.py`、`service.py`、`zhihu.py` | 完成并通过单测 | 生产告警和可观测性接入 |

## 模型方案 V1

默认选择 DeepSeek 提供的 Chat Completions JSON Mode，理由：有官方 JSON 输出文档，服务端调用，
中国开发团队较易操作；通过 `AI_MODEL` 可指定兼容模型。示例默认模型名为 `deepseek-flash`，
**是否有权使用以及实际计费额度必须以控制台为准**，不能视为已经开通。

- 调用位置：后端，绝不浏览器直接调用；HTTPS `POST https://api.deepseek.com/chat/completions`
- 密钥：环境变量 `DEEPSEEK_API_KEY`，不打印、不写入 ZIP、不提交 Git。
- JSON 输出：`response_format={"type":"json_object"}`；官方也提示可能返回空内容。
- 响应：超时 9 秒、响应体上限、严格 JSON 校验；不自动重试收费请求。
- 输入：仅提供规则引擎输出，客户资料和知乎原始文章不作为改判事实来源。
- 分离职责：**规则引擎裁决，AI 负责语言表达，知乎只提供可追溯的辅助经验。**
- 费用：未提供真实 API Key，不作额度/费用数值假设。正式启用前设置预算上限、请求记录、限流。

DeepSeek 官方参考：https://api-docs.deepseek.com/zh-cn/guides/json_mode/

## 规则 JSON → AI 解释合同

规则判断由后端产生。以下为一个**模拟**结果：

```json
{
  "status": "RED",
  "data_quality": "verified",
  "reasons": ["模拟规则：当前计划不符合客户允许联系时间窗口。"],
  "checked_at": "2026-11-21T20:00:00+08:00",
  "local_datetime": "2026-11-23T01:30:00-05:00",
  "timezone": "America/New_York",
  "rule_version": "V1-MOCK",
  "reason_codes": ["OUTSIDE_CONTACT_WINDOW"],
  "evidence": [{"code":"OUTSIDE_CONTACT_WINDOW","detail":"模拟规则：处于禁止时段","source":"fixture_only","verified":true}]
}
```

**沿用现有 Vue 项目既有字段**：`status`, `data_quality`, `reasons`, `checked_at?`。
`local_datetime`, `timezone`, `rule_version`、`reason_codes` 和 `evidence` 是补充性可选字段，待后端确认。
所有携带的时间都须有 UTC 偏移；时区使用 IANA 标识。

AI 输出固定含：
- `status`, `data_quality`：后端原样透传，**模型无法修改**
- `summary`、`reason_texts`、`recommendation`、`warnings`：确定性模板输出
- `ai_narrative`：**可选**，仅在模型返回合格 JSON 后显示一句自然语言
- `generator`: `model` / `template`
- `fallback_code`：AI 未使用、错误或不可用时的代码
- `checked_at`, `local_datetime`, `timezone`, `rule_version`, `reason_codes`, `evidence`：原样回传

**重要**：本方案限制 AI 文字段的事实自由度，把确定性建议和真实依据与生成文字隔离。
正则校验并不保证模型绝对无幻觉，因此 UI 必须以 `summary/reason_texts/recommendation`
等权威字段为主，不得让自由文本覆盖这些字段。

## 异常降级矩阵

| 情况 | 降级代码（示例） | 页面行为 |
|---|---|---|
| 未启用模型 | AI_DISABLED | 模板解释，状态不变 |
| 未配置 API Key | AI_MISSING_KEY | 模板解释，状态不变 |
| 401/403 | AI_AUTH_ERROR | 模板解释，需检查密钥 |
| 429 | AI_RATE_LIMIT | 模板解释，服务端可另行告警 |
| 网络/超时 | AI_NETWORK_ERROR | 模板解释，状态不变 |
| 非 JSON/空响应/截断 | AI_BAD_OUTPUT 或 AI_BAD_ENVELOPE | 模板解释，状态不变 |
| 模型试图修改 RED/UNKNOWN、凭空报时间 | AI_BAD_OUTPUT | 丢弃生成文本，模板解释 |
| 知乎无授权/429/超时 | ZHIHU_* | 只隐藏“知乎经验”，规则解释仍可用 |
| 后端规则结果不合法 | 422 / ContractError | 不调用 AI，不伪造任何规则状态 |

## 当日验收结论

**可交付：** 方案、Prompt、合同、校验和降级代码、官方接口封装。
**不可声称已完成：** 真实模型余额/授权、实际知乎搜索返回、后端规则引擎已联调。
