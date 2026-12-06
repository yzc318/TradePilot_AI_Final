# Day1–4 离线验收记录

命令（在代码根目录执行）：

```bash
python -m unittest discover -s tests -v
python scripts/demo_day3.py
python scripts/demo_day4.py
python scripts/demo_time_convert.py
```

测试结果截至 2026-11-23：**72/72 本地单元测试通过**，不需要任何在线账号、密钥或联网下载。Day3 的历史测试记录为 47 项；Day4 新增机器快照相关测试、时间转换参考测试，总计达到 72 项。

**实际覆盖：** 旧 Day1–3 用例回归、12 组 Day3 时间模拟、12 组 Day4 规则机器 JSON、时间转换错误 422 的逻辑、模型结构越权、模型离线回退、知乎断连、客户禁扰 RED + partial、UNKNOWN 不作安全判断。

**不属于本地验收：** 真实官方节假日、14 天搜索算法、实际客户偏好库、前后端网络联调、数据库授权隔离、真实模型和知乎收费接口、真实 Vue 浏览器页面运行、托管 GitHub CI 成功日志。GitHub CI 配置已经提供，但尚未在用户账号实际执行。
