# TradePilot AI｜2026-11-23（项目第 4 天）AI 负责人交付

> 本交付继续使用 Day1–2 AI ZIP 与 Day3 Prompt V2 / 时间事实保护结构；**不是后端官方节假日引擎的正式验收**。

## 对照第 4 天 AI 任务（来自开发安排图）

| 日程要求 | 文件 | 验收口径 |
|---|---|---|
| 规则 JSON → AI 输入格式 | `ai_service/machine_bridge.py`、`prompt.py` 的 V3 | 从已保存的 `check_id` 规则快照提取 `status/data_quality/reasons/reason_codes/evidence/missing_data/time_facts`；不执行规则 |
| 不修改 status、时间和节假日事实 | `machine_bridge.py`、`service.py`、Prompt V3 | AI 仅回传 `intro`，其他字段来自后端快照；越权输出自动转模板 |
| 规则结果→自然语言样例 | `fixtures/day4_12_machine_results.json`、`fixtures/day4_expected_fallback.json` | 12 组**虚构** machine JSON，覆盖正常工作时间/周末/官方假日标志/客户禁扰/桥假/缺数据等 |
| AI/知乎不可用降级 | `generate_from_snapshot()` | `TEMPLATE` 解释与独立的 `experience.state`；不影响原 `status` |
| 后续联调校验样例 | `tests/test_day4_machine.py`、`scripts/demo_day4.py` | 本地测试无密钥、无第三方接口调用 |

## 第 4 天使用的权威入口

完整生产链路应为：前端向**业务后端**提交 time-check → 规则引擎核验地区、假日、工作时间、客户记忆并保存快照 → 业务后端用经过身份授权的 `check_id` 获取快照 → AI 解释模块只读映射 → 前端展示权威规则状态+可选解释。**不能让浏览器发送自定义的 status 给 AI 取得规则结论。**

```python
from ai_service.machine_bridge import generate_from_snapshot

def load_snapshot(check_id: str) -> dict:
    # 生产后端需在这里验证租户/客户所属关系，并从数据库读取冻结快照
    raise NotImplementedError('由业务后端接入')

result = generate_from_snapshot('已授权的_check_id', load_snapshot)
```

- 可见返回：`status`、`data_quality`、`reason_codes`、`reasons`、`missing_data`、`evidence`、`data_sources`、`recommended_windows`、`window_unavailable_reason`、`time_facts`、`generation_source`、`fallback_code`、`experience`。
- 不可见也不可写：源快照数据不进入模型生成字段；AI 输入为精简机器证据，不包含原始客户备注正文；知乎经验绝不参加裁决。
- 推荐窗口数组来自后端**原样回显**；模块不会计算未来 14 天的时段。该算法参数仍以产品经理签字版协议为准。
- `source_priority`、`tzdata_version` 及官方来源引用由业务后端提供；本包不会用知乎或模型“补官方假日数据”。

## 数据兼容性（第 3 天到第 4 天）

旧 AI 模型输入使用：`local_datetime / timezone / checked_at`。最新业务协议使用：`customer_local_datetime / customer_timezone / evaluated_at`。在可信快照**进入 AI 适配器时**进行一对一拷贝，不做时间换算。原始快照单独保留并原样回传机器事实。`status / data_quality` 不允许映射成其他枚举。

## 重要异常边界

- 用户提交的本地时钟不存在（DST 跳时）或本地时刻重复但未指定 offset：后端时间转换**HTTP 422**。见 `backend_reference/time_convert.py`。
- Day3 老测试样例 D3-05 的 `UNKNOWN + nonexistent` 是一组用于证明 **AI 不修改已给定事实** 的历史模拟负例，**不是**真实 time-convert API 的成功响应契约。生产链路不得把此输入当作成功规则结果。
- 后端规则数据有缺失而输入时间合法：依据后端规则可返回 `UNKNOWN / partial` 或 `RED / partial`。AI 不做选择。
- 快照不存在、未授权、后端规则服务故障：必须直接报错，**不能**用 AI 合成 `UNKNOWN` 伪装为后端成功响应。
- AI/知乎故障：正常展示后端快照，提供 `TEMPLATE` 解释及降级码；不能修改 `RED`、`UNKNOWN` 或推荐窗口。

## 验收状态

自动单测、离线模拟解释和 Vue 展示组件已交付；**未进行真实 OpenAPI 联调/正式节假日数据核验/登录鉴权/数据库持久化/商业模型或知乎付费调用/前端构建验收**。
