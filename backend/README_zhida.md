# RC7.6 当前使用说明（参赛权益适配）

- 在桌面启动器「配置 AI」点击「参赛额度 100」，保存后重启。可设 0–100 次/滚动24小时；已有 .env 的明确上限不会自动改写。
- 新建配置的上限默认 100，但 AI 仍默认关闭；必须填写授权密钥并启用 AI。
- 每次直答仍核验官方免费剩余额度，不自动付费、不自动重试；保留原 SQLite 尝试账本。官方自然日额度和本地滚动24小时计数不同。
- RC7.6 对知乎的候选编号返回增加兼容解析，只恢复服务端批准的方案；模型额外解释不用于业务结果。无法明确识别、包含禁止字段或冲突编号时仍降级。
- 旧报价及判断解释记录不会被覆盖。验收请新建询盘或报价，而不是打开已有历史。

下方为早期 RC3 接入的历史记录，旧补丁安装与旧限额配置不再适用于 RC7.6。

# TradePilot AI RC2 → 知乎直答接入补丁（RC3 AI adapter）

适用：之前的 `TradePilot_AI_Day1-9_rc2_正式后端最终整合包.zip`，或其中相同的正式后端。

## 1. 安装（Windows，原地升级）

1. 在旧后端运行窗口按 Ctrl+C 停止后端。
2. 把 `apply_zhida_patch.py` 下载或解压到你正在使用的 `TradePilot_AI_Final/backend/`（与 `run.py` 同级）。
3. 在此文件夹地址栏输入 `cmd` 打开命令提示符。
4. 执行：

```cmd
set ZHIHU_ACCESS_SECRET=
set AI_PROVIDER=
set AI_MODEL=
set AI_ENABLED=
set AI_TIMEOUT_SECONDS=
set ZHIDA_LOCAL_24H_LIMIT=
set ZHIHU_DEMO_FALLBACK=
.venv\Scripts\python.exe apply_zhida_patch.py --enable
```

脚本检查 RC2 原文件指纹（允许 CRLF/LF 差异），如有其他修改则拒绝覆盖，提示需手工合并。备份被修改的原始源码到 `backend/data/zhida_rc2_patch_backup/`。不会删除数据库或重建虚拟环境，不替换前端，不修改 0001–0004 业务迁移。仅显式 `--enable` 才更新 `.env` 中非密钥的 AI 配置，保留现有知乎密钥、数据库地址和其他设置；只运行无参数则只安装源码。脚本不联网，也不会自动发起直答或搜索调用。

如之前在聊天里明文发过密钥，先在开放平台轮换密钥并在原 `.env` 填入新值。不要上传 `.env`、本地数据库、备份或 API Key。

## 2. 无消耗核验

```cmd
.venv\Scripts\python.exe scripts\verify_external.py --zhihu-quota
```

预期 `ai_enabled: true`、`ai_provider: zhida`、`ai_model: zhida-fast-1p5`、`ai_key_configured: true`，额度列表包含 `zhida_openai`。该 GET 仅查询官方日免费额度，不消耗业务额度。不要重复执行 `--live-ai` 或 `--live-zhihu` 来验收；它们会消耗额度，前者也使用本地调用限额。

## 3. 首次真实联调

```cmd
.venv\Scripts\python.exe run.py
```

打开 http://127.0.0.1:8000/，建议选择未修改过的演示客户 Michael Brown，输入北京时间 2026-11-25 23:00，点击“执行后端规则判断”一次（原演示库预计 BLUE；实际以规则输出为准）。页面会并行调用解释和经验接口。切勿使用真实客户信息做演示。查看 AI 解释卡片、浏览器 F12 → Network → advice/generate → Response → data.generation_source。

- `AI`：模型响应通过原有严格白名单校验并已保存。可截图验收，不含密钥。
- `TEMPLATE`：已安全降级。查看 `data.fallback_code`（旧 UI 可能只展示泛化的降级原因）。
- 同一 `check_id` 首次解释固定，不因重启、配置变化或“重新生成”覆盖。之前模板记录不会升级成 AI；首次试验必须产生新判断。
- `AI_ZHIDA_LOCAL_LIMIT`：本地滚动 24 小时调用尝试数到达上限；`AI_ZHIDA_QUOTA_EXHAUSTED`：官方日免费额度为零；`AI_ZHIDA_QUOTA_UNAVAILABLE`：无法确认免费额度；`AI_ZHIDA_BUSY`：本地有正在进行的直答请求；`AI_ZHIDA_LEDGER_UNAVAILABLE`：本地计数文件不可用；`AI_MODEL_NOT_FOUND`/`AI_MODEL_MISMATCH`：模型授权或配置不匹配；`AI_TIMEOUT`：调用超时；`AI_BAD_OUTPUT`：输出不符合安全约束。均保留规则状态并使用模板，不自动重试或切换到 DeepSeek。

## 4. 配置与额度策略

`--enable` 写入以下非密钥配置（密钥使用已验证的 `ZHIHU_ACCESS_SECRET`）：

```dotenv
AI_ENABLED=true
AI_PROVIDER=zhida
AI_MODEL=zhida-fast-1p5
AI_TIMEOUT_SECONDS=8
ZHIDA_LOCAL_24H_LIMIT=1
ZHIHU_DEMO_FALLBACK=false
```

默认保留一次机会用于正式演示。若你明确决定继续调用，可检查官方剩余，再将本地上限改成 2 并重启。设为 0 或 `AI_ENABLED=false` 则停止直答生成。切回 DeepSeek 需明确设置 `AI_PROVIDER=deepseek`、`AI_MODEL=deepseek-flash` 及独立密钥。

本地限额为滚动 24 小时，不是知乎账号的自然日重置。计数存业务 SQLite 同级 `zhida_usage.sqlite3`，不包含密钥、输入、客户信息或响应。同一数据目录的应用进程共享预算；不同电脑、数据目录、CLI 或其他应用不共享本地预算，官方剩余额度为准，其他应用同时使用可能存在竞态。官方额度查询不成功就不发送生成请求；已发起或预留的失败请求也计入本地预算。禁止通过删除账本规避额度。不保证跨应用绝对不会产生计费。

## 5. 变更清单与测试

- `app/core/config.py`：新增提供商选择和滚动限额配置，保留原默认 DeepSeek。
- `app/advice/provider.py`：分派到知乎直答适配器。
- `app/advice/zhida_provider.py`：官方固定 HTTPS 地址、Bearer 和秒级时间戳、非流式三字段请求、限额查询、本地计数、不自动重试、错误映射。
- `scripts/verify_external.py`：无消耗查询搜索和直答两类额度；按当前提供商检查密钥。
- `.env.example`：说明新增配置。
- `tests/test_zhida_rc3.py`：25 项离线测试；原 RC2 的 44 项 AI 回归测试也已单独通过。完整后端测试此次尝试超时，未宣称全量回归通过。未消耗真实直答额度，真实授权、延迟和输出合规仍待本机首次调用确认。

在 `backend` 执行：

```cmd
.venv\Scripts\python.exe -m pytest tests/test_zhida_rc3.py tests/test_ai_day5_9_corrected.py -q
```

当前补丁不改前端 DTO、Prompt V4、业务规则、SQLite 业务迁移、历史不改写逻辑。发送给直答的只有原 RC2 去标识化的规则分类及允许表达选项；客户名、原始备注、日期、时区、证据原文与 ID 不发送。模型不能重新判定规则，不能生成任意事实，RED/UNKNOWN 无开场白，成功生成仍须通过原严格校验。看山工作台积分与开放平台直答额度不是同一种资源，本补丁仅接入已经明确公开的开放平台服务。

官方文档：https://developer.zhihu.com/docs?key=zhida ；https://developer.zhihu.com/docs?key=quota
