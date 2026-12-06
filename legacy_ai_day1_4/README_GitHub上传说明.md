# GitHub 上传与本地验证（TradePilot AI，Day1–4）

## 1. 上传方法

ZIP 解压后，进入 `TradePilot_AI_AI_Day1-4_GitHub_Ready/` 文件夹，再将文件夹内 **所有文件** 上传 GitHub 新仓库根目录（包含隐藏的 `.github/`、`.gitignore` 和 `.env.example`）。

**不要把 ZIP 原封不动上传后就认为代码可执行**；GitHub 识别代码和 CI 的前提是将压缩包内容正确展开。

也可在本地终端执行：

```bash
cd TradePilot_AI_AI_Day1-4_GitHub_Ready
python -m unittest discover -s tests -v
python scripts/demo_day3.py
python scripts/demo_day4.py
python scripts/demo_time_convert.py
```

不需要模型密钥、知乎密钥或数据库即可跑离线单元测试。Python 建议使用 3.11+，需要 IANA zoneinfo 数据（Windows 环境可自行安装 tzdata）。

## 2. 生产部署须知

- 此仓库主要是**AI 解释与内部适配器**，不是完整 Vue + FastAPI 业务系统。
- 如果想启用内部 FastAPI 适配器：`pip install -r requirements-api.txt`，然后设置 `AI_INTERNAL_TOKEN` 并在本机启动 `uvicorn ai_service.api:app --host 127.0.0.1 --port 8010`。
- 服务器环境才可配置 `DEEPSEEK_API_KEY`、`ZHIHU_ACCESS_SECRET`；不要放在 GitHub 或 Vite 的 `VITE_` 环境变量里。未配置时默认走模板。
- 模拟“官方假日”只存在于测试夹具，没有任何实时官方节假日数据；不允许当作产品事实。
- `backend_reference/advice_route_example.py` 的数据库授权读取器刻意抛出 `501`，没有完成正式后端对接前不应启用或宣传已经上线。

## 3. 每天功能范围

- 11/20、11/21：原始模型/知乎方案、Prompt V1、10 组样例、降级模板和接口约定。
- 11/22（Day3）：Prompt V2、不可改写时间合同、12 个跨日/DST/生失效时间模拟案例；新增独立 `time_convert` 参考函数验证非正常本地时间必须 422。
- 11/23（Day4）：Prompt V3、机器 JSON → AI 只读映射、按 `check_id` 读后端快照、12 组节假日/工作时间/客户禁扰场景、模型/知乎降级和 Vue 只读状态展示组件。

## 4. 验收边界

看 `docs/Day4_AI任务交付.md` 和 `docs/Day4_接口联调速查.md`。真实后端 holiday/working-hours/DND 规则、数据库快照授权、14 天候选搜索、正式 Vue 端到端运行，不在当前 ZIP 已验收范围内。
