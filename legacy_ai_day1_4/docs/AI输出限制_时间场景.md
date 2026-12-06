# AI 输出限制说明（第 3 天 · 前后端共同遵守）

**最高原则：后端计算时间，规则引擎做判断，AI 只做解释。**

## 规则结果优先级

1. `status` 的 BLUE/YELLOW/RED/UNKNOWN 不得由 AI 改动。
2. 时间字段（包括 `local_datetime`、`timezone`、`utc_offset`、`utc_datetime`、`dst_fold`、
   `time_resolution`、`crosses_date`、生效 / 失效时间）必须由可信后端计算并直接展示。
3. AI 不生成新的时间事实；`intro` 只能提供概括说明，不能提“明天上午九点”等新时刻。
4. 规则引擎报不存在的当地时间，AI **不能自动纠正到下个有效时刻**。
5. 重复的当地时间必须由后端明确 `dst_fold`、偏移和 UTC 时刻；AI 无权选择。
6. `UNKNOWN` 不能说可以联系；`RED` 不能鼓励联系；`BLUE + partial` 仍要求人工核实。
7. 模型失败 / 知乎不可用时继续返回后端事实和安全模板；绝不自行计算。
8. 知乎回答和经验仅作来源明确的旁注，不能作为时区、DST、假日或可联系判断依据。

## 输入异常怎么处理

- `timezone` 不是 IANA 时区 → 拒绝，返回合同校验错误；不能凭国家名猜测。
- `utc_offset` 与 `local_datetime` **字面偏移**不一致 → 拒绝；不能替换成猜测值。
- 02:30 不存在且 backend 已标注 `nonexistent` → 不能携带成功解析的 `local_datetime` / UTC 偏移。
- 重复 01:30 标注 `ambiguous`，须附 `dst_fold=0/1` 和完整时间事实，否则拒绝。
- 规则 `expired` / `not_yet_effective` 时须有相应边界时间；AI 不重新计算有效性。
- 日期 / 时区计算**仍须后端执行**；上述是合同完整性校验，不会替代 time-convert API。

## 显示建议

第一块（可操作性）：权威 `status` 与数据质量。
第二块（时间事实）：原样展示 `time_facts.local_datetime`、`timezone`、`utc_offset` 等，
标注“由后端 time-convert 提供”。
第三块（判断依据）：`reason_texts` / `reason_codes` / `evidence`。
第四块（AI 润色）：`ai_narrative`，可为空；模型失败用 `summary` / `recommendation`。
第五块（知乎可选）：独立展示作者和出处，不能混入规则依据。

**禁止行为：** 从 AI 文本中正则提取时间后覆盖输入控件、据 AI 文字变更提醒发送时间、
覆盖客户偏好，或自动发送沟通消息。
