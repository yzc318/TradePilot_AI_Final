# RC5 合并与验收记录

## 基线
- 当前上传前端 `TradePilot_AI_RC2_蓝白展示版.zip`：蓝白 Vue UI、成交经验 API/模型和独立迁移。
- 当前上传后端 `backend.zip`：最新规则修改、知识库 CRUD/检索和 0005 迁移。
- 历史 RC3、RC4：知乎直答适配、官方额度预检、SQLite 尝试账本、受约束表达选择和安全降级。

## 合并重点
- 保留最新正式后端规则行为（周末缺备注 UNKNOWN、明确非工作时间 YELLOW、UNKNOWN 也可尝试可靠候选）；不回退成旧前端包中的规则。
- 合并两个迁移分支至 0006；保留原 0005 和 0005_deal_reviews 原 ID。
- 添加成交经验模型、路由与 seed；修复知识库 `list` 方法名导致类内注解错误（延迟解析注解）；校验 PATCH 非空字段。
- 新增 `/api/knowledge/ask`，文档引用与摘录式答复、无命中、可选演示片段 AI 选择/降级。新页面链接 `/knowledge/`，不更改原有业务裁决。
- 同端口 5 个网页入口；保留生产 API-key 鉴权，另增 cloud_demo 基于共享高强度密码的浏览器 Basic Auth 和跨站写请求拒绝。
- 不包含上传后端的 `.env`、Windows `.venv`、数据库文件、缓存。源码与 dist 同步新增导航，前端原有依赖构建不变。新 Dockerfile 用项目根目录，避免原 backend/Dockerfile 没有 dist 的问题。

## 已执行
- 后端 pytest：409 项全通过（已有测试与 RC3/RC4；迁移 head 断言更新为0006）。
- 新增 `test_rc5_integration.py`：13 项全部通过。覆盖 3 个已知起始迁移、5 个浏览器路由、知识库引用/非空校验、模型片段选择、错误输出降级、云端鉴权和跨站写拒绝。
- 历史独立 AI：72 项通过（可能与现有覆盖重叠）。
- 真正本机 Uvicorn HTTP：/ready=0006，五个网页返回 HTML，联系判断 BLUE、解释 TEMPLATE、成交经验 4 条、知识库保存/带引用答复/删除；通过。
- Node --check 原构建导航 JS 与知识库 JS：通过；Python GUI 启动脚本 py_compile：通过。

## 未完成真实验证
- npm ci 在环境报 Exit handler never called，Vue 未全量重新 build。Chromium 导航本机 URL 返回 ERR_BLOCKED_BY_ADMINISTRATOR；无法声称浏览器交互测试通过。
- 本环境没有实际 Windows 桌面，VBS/Tk 启动未实机运行；Docker/Render 未真实构建发布；没有真实公网域名。
- 未读/使用上传的 `.env`，未发真实外部 API 请求。用户此前搜索已成功、直答合规输出仍待验证。云端真实数据和长期持久化需要另行确认。
