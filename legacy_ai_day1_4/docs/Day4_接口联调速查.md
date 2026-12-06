# Day4 接口联调速查（后端优先）

## 既定业务路径

- `POST /api/time/convert`：唯一时间计算入口。建议请求 `local_datetime`（无偏移）、`source_timezone`、`customer_timezone`、`selected_utc_offset?`。示例转换由 `backend_reference/time_convert.py` 提供；实际 API 要由正式后端纳入授权、错误封装后启用。
- `POST /api/customer/time-check`：唯一业务裁决入口。后端负责官方节假日数据、客户禁扰、工作日/周末、工作窗口、missing_data、数据质量和推荐时间；本交付**未实现**正式规则引擎。
- `POST /api/advice/generate`：客户端只提交 `customer_id, check_id`；后端读授权快照，生成解释；参考代码 `backend_reference/advice_route_example.py` 刻意默认 501，必须换真实快照加载器后才可挂载。
- 原有 AI 内部路由 `/api/ai/explain` 仍供可信后端内部使用，有 `AI_INTERNAL_TOKEN` 保护；Vue **不得调用**。

## 状态/质量

- `status`：`RED / YELLOW / BLUE / UNKNOWN`（AI 不能修改）。
- `data_quality`：`verified / partial / unknown`。
- 客户已明确禁扰即使资料不全也可能 `RED + partial`；关键依据不足且没有独立 RED 时不能借 `BLUE` 回避未知。
- `time_resolution`：`valid/ambiguous/nonexistent` 仅由时间处理器生成。异常输入应返回 422，不进入 AI 流程。

## 联调重点

1. time-convert 输入纽约 2026-03-08 02:30 → **422 DST_NONEXISTENT_TIME**；纽约 2026-11-01 01:30 无 offset → **422 DST_AMBIGUOUS_TIME**。
2. 跨日输出必须包含完整日期，不能只显示 HH:mm；AI 无权重新换算或补时间。
3. 后端返回 `RED + partial + missing_data`，状态卡仍然 RED，绝不因知乎说法转 BLUE。
4. 后端未返回可核验备选窗口，`recommended_windows=[]`，且 `window_unavailable_reason` 有明确原因。
5. AI/知乎超时，`generation_source=TEMPLATE`、`degradation.is_degraded=true`，但 `status` 不变。
6. 浏览器不能传客户备注“已核实”、官方节假日证据或任意 status 来代替后端验证。

## 未完成的跨团队工作

业务后端须接真实假日表和版本、客户资料持久化、工作时间/禁扰规则引擎、授权快照库及 14 天候选算法；前端负责人须把展示 Vue 组件连接到真实接口并完成浏览器验收。当前代码只提供时间转换参考、机器结果映射和展示范例，不构成正式业务上线。
