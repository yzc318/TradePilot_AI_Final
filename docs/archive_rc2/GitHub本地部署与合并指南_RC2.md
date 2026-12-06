# GitHub 下载、部署和合并（rc.2 正式后端基线）

**注意：本次采用 backend (1).zip 的 0004 迁移链。此前 rc.1 和前端包中的后端副本是另一条迁移链。不得使用其 0005 数据库直接启动本版；有业务数据时先备份并联系后端负责人制定迁移方案。**

## A. 使用本次一体化包：推荐

1. GitHub Desktop 或 Git 命令行均可。先解压本 ZIP；根目录应有 `README.md`、`backend/`、`src/`、`dist/`、`package.json`。
2. 若团队尚未有一体化仓库，在 GitHub 新建空私有仓库，然后在本地这个根目录初始化（不要将真实 `.env`、数据库或客户资料上传）。将示例 URL 替换成 GitHub Code 按钮复制的实际 HTTPS URL。

```bash
# 已在本次解压后的项目根目录内
 git init
 git branch -M main
 git add .
 git status --short
 git diff --cached --stat
 git commit -m "Integrate AI Day5-9 with Day9 backend and Vue"
 git remote add origin https://github.com/YOUR_ORG/YOUR_REPO.git
 git push -u origin main
```
如果是已有团队仓库，先走下面 C，不要在已有仓库重新 `git init`，不要强制 push 主分支。

3. 在另一台电脑本地部署：安装 Git、Python 3.11+（建议 3.13）；从仓库页面点 Code → HTTPS，复制链接。
```bash
 git clone https://github.com/YOUR_ORG/YOUR_REPO.git TradePilot_AI
 cd TradePilot_AI
```
私有仓库按 GitHub Desktop 或 Git Credential Manager 登录自己的账号即可，不要把密码或 token 粘进命令、文件或截图。没有权限时请仓库负责人邀请协作者。
4. Windows 双击 `start-local.cmd`；macOS 执行 `bash start-local.sh`。访问 `http://127.0.0.1:8000/`。在 `backend/.env` 自行填写密钥、重启。前后端都在同一个服务地址，数据库首次自动创建。

## B. 团队分开维护前后端两个仓库：两个终端

在工作目录执行：
```bash
 git clone https://github.com/YOUR_ORG/FRONTEND_REPO.git frontend
 git clone https://github.com/YOUR_ORG/BACKEND_REPO.git backend-repo
```
先确定后端仓库到底是 `backend-repo/backend/app/` 还是 `backend-repo/app/`，进入**包含 `app/`、`run.py`、`requirements.txt` 的目录**。不要把整个 AI 历史项目覆盖到后端。

### 终端 1：后端
确认后端含本次 `app/advice/provider.py`、`prompt.py`、`service.py`、`schemas.py`、`router.py` 和更新的 config/experience，按 C 合并。Windows：
```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-tested.txt
# 仅首次、确认 .env 不存在时复制
Copy-Item .env.example .env
.\.venv\Scripts\python.exe run.py
```
macOS：
```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-tested.txt
[ -f .env ] || cp .env.example .env
.venv/bin/python run.py
```
保留窗口。浏览器先访问 `http://127.0.0.1:8000/health`、`/ready`、`/docs`。此时应有 success=true；如果后端仓库没有 dist，则访问 `/` 404 是正常的，使用终端 2 的前端地址即可。

### 终端 2：前端
安装 Node.js 22 LTS 或符合团队锁文件版本，进入含 package.json、src、vite.config.ts 的前端根目录。前端本地 `.env` 内容：
```dotenv
VITE_USE_MOCK_API=false
VITE_API_BASE_URL=/api
```
如果前端不含 Vite 代理，合并本包 `vite.config.ts` 中的 `server.proxy` 片段（不是复制所有前端文件覆盖组员改动）：
```ts
server: {
  host: '127.0.0.1',
  port: 5173,
  proxy: { '/api': { target: process.env.BACKEND_URL || 'http://127.0.0.1:8000', changeOrigin: true } },
},
```
Windows PowerShell：
```powershell
npm ci
$env:BACKEND_URL="http://127.0.0.1:8000"
npm run dev
```
macOS / Linux：
```bash
npm ci
BACKEND_URL=http://127.0.0.1:8000 npm run dev
```
打开前端终端实际显示的地址，通常 `http://127.0.0.1:5173/`。若 5173 被占用，Vite 可能提示另一个端口。代理 `/api` 仍由后端提供；`BACKEND_URL` 是启动 Vite 时的环境变量，不是 `VITE_` 密钥配置。改配置要重启服务。DevTools → Network 检查 time-check / advice/generate：响应应为 200 + success=true。若不用代理而用绝对 URL，需要把前端实际 origin 加入后端 `.env` 的 CORS_ORIGINS JSON 数组。

### DTO 联调
在 `src/api/day5.ts` 确保 `generateAdvice()` 发送 `{customer_id, check_id, language:'zh-CN'}` 到 `/advice/generate`；axios baseURL `/api` 自动拼接。后端依 `check_id` 读取历史，拒绝前端指定 status、reason_codes、时间或规则事实。读取 `response.data.data`，校验 check_id/status 同当前规则结果；前端保留原 `explanation`、`opening_message`、`generation_source`，新增字段可选读。`generation_source` 为 AI/TEMPLATE/NONE，不是旧独立 AI 包中的 MODEL。`citation_ids` 仅对应规则证据，不是知乎卡片 ID；知乎展示用 `/api/experience/search` 的 items。记忆写入现有正式后端接口 `POST /api/customer/memory?customer_id=...`；也兼容 `POST /api/customer/{customer_id}/memory`。读取已生成解释用 GET /api/customer/explanations，修改偏好用 PUT /api/customer/memory/{note_id}（query customer_id）。完整路径以运行时 Swagger 为准，不给 `/api` 额外添加 `/v1`。

## C. 合并到已有 GitHub 仓库（安全，不覆盖组员成果）

1. 备份现有数据库（停止服务器后复制 `backend/data/` 目录）以及本地 `.env`，不要把它们放入 Git 仓库。若未提交的文件很多，先和队友确认自己的分支状态。
2. 新 clone 当前团队仓库，创建集成分支：
```bash
 git clone https://github.com/YOUR_ORG/YOUR_REPO.git team-project
 cd team-project
 git switch -c integration/ai-day9
 git status
```
3. 若仓库内容就是此次 Day9 输入版本，可按照 `docs/合并文件清单.md` 将对应文件复制到相同相对路径（已有文件先 diff 比对，不复制缓存、数据库、.env）。如果后端单独仓库，清单中的 `backend/` 前缀可去掉。若团队更新过 Day9，手工合并差异，不能把我这里旧副本整包覆盖新提交。前端原源码没有改动，本包 dist 为用户原始已构建前端；单仓库可同时保留它以支持同端口演示。
4. 新建本地 venv，安装依赖，运行 `python -m pytest -q`（后端目录）。前端执行 `npm ci`、`npm run build`；完成一轮浏览器演示、真实接口授权测试。`git status`、`git diff --stat` 查看实际变更，确保 `.env`、密钥、数据库、node_modules 不在 staged 列表。
```bash
 git add .
 git diff --cached --stat
 git status --short
 git commit -m "feat: integrate constrained AI explanations and fallbacks"
 git push -u origin integration/ai-day9
```
5. 在 GitHub 仓库页面 Compare & pull request，提交 PR 到团队约定的目标分支，让后端/前端负责人 review 并检查 Actions。不要直接 force push main，不要同时运行旧独立 AI 服务抢占端口。

## D. 常见问题

| 现象 | 检查/解决 |
|---|---|
| Python 或 npm 不是命令 | 先安装相应运行环境并重开终端；只演示 dist 可不装 Node。 |
| 8000 打不开 | 查看后端终端报错，确认依赖、端口、数据库权限。先检查 /health。 |
| API 404 | 确认 /api/customer/time-check（含斜线和短横线）及 /api/advice/generate，避免 `/api/api`；核对 Swagger。 |
| 422 | 根据 error.details.field 纠正客户/时区/日期；DST 歧义或不存在不等于 UNKNOWN。 |
| 401 | 后端设置了应用 API_KEY，默认单用户 Vue 没有鉴权配置；用本地专用演示环境或由开发者接安全认证，不在前端暴露密钥。 |
| AI 一直 TEMPLATE | 后端检查 fallback_code、AI_ENABLED、密钥、模型名称、余额/网络/限流；重启并创建新 check_id（历史解释固定不重写）；用 verify_external.py 明确执行 live 检查。 |
| 知乎暂无参考 | 无授权/网络/限流/没有结果；配置自己的 Access Secret、查额度，不要伪造来源。 |
| 数据结果一直 UNKNOWN | 真实客户缺少已核验工作时段/假日覆盖时是正确边界；不强制改 BLUE；演示用内置虚构客户及固定日期。 |
| 5173 跨域 | 优先用 Vite 代理 `/api`。若绝对地址才需 CORS，重启 Vite 和后端。 |
| 依赖装不上 | 检查网络/代理/公司镜像、Python/Node 版本；可先启动包含 dist 的一体化版本。 |
