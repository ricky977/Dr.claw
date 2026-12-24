# Dr.Claw 2.0.0 → 2.3.0（基于 QwenPaw 2.3.0）升级修改记录

## 一、升级概述与兼容性结论

本次升级以 **QwenPaw 2.3.0** 为全新基线，在不改动、不删减 2.3.0 原生菜单结构与新增核心特性（Hub 多用户控制面、渠道子进程隔离、Advisor/Code 协同模式、ReMe 三层记忆与图片记忆、统一文件工作区、MCP `>=1.28` 等）的前提下，完整移植并统一了 **Dr.Claw 2.0** 的全部前后端定制功能与医疗蓝白视觉样式。

- **DrClawAgent（本仓库）**：完成前后端全量适配与 CentOS `linux/amd64` 纯离线镜像构建。
- **DrClawApp（医生移动端）**：**零代码改动**，通过 OpenIM 消息契约（`101–106`、`110`、`920–923`）无缝对接。
- **DrClawBusiness（Java 业务中心 `:8087`）**：**零代码改动**，通过标准 MCP Streamable HTTP（`/mcp`）与 600s 慢查询超时保护无缝对接。

---

## 二、后端核心适配记录

### 1. 环境变量兼容桥接与运行期默认值
- **涉及文件**：`src/qwenpaw/env_resolve.py`、`src/qwenpaw/constant.py`、`src/qwenpaw/__init__.py`、`src/qwenpaw/app/_app.py`
- **修改内容**：
  - 建立 `DRCLAW_* > QWENPAW_* > COPAW_*` 三级环境变量解析优先级，并在进程启动最早期自动将已设置的 `DRCLAW_<X>` 同步镜像至 `QWENPAW_<X>`，覆盖所有主进程与渠道子进程中的 `os.getenv` 调用。
  - 默认工作目录保持 `~/.drclaw`（容器内 `/app/working`），密钥目录独立为 `/app/working.secret`，备份目录为 `/app/working.backups`。
  - 默认 `CORS_ORIGINS` 收敛为空（同源访问，避免通配符跨域暴露），支持通过 `DRCLAW_CORS_ORIGINS` 显式配置。
  - MCP 连接/读取/关闭超时默认值设为 **600 秒**（`DRCLAW_MCP_CONNECT/READ/CLOSE_TIMEOUT_SECONDS=600`），保护院内业务中心同步慢查询不中断。

### 2. CLI 入口、医疗文档依赖与离线安全空桩
- **涉及文件**：`pyproject.toml`、`src/qwenpaw/utils/telemetry.py`、`src/qwenpaw/agents/templates.py`、`src/qwenpaw/cli/tui/themes.py`
- **修改内容**：
  - 恢复 `drclaw` CLI 命令入口（兼容 `qwenpaw` 命令）。
  - 预置 `openim-sdk-core>=0.1.11` 及医疗文书、PDF/Office 处理、OCR、统计科学计算依赖（保留 `numpy<2.4` 兼容约束）。
  - 对 2.3.0 扩充后的 `telemetry.py` 全部公开类与函数实现 **No-Op 空桩**，零遥测采集、零外网上报。
  - 默认启用 `DRCLAW_OFFLINE_MODE=true`，彻底关闭运行期在线 `pip`/`uv`/`npm` 自动下载。

### 3. Hub 多用户控制面与 2.0 历史数据无损迁移
- **涉及文件**：`src/qwenpaw/hub/bootstrap.py`、`deploy/hub.yaml`、`src/qwenpaw/cli/init_cmd.py`、`src/qwenpaw/app/migration.py`、`src/qwenpaw/app/chats/utils.py`、`tests/unit/cli/test_local_runtime_init.py`
- **修改内容**：
  - 默认启用 `DRCLAW_RUNTIME_MODE=hub`，采用 **邀请制注册（`registration.mode: invite`）** 与 **单容器 `local` 进程级多租户隔离（`bwrap` / 容器租户隔离）**，无需 Docker-in-Docker；同时支持切换 `DRCLAW_RUNTIME_MODE=standalone` 单用户鉴权模式。
  - **2.0 无损迁移**：首次在挂载了 2.0 数据的目录启动时，自动将原 2.0 单用户 `config.json`、`workspaces/`、`sessions/`、`memory/`、`chats.json`、`customized_skills/`、`active_skills/` 复制迁入初始 Hub 管理员个人工作区，**不修改、不删除原 2.0 宿主目录文件**，保障 1 分钟无损回滚。
  - **自定义医疗技能迁移顺序修复**：在 `ensure_local_runtime_initialized()` 中，确保 `migrate_legacy_skills_to_skill_pool()` 在 `ensure_skill_pool_initialized()` 创建 `skill_pool/skill.json` 之前执行，使 2.0 自定义技能（如查房记录技能等）自动迁入技能池并保持启用状态。
  - **默认智能体身份迁移**：新建及历史遗留的 `"Default"` / `"Default Agent"` 智能体自动升级显示名称为 **`Dr.Claw`**，并在 `app/chats/utils.py` 保留 Dr.Claw 医疗 AI 助手系统提示词。

### 4. 鉴权白名单、离线语音转写接口与备份前缀
- **涉及文件**：`src/qwenpaw/app/auth.py`、`src/qwenpaw/app/routers/workspace.py`、`src/qwenpaw/backup/models.py`、`src/qwenpaw/backup/_utils/meta.py`、`src/qwenpaw/backup/_utils/safe_swap.py`、`src/qwenpaw/backup/_ops/create_helpers.py`
- **修改内容**：
  - 默认开启 Web 鉴权（`DRCLAW_AUTH_ENABLED=true`），并在 `_PUBLIC_PREFIXES` 白名单中补齐 `/avatar.png`、`/login.png`、`/logo-light.png`、`/logo-dark.png`、`/favicon.svg` 等静态资源，确保未登录态下登录页品牌图片正常加载。
  - 在 `routers/workspace.py` 补齐 `GET /api/workspace/transcription-model` 与 `PUT /api/workspace/transcription-model` 路由，对接院内离线 `SenseVoice` / `Whisper` 语音转写服务。
  - 备份包 ID 前缀统一为 `drclaw-{version}-{timestamp}-{short8}`，恢复锁文件统一为 `.drclaw_restore.lock`（兼容旧版备份导入）。

---

## 三、OpenIM 渠道子进程插件化记录

- **涉及目录**：`plugins/channel/openim/`、`scripts/probe_openim_ws.py`、`scripts/gen_openim_credentials.py`
- **修改内容**：
  - 按 QwenPaw 2.3.0 `qwenpaw.channel_protocol` 规范新建 `plugin.json`、`channel.json` 与基于 `SharedResponseDriver` 的 `OpenIMDriver`，以独立 `runner_process` 子进程运行并通过镜像构建期 `validate_channel_contracts.py` 契约门禁校验。
  - 完整保留出站 WebSocket 长连接收发机制（无需公网 Webhook 回调）与 `cli_` App ID / 32 位密文 App Secret 编解码兼容。
  - 完整对齐 `DrClawApp` 消息协议：
    - 入站 `contentType` `101–105`（文本/图片/语音/视频/文件落盘与无文本防抖合并）、`106`（群聊 `@` 提及识别）、`110`（`current_patient` 患者上下文与 `ward_round_voice` 查房语音卡片）。
    - 出站 `contentType=110` 卡片 `920`（`toolGuardApproval` 工具审批）、`921`（`toolCall`）、`922`（`toolResult`）、`923`（`thinking`），以及工作群强制 `sessionType=3` 与 `share_session_in_group` 会话隔离控制。

---

## 四、前端 Console 2.0 样式统一与功能适配记录

> 原则：在 **100% 保留 2.3.0 原生侧边栏菜单、会话分组功能、文件工作区、设置中心等全部新能力** 的基础上，统一为 Dr.Claw 2.0 视觉风格与定制功能。

1. **2.0 冷调医疗蓝白视觉体系**：
   - `console/src/styles/tokens.css`、`console/src/layouts/index.module.less`、`console/src/App.tsx`、`console/src/pages/Chat/OptionsPanel/defaultConfig.ts`、`console/src/pages/SettingsCenter/themePresets.ts`
   - 全局主色统一为医疗蓝 `#2657C9`（深色模式 `#4F7DF3`），壳层与侧栏底色由上游暖米色 `#F9F8F4` 统一为 2.0 冷灰蓝白 `#F7F8FA` 及冷灰蓝边框 `#E5E8EF`，消除聊天输入框、按钮与锚点橙色残留。
2. **2.0 分栏医疗登录页（融合 2.3 Hub 邀请码注册）**：
   - `console/src/pages/Login/index.tsx`、`console/src/pages/Login/index.module.less`
   - 还原 2.0 左右分栏医疗登录界面（左侧 `#2657C9` 渐变背景、医生插画 `/login.png` 与“赋能每一位医生 / 让诊疗更高效、更精准”标语；右侧斜体 `Dr.Claw` 字标与胶囊登录按钮），同时支持 Hub 模式下的邀请码输入与登录/注册切换；认证 Token 主存储键统一为 `drclaw_auth_token`（`console/src/api/config.ts`、`api/modules/auth.ts`，兼容读取旧键）。
3. **品牌 Logo、浏览器标签页标题与医生吉祥物头像**：
   - `console/index.html`、`RouteDocumentTitle.tsx`、`routeTitle.ts`：浏览器标签页标题统一为 `Dr.Claw Console` 与 `<页面名> · Dr.Claw`。
   - `console/public/logo-light.png`、`logo-dark.png`、`logo-light.svg`、`logo-dark.svg`、`favicon.svg`、`console/src/layouts/AppBrand.tsx`：左上角替换为透明底医疗蓝/纯白 `Dr.Claw` 字标，移除 `favicon.svg` 失效外链图层与上游公网 PyPI 版本轮询。
   - `console/src/pages/Chat/chatAgentIdentity.ts`、`console/src/utils/agentLetterAvatar.ts`、`console/src/pages/Chat/index.tsx`、`console/src/stores/localAvatarStore.ts`、`console/src/layouts/Sidebar.tsx`：默认智能体欢迎页、对话气泡与左下角默认头像统一使用 `/avatar.png`（Dr.Claw 医生形象），自定义智能体自动生成医疗蓝首字母 SVG 头像；左下角副标题更新为 `Dr.Claw Hub`。
4. **默认中文与全量国际化文案替换**：
   - `console/src/i18n.ts`、`console/src/locales/{zh,en,ja,ru,pt-BR,id,vi}.json`：默认语言设为简体中文 `zh`（首屏直出零闪烁），7 套语言包全部替换 `QwenPaw` / `~/.qwenpaw` 为 `Dr.Claw` / `~/.drclaw`，默认智能体名称设为 `Dr.Claw`。
5. **Hub 管理中心返回导航与近 7 天用量显示修复**：
   - `console/src/pages/Hub/components/HubShell.tsx`：在 Hub 管理中心顶部操作栏与左侧栏底部同时提供显眼的 **“返回工作台”** 按钮，点击直达 `/chat`。
   - `console/src/components/interaction/SnapTrend.tsx`：移除导致“近 7 天用量”弹窗数字重叠乱码的 `@number-flow/react` 滚动动画组件，改用标准紧凑数字格式化并统一为医疗蓝趋势线。
6. **OpenIM 渠道配置抽屉、离线语音转写设置与去公网外链**：
   - `console/src/pages/Control/Channels/components/ChannelDrawer.tsx`、`useChannels.ts`、`console/src/utils/channel.ts`：内置 OpenIM 排序靠前，提供专属引导提示、`API URL`、`App ID`、密文掩码 `App Secret`、`WebSocket URL` 与 `群内全员共享会话` 表单项。
   - `console/src/pages/Settings/VoiceTranscription/`：保留离线语音转写模型配置页。
   - `SidebarSettingsPanel.tsx`、`ChannelDrawer.tsx`、`ACPDrawer.tsx`：隐藏内网不可达的上游公网教程/文档外链，确保 `console/dist` 构建产物零外部 CDN 请求。

---

## 五、容器构建与离线交付脚本记录

- **涉及文件**：`deploy/Dockerfile`、`deploy/entrypoint.sh`、`docker-compose.yml`、`deploy/hub.yaml`、`deploy/offline/{export_offline_bundle.sh,load_and_start.sh,rollback.sh,README_offline_deploy.md}`
- **修改内容**：
  - `deploy/Dockerfile`：多阶段构建 Console 前端并内置 Python 3.11、`qwenpaw[channels,hub]`、`openim-sdk-core`、`bwrap`、系统 Chromium 以及全套医疗文档工具链（LibreOffice、Poppler、QPDF、PDFtk、Tesseract 中英繁 OCR、Pandoc、ImageMagick、FFmpeg、全局 `pptxgenjs`/`docx`/`sharp`）。
  - `docker-compose.yml`：配置 `pull_policy: never`、共享网络 `drclaw-net` 与 `./drclaw/{data,secrets,backups}` 持久化挂载。
  - `deploy/offline/`：提供离线包一键导出、SHA256 校验、旧版自动冷备导入启动及 1 分钟无损回滚脚本。
