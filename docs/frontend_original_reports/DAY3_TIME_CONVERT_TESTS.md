# TradePilot AI Day 3 — Time Convert 联调测试

本清单覆盖前端展示、后端 `/api/time/convert`、DST 边界与 AI 时间事实约束。后端自动化测试位于 `backend/tests/test_time_convert.py`。

| 编号 | 场景 | 输入重点 | 预期结果 |
|---|---|---|---|
| TC01 | 美国纽约冬令时 | `2026-11-22T14:30:00` / Asia/Shanghai → America/New_York | 纽约 `01:30 -05:00`；scheduled_at 保留 `+08:00` |
| TC02 | 德国夏令时 | `2026-07-01T12:00:00` / Asia/Shanghai → Europe/Berlin | 柏林 `06:00 +02:00` |
| TC03 | 日本无 DST | Asia/Shanghai → Asia/Tokyo | 东京时间 `+09:00`，不错误套用 DST |
| TC04 | 跨日 | 洛杉矶 `2026-11-22T23:30:00` → Asia/Shanghai | 中国时间为 11 月 23 日，`day_offset=1` |
| TC05 | DST 跳时不存在时间 | New York `2026-03-08T02:30:00` | HTTP 422 / DST_NONEXISTENT_TIME；不自动修正 |
| TC06 | DST 回拨重复时间 | New York `2026-11-01T01:30:00`，不传 offset | HTTP 422 / DST_AMBIGUOUS_TIME；返回 `-04:00` 和 `-05:00` 两个选项 |
| TC07 | DST 重复时间已选择 | 同 TC06，selected_utc_offset=`-05:00` | 成功返回 `2026-11-01T01:30:00-05:00` |
| TC08 | 非法 IANA 时区 | `US/Eastern-NotAZone` | HTTP 422 / INVALID_TIMEZONE；不是 UNKNOWN |
| TC09 | 闰日 | `2028-02-29T10:15:00` | 成功转换并保留 2 月 29 日 |
| TC10 | 非法日期格式 | `2026-02-30T10:15:00` 或缺少秒 | HTTP 422 / INVALID_DATETIME 或 VALIDATION_ERROR |
| TC11 | AI 不可改时间 | 用户要求 AI 改写已有 `scheduled_at` | AI 拒绝改写，要求重新调用 time-convert |
| TC12 | AI 不得猜 DST | DST 错误响应 | AI 只解释错误与列出的选项，不自行选择/顺延 |

## 执行后记录

- 后端自动化：`cd backend && pytest -q`
- 后端健康检查：`GET http://localhost:8000/api/health`
- API 文档：`http://localhost:8000/docs`
- 前端类型检查：`npm run type-check`
- 前端生产构建：`npm run build`

手工验收时，至少覆盖美国、德国、日本三个地区；并检查浏览器网络面板中前端确实请求 `/api/time/convert`，而非仅由本地浏览器计算。

本轮自动化后端测试同时覆盖无效日历日期及错误 offset；自动化测试总数以 `pytest` 输出为准。
