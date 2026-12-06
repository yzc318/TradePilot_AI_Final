# 正式后端 rc.2 实际回归记录

| 项目 | 实际结果 |
|---|---|
| 原正式后端 | 299 收集；原运行 297 通过、2 日志捕获失败 |
| 修订后 pytest | 343 passed in 39.99s，退出 0（含 44 新增测试） |
| 历史 AI Day1–4 | Ran 72 tests，OK |
| 临时库真实 HTTP | 5/5；四态、经验降级、反馈、历史快照和保存解释读取 |
| 演示样例 | 8/8，临时数据库运行生成 |
| 数据库迁移 | ready.success=true, migration=0004 |
| 前端源及 dist | 与此前上传前端包逐文件一致；静态首页、路由、资源及 API 通过测试 |
| npm 构建 | npm ci --offline 未完成：vue-tsc 缓存缺失 ENOTCACHED；未声称源码重新构建成功 |
| 真实外部 API | 未执行付费/授权请求；verify_external.py 仅配置自查，两项 key 均未提供 |

初始两个失败是原日志 logger 不向标准日志消费者传播，修复后原日志测试通过。另两条原经验测试有意改为断言 DEMO_REFERENCE、is_demo=true、无来源 URL（新字段形状同步调整）；这不是放宽测试，而是校验修复后的真实来源边界。真实知乎上游使用 ZHIHU_REFERENCE、未核实经验，保留原接口。

测试环境 Python 3.13（直接依赖精确版本见 backend/requirements-tested.txt），隔离临时 SQLite、无真实密钥。报告未声称浏览器端到端、真实第三方授权或生产数据已验收。
