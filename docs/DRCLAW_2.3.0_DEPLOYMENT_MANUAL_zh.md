# Dr.Claw 2.3.0（Hub 多用户离线版）部署与运维使用手册

适用环境：**CentOS / Rocky / EulerOS / Ubuntu Linux（x86_64 / amd64）+ Docker & Docker Compose（医院纯内网离线环境）**

---

## 一、离线交付包清单（需要上传到服务器的文件）

离线构建导出目录 `dist-offline/` 中包含上线所需的全部文件，**只需将整个 `dist-offline/` 目录上传至目标服务器**（例如 `/opt/drclaw-bundle/`）：

| 文件名 | 作用说明 |
| --- | --- |
| `drclaw-2.3.0-amd64.tar.gz` | `drclaw:2.3.0`（`linux/amd64`）完整离线镜像包，已内置前后端、OpenIM 插件、Hub 隔离组件、Chromium、OCR 与医疗办公全部依赖 |
| `SHA256SUMS` | 离线包完整性校验清单 |
| `docker-compose.yml` | 容器编排文件（已声明 `pull_policy: never` 离线运行与 `drclaw-net` 容器网络） |
| `hub.yaml` | Hub 多用户控制面默认配置模板（邀请制注册 `invite` + 单容器 `local` 进程隔离） |
| `load_and_start.sh` | 一键校验 SHA256、导入镜像、自动冷备旧数据并启动容器脚本 |
| `rollback.sh` | 1 分钟一键回滚至旧版 2.0 镜像与升级前冷备数据脚本 |
| `README_offline_deploy.md` | 快速命令速查卡 |
| `DRCLAW_2.3.0_DEPLOYMENT_MANUAL_zh.md` | 本完整部署与运维使用手册 |
| `DRCLAW_2.3.0_CHANGELOG_zh.md` | 2.0.0 → 2.3.0 升级修改记录 |

> **说明**：如果服务器上暂不需要启动本地 `sensevoice` 容器，只启动主服务执行 `docker compose up -d drclaw`（`load_and_start.sh` 默认即只启动 `drclaw` 服务）。若需部署 `sensevoice` 容器，请确保目标机已导入 `sensevoice:cpu` 镜像。

---

## 二、环境变量读取机制与 `.env` 配置详解

### 1. `docker-compose.yml` 的环境变量从哪里读取？
Docker Compose 按以下优先级自动读取变量（优先级从高到低）：
1. **启动命令前临时传入的 Shell 变量**（如 `DRCLAW_HOST_PORT=8089 docker compose up -d drclaw`）
2. **`docker-compose.yml` 同级目录下的 `.env` 文件**（无需额外加 `--env-file` 参数，在 `docker-compose.yml` 所在目录创建 `.env` 后直接执行 `docker compose up -d drclaw` 即可自动生效）
3. **`docker-compose.yml` 中 `:-` 后面的默认值**

### 2. 不配置 `DRCLAW_PUBLIC_BASE_URL` 会自动读取本机 IP 吗？
- **不会自动探测宿主机网卡 IP**。容器内看到的是 Docker 虚拟网桥网卡（如 `172.18.0.x`），无法可靠判断院内真实访问 IP；因此如果不配置 `DRCLAW_PUBLIC_BASE_URL`，系统默认回退为 `http://127.0.0.1:8088`。
- **常规页面对话与登录**使用相对路径 `/api/...`，即使不改也能打开页面；但涉及 Hub 控制面生成外部访问链接、反向代理校验时，**强烈建议在 `.env` 中显式填写服务器真实内网地址**（例如 `http://192.168.10.50:8088`）。
- 若首次启动后修改了 `.env` 中的 `DRCLAW_PUBLIC_BASE_URL`，可在 `.env` 中临时加上 `DRCLAW_FORCE_PUBLIC_BASE_URL=1` 并重启容器，即可自动同步写入 `drclaw/data/hub/hub.yaml`。

### 3. 标准 `.env` 配置模板
在部署根目录（与 `docker-compose.yml` 同目录）新建 `.env`：

```ini
# 对外映射端口（默认 8088；测试环境双开可改为 8089）
DRCLAW_HOST_PORT=8088

# 运行模式：hub（默认，支持多医生账号隔离） | standalone（2.0 风格单管理员模式）
DRCLAW_RUNTIME_MODE=hub

# 服务器内网访问地址（请替换为服务器实际内网 IP）
DRCLAW_PUBLIC_BASE_URL=http://192.168.1.100:8088

# 首次初始化时的管理员账号与密码（密码需至少 8 位）
# 若不设置密码，首次初始化默认生成密码 DrClaw@2026!（登录后请及时修改）
DRCLAW_AUTH_USERNAME=admin
DRCLAW_AUTH_PASSWORD=ChangeMe@2026!
```

---

## 三、场景一：新服务器独立部署步骤

假设离线包上传到了 `/opt/drclaw-bundle`，计划部署到 `/opt/drclaw-prod`：

```bash
# 1. 创建部署目录并复制编排文件
mkdir -p /opt/drclaw-prod
cp /opt/drclaw-bundle/docker-compose.yml /opt/drclaw-prod/

# 2. 在 /opt/drclaw-prod 下创建 .env 文件（按需修改 IP 和管理员初始密码）
cat > /opt/drclaw-prod/.env << 'EOF'
DRCLAW_HOST_PORT=8088
DRCLAW_RUNTIME_MODE=hub
DRCLAW_PUBLIC_BASE_URL=http://192.168.1.100:8088
DRCLAW_AUTH_USERNAME=admin
DRCLAW_AUTH_PASSWORD=DrClaw@2026!
EOF

# 3. 执行一键校验、导入镜像并启动服务
bash /opt/drclaw-bundle/load_and_start.sh /opt/drclaw-prod
```

（若已手动 `docker load -i drclaw-2.3.0-amd64.tar.gz`，也可直接在 `/opt/drclaw-prod` 下运行 `docker compose up -d drclaw`。）

启动后等待约 5–10 秒，浏览器访问 `http://<服务器内网IP>:8088`，即可看到 Dr.Claw 2.0 风格医疗蓝登录页，使用 `admin` 与 `.env` 中设定的密码登录。

---

## 四、场景二：从 Dr.Claw 2.0 原地升级与 1 分钟回滚

### 1. 升级前重要注意事项（防 OpenIM 机器人互踢）
- 如果您先在**另一台测试机或同机 `8089` 端口**用 2.0 数据副本试跑：
  **切勿在测试容器中直接启用现网正在使用的同一个 OpenIM 机器人账号**，否则两个容器同时通过 WebSocket 登录同一 OpenIM `userID` 会触发 `on_kicked_offline` 互相踢下线。测试环境请先在 `config.json` 中将 `channels.openim.enabled` 设为 `false`，或更换独立的测试机器人账号。

### 2. 正式升级操作
假设原 2.0 部署目录为 `/opt/drclaw-prod`（目录下已有 `./drclaw/data`、`./drclaw/secrets`、`./drclaw/backups`）：

```bash
# 1. 更新部署目录下的 docker-compose.yml 并创建 .env
cp /opt/drclaw-bundle/docker-compose.yml /opt/drclaw-prod/docker-compose.yml
cat > /opt/drclaw-prod/.env << 'EOF'
DRCLAW_HOST_PORT=8088
DRCLAW_RUNTIME_MODE=hub
DRCLAW_PUBLIC_BASE_URL=http://192.168.1.100:8088
DRCLAW_AUTH_USERNAME=admin
DRCLAW_AUTH_PASSWORD=DrClaw@2026!
EOF

# 2. 一键执行：SHA256 校验 -> 导入新镜像 -> 停旧容器并打包冷备 -> 启动 2.3.0
bash /opt/drclaw-bundle/load_and_start.sh /opt/drclaw-prod
```

- **自动完成的工作**：
  1. 原 `./drclaw` 全目录会被完整打包备份到 `/opt/drclaw-prod/cold_backups/drclaw_2.0_cold_backup_<时间戳>.tar.gz`；
  2. 2.3.0 容器启动时会自动将原 2.0 单用户的**模型配置、MCP 配置、OpenIM 配置、历史对话、记忆文件以及 `customized_skills/` / `active_skills/` 自定义医疗技能**无损复制到初始管理员 `admin` 的个人工作区中，原宿主目录中的 2.0 文件保持不动。

### 3. 1 分钟无损回滚
若升级后需回退到原 2.0 版本，仅需执行一行命令：

```bash
bash /opt/drclaw-bundle/rollback.sh /opt/drclaw-prod
```

脚本会自动停止 2.3.0 容器、保留现场目录副本、解压恢复 `latest_cold_backup.tar.gz` 并拉起原 `drclaw:2.0.0` 镜像。

---

## 五、Hub 多用户功能使用指南

Dr.Claw 2.3.0 默认开启 **Hub 多用户模式**，允许信息科管理员为不同科室医生开通各自完全隔离的 Web 工作台（会话、记忆、文件、工作区互不可见）：

1. **进入 Hub 管理中心**：
   - 使用管理员账号（如 `admin`）登录 Web 工作台；
   - 在左侧栏点击 **Hub 管理中心**（或访问 `/hub/admin`）。
2. **返回对话工作台**：
   - 在 Hub 管理中心**右上角顶部栏**或**左下角账号上方**，点击 **「返回工作台」** 按钮即可立即回到 `/chat` 主工作界面。
3. **邀请其他医生注册账号**：
   - 默认注册策略为 `invite`（邀请制），防止院内无关人员随意注册；
   - 管理员在 **Hub 管理中心 → 邀请码管理** 中创建邀请码（可设可用次数与过期时间）；
   - 医生打开 `http://<服务器内网IP>:8088/login`，点击登录按钮下方的 **「创建新账号」**，输入用户名、密码和管理员发放的**邀请码**，即可注册并自动分配专属隔离工作区。
4. **统一模型配额与租户管理**：
   - 管理员可在 Hub 管理中心统一配置机构共享模型（下发给所有医生工作区直接使用，无需每位医生重复填 API Key）、查看各账号 Token 用量趋势以及启停单个用户运行时。
   - 如需修改注册模式（`invite` 邀请制 / `open` 开放注册 / `closed` 关闭注册），编辑 `./drclaw/data/hub/hub.yaml` 中的 `control_plane.registration.mode` 后执行 `docker restart drclaw` 即可。

---

## 六、OpenIM、语音转写与业务中心 MCP 配置手册

### 1. 配置 OpenIM 渠道（对接 `DrClawApp` 医生移动端）

Dr.Claw 2.3.0 通过出站 WebSocket 连接 OpenIM Server（默认 REST `:10002`、WS `:10001`），**无需在 OpenIM Server 配置回调地址，也无需修改 `DrClawApp` 代码**。

#### 步骤 A：准备机器人凭证（可选加密或直填明文）
- 方式 1（直接填写）：`App ID` 直接填 OpenIM 机器人 `userID`（如 `drclaw_bot`），`App Secret` 填 OpenIM `secret`。
- 方式 2（生成 `cli_` 封装凭证，与 2.0 一致）：在容器内运行凭证生成工具：
  ```bash
  docker exec -it drclaw python /app/scripts/gen_openim_credentials.py \
    --user-id "<机器人userID>" \
    --secret "<OpenIM密钥>"
  ```

#### 步骤 B：在 Web Console 开启 OpenIM
1. 登录 Dr.Claw Web 工作台，在左侧菜单打开 **「渠道 (Channels)」**；
2. 点击 **「OpenIM」** 卡片打开配置抽屉：
   - **启用**：开启开关；
   - **API URL**：填写 OpenIM API 地址，例如 `http://192.168.1.200:10002`；
   - **App ID**：填写 `cli_...` 编码 ID 或机器人 `userID`；
   - **App Secret**：填写 32 位密文或明文 OpenIM Secret；
   - **WebSocket URL**（可选）：默认根据 API URL 自动推导 `:10001`（如 `ws://192.168.1.200:10001`），如端口不同可显式填写；
   - **群内全员共享会话**：默认关闭（群内每位医生拥有独立上下文），如需科室群共享同一上下文可开启；
   - 在折叠面板中可按需配置 **工具调用/思考过程卡片展示** 及 **访问控制白名单（`allow_from`）**。
3. 抽屉自动保存并热启动 `openim` 插件子进程。

#### 步骤 C：OpenIM WebSocket 连通性自检（排障可选）
```bash
docker exec -it drclaw python /app/scripts/probe_openim_ws.py \
  --api-url http://192.168.1.200:10002 \
  --ws-url ws://192.168.1.200:10001 \
  --user-id "<机器人userID>" \
  --secret "<OpenIM密钥>"
```

---

### 2. 配置离线语音转写（对接查房录音 / `SenseVoice`）
1. 确保 `sensevoice` 服务已接入同一 `drclaw-net` 网络（或宿主机内网可达，端口 `8898`）；
2. 在 Web 工作台打开 **「模型」**，添加或确认 OpenAI 兼容语音转写提供商（Base URL 如 `http://drclaw-sensevoice:8898/v1`，模型 ID 如 `SenseVoiceSmall`）；
3. 打开 **「设置 → 语音转写」**，选择启用该本地转写模型。此后 Web 端麦克风及 `DrClawApp` 发送的语音消息、查房录音（`ward_round_voice`）均会自动离线转写。

---

### 3. 配置业务中心 MCP（对接 `DrClawBusiness :8087`）
1. 确认 `DrClawBusiness` 容器也加入了 `drclaw-net` 网络（或通过宿主机内网 IP 访问），可在容器内测试连通性：
   ```bash
   docker exec drclaw curl -i http://drclaw-business:8087/mcp
   ```
2. 在 Web 工作台左侧打开 **「MCP」**，新增或确认业务中心连接：
   - **协议类型**：`streamable_http`
   - **URL**：`http://drclaw-business:8087/mcp`
   - Agent 已内置 **600 秒**连接与读取超时保护，支持院内复杂临床视图慢查询与医疗文书回写。

---

## 七、日常运维命令与常见问题排查

```bash
# 查看容器运行状态
docker ps --filter name=drclaw

# 实时查看主服务与渠道插件日志
docker logs -f --tail 100 drclaw

# 重启服务
docker restart drclaw
```

| 常见现象 | 原因与解决方法 |
| --- | --- |
| 忘记单用户模式（`standalone`）密码 | 删除 `./drclaw/secrets/auth.json` 后 `docker restart drclaw`，刷新登录页重新注册管理员 |
| Hub 模式下忘记管理员或医生密码 | 在宿主机查看/重置 Hub 库或通过管理员账号进入 `/hub/admin` 管理用户；初始未设 `.env` 密码时默认管理员密码为 `DrClaw@2026!` |
| OpenIM 日志出现 `on_kicked_offline` | 现网 2.0 容器与新 2.3 容器使用了同一个 OpenIM 机器人账号同时在线，停掉其中一个或为测试环境分配独立机器人账号 |
| 容器间无法访问 `drclaw-business` | 执行 `docker network inspect drclaw-net` 确认两个容器均已加入 `drclaw-net`，或将 MCP URL 改为宿主机真实内网 IP `http://<宿主机IP>:8087/mcp` |
