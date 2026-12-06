# 那一头 / TradePilot AI — Day1–9 整合交付候选版

**整合交付版本 1.1.0-rc.2；API 契约 1.0.0；后端规则版本 ruleset-2026.11-v2；AI Prompt V4。**

正式后端以本次上传的 `backend (1).zip` 为基线；前端取自此前上传的 `TradePilot_AI_Day9.zip`（保留其 Vue 源码与 dist）。本包替代之前 rc.1 的整合包，接续第1–4天 AI 交付包。AI 入口已整合到现有 FastAPI，不需要另起 AI 服务。原 Vue 源码、已有 dist、SQLite 迁移、规则引擎和历史接口保留。第三方 API 默认关闭，先跑无密钥演示。保留正式后端 0001–0004 的迁移与 ORM，不引入旧前端包副本的 0005。AI 新字段存原有 snapshot JSON；同一 check_id 首次生成后重复读取，不重写历史。`legacy_ai_day1_4/` 是历史源代码、样例及测试归档，不是新的启动入口。

## 1. 最简单：只启动一个服务

需要 Python 3.11+（本地测试环境为 Python 3.13），首次安装依赖需联网。已包含原 Day9 的 dist，不需要 Node 才能演示。解压后进入含 `backend/`、`src/`、`dist/` 的项目根目录。

**Windows**：双击 `start-local.cmd`，保持命令窗口打开；出现 `Uvicorn running on http://127.0.0.1:8000` 后，在浏览器打开 `http://127.0.0.1:8000/`。若没有 `py` 命令，安装 Python 并勾选 Add Python to PATH，或按下方手动启动。

**macOS / Linux**：终端进入项目根目录，执行 `bash start-local.sh`，同样打开 `http://127.0.0.1:8000/`。

手动方式（Windows PowerShell）：
```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-tested.txt
Copy-Item .env.example .env  # 仅在 .env 不存在时执行，不要覆盖已有配置
.\.venv\Scripts\python.exe run.py
```
macOS / Linux：
```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-tested.txt
[ -f .env ] || cp .env.example .env
.venv/bin/python run.py
```
若某个平台无法安装固定版本，可另建虚拟环境，安装 `requirements.txt` 再执行全部测试。`requirements-tested.txt` 是本次实际测试的直接依赖版本，原 `requirements-lock.txt` 仅保留作历史参考。

- 首页 `http://127.0.0.1:8000/`；Swagger `http://127.0.0.1:8000/docs`；`/health`、`/ready` 检查服务和数据库。
- 首次自动迁移到 0005_deal_reviews，生成 `backend/data/tradepilot.db` 和虚构演示客户。不需要手工执行 SQL；正常关闭后数据库保留。
- 默认仅监听 127.0.0.1，单用户本地演示，不要直接暴露公网。默认无 `API_KEY` 才启用同端口 Vue 页面；如配置了应用鉴权需另外设计安全的前端认证。
- 停止服务：回到命令窗口按 Ctrl+C。端口被占用时先停止旧进程或改 `backend/.env` 中 `PORT`，并使用相同端口访问。

## 2. 现场演示

在顶部「成交经验」中可查看德国市场的内置演示样本。用「记录一单」保存当时的做法和成交结果，再以同品类、同市场找回复盘。右侧的样本成交价只比较同规格、同单位、同币种和同贸易条款的记录，可生成可编辑的知乎分享草稿。「我的记录」与演示样本分开查询。

成交经验版在原有 `0004` 后新增 `0005_deal_reviews`，用于保存成交复盘。原有 RC2 数据库会随启动增量升级。

在首页选择客户并输入固定的北京时间（演示日期固定，不是当前真实联系建议）。点击“执行后端规则判断”。等待解释和经验卡片。

| 客户 | 北京时间 | 预期规则状态（原始演示数据库） |
|---|---|---|
| Michael Brown | 2026-11-25 23:00 | BLUE |
| Michael Brown | 2026-11-26 23:00 | RED：演示假日 |
| Sophie Weber | 2026-12-24 17:00 | YELLOW：桥假 |
| Michael Brown | 2026-11-22 14:30 | UNKNOWN：周末/备注不足 |
| Michael Brown | 2028-11-23 23:00 | UNKNOWN：假日覆盖不足 |

点击“查看历史 / 提交反馈”，选择该次判断、提交反馈；可在偏好页保存一条明确的禁扰备注并重新判断（仅演示客户）。历史不被改写。客户数据、假日和经验演示数据均不可用于真实客户触达。若修改了演示偏好，预期状态可能变化；需要重复固定用例时用另一个 SQLite 文件而非删除已有库。

## 3. 接入真实 DeepSeek 和知乎

在 **`backend/.env`**（不是根目录 `.env`）配置，密钥由自己的合法授权账户取得。未启用时不调用 AI；无知乎授权时正常返回降级。外部 API 可能计费，确认余额、授权、内容使用及隐私许可后才启用。

```dotenv
AI_ENABLED=true
DEEPSEEK_API_KEY=在本机填写自己的真实密钥
AI_MODEL=deepseek-flash
AI_TIMEOUT_SECONDS=8
ZHIHU_ACCESS_SECRET=在本机填写自己的真实AccessSecret
ZHIHU_TIMEOUT_SECONDS=6
ZHIHU_DEMO_FALLBACK=false
```

DeepSeek 平台：https://platform.deepseek.com/ ，JSON 模式文档：https://api-docs.deepseek.com/zh-cn/guides/json_mode/ 。知乎平台：https://developer.zhihu.com/ ，搜索文档：https://developer.zhihu.com/docs?key=zhihu_search ，额度：https://developer.zhihu.com/docs?key=quota 。不得把聊天产品的登录 Token 当成 API Key。

编辑 `.env` 后重启后端，并重新发起一次规则判断生成新的 check_id；此前已存的 TEMPLATE 不会被改成 AI。配置自查（不联网）：在 `backend/` 中运行虚拟环境 Python `scripts/verify_external.py`。明确同意调用后追加 `--live-ai`（一次模型调用），`--zhihu-quota`（查额度），或 `--live-zhihu`（一次搜索）。例如 Windows：
```powershell
.\.venv\Scripts\python.exe scripts/verify_external.py
.\.venv\Scripts\python.exe scripts/verify_external.py --live-ai --zhihu-quota
.\.venv\Scripts\python.exe scripts/verify_external.py --live-zhihu
```
macOS/Linux 将 Python 路径替换为 `.venv/bin/python`。成功的真实模型请求返回 `generation_source=AI`，异常或不合规输出返回 `TEMPLATE` 和 `fallback_code`。知乎 `ZHIHU_REFERENCE` 表示由上游返回的检索结果（仍不是官方规则证据）；`DEMO_REFERENCE` 明确为本地模拟参考，is_demo=true 且无来源链接。正式后端的 TTL 缓存为进程内缓存，服务重启会失效，不声称 SQLite 持久缓存已实现。零结果、无授权和限流均允许主流程继续。不要把任何密钥、真实客户资料或数据库上传 GitHub；已泄漏密钥立即吊销。

## 4. 从 GitHub 下载、开发、合并

完整手把手命令见 `docs/GitHub本地部署与合并指南.md`。建议先用本包建立一体化仓库/分支，完整验证后再提交团队仓库。若团队仍分前后端两个仓库，后端始终 8000、前端 Vite 5173，通过 `/api` 代理；不需要把 AI 当第三个服务。生产部署和多用户鉴权不在本候选版验收范围。

## 5. 测试

本次 343 项正式后端/AI 测试通过（299 原有用例，其中 2 条模拟来源字段断言更新，新增 44 项）；历史 AI 72 项通过；实际本机 HTTP 演练 5 组成功，另有 8 组演示样例。在 `backend/` 运行虚拟环境 Python `-m pytest -q`。历史测试在 `legacy_ai_day1_4/` 使用同一 Python 运行 `-m unittest discover -s tests -v`。不要对测试配置填真实密钥。GitHub Actions 配置已提供，远程 CI 需上传后自行查看。

运行实际 HTTP 演练（独立全新演示数据库，确认会写历史和反馈，真实第三方密钥启用时可能收费）：启动服务后，另开终端 `cd backend`，执行 `.venv/bin/python scripts/rehearse.py --confirm-demo`，Windows 用 `.\.venv\Scripts\python.exe`。可用 `--url http://127.0.0.1:其他端口`。

完整交付状态见 `docs/Day5-9_AI交付与验收.md` 和 `docs/实际测试记录.md`，示例见 `fixtures/day5_9_demo_samples.json`。本次没有真实 API Key 或授权，真实模型/知乎账户测试待完成；npm 安装和浏览器环境限制使 Vue 源码重建与交互未能在本环境完整复验，已提供原有 dist 和已测试 HTTP 链路。此包是可本地启动的整合候选版，不是已完成团队最终签字的生产版本。

**重要：旧错误整合包的 SQLite 可能已迁移到 0005，与本次 0004 链不兼容。不要直接复制旧库、手工 stamp 或降级。请停止旧服务、备份原数据，使用本包全新数据库路径演示；真实数据迁移由后端负责人核对表结构后单独执行。**
