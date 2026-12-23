# Dr.Claw 2.3.0（Hub 多用户离线版）CentOS 部署与回滚指南

## 1. 离线交付包清单
- `drclaw-2.3.0-amd64.tar.gz`：`linux/amd64` 离线镜像（已内置全部 Python/渠道/Hub/医疗文档/OCR/Chromium/Console 依赖，运行期零公网请求）
- `SHA256SUMS`：完整性校验文件
- `docker-compose.yml`：离线容器编排（配置 `pull_policy: never` 与 `drclaw-net` 网络）
- `hub.yaml`：Hub 多用户默认配置（邀请制 `invite` + 单容器内 `local` 进程隔离）
- `load_and_start.sh`：一键校验、导入镜像、冷备旧数据并启动
- `rollback.sh`：1 分钟无损回退至旧版 2.0 镜像与冷备数据

## 2. CentOS 测试演练（推荐先用副本在 8089 端口验证）
1. 复制现网数据到独立测试目录（例如 `/opt/drclaw-test/drclaw/{data,secrets,backups}`），并配置独立测试 OpenIM 机器人账号（防止与现网 2.0 同号互踢）。
2. 执行导入与测试启动：
   ```bash
   DRCLAW_HOST_PORT=8089 \
   DRCLAW_PUBLIC_BASE_URL="http://<CentOS内网IP>:8089" \
   DRCLAW_AUTH_USERNAME=admin \
   DRCLAW_AUTH_PASSWORD="YourStrongPassword123!" \
   bash load_and_start.sh /opt/drclaw-test
   ```
   - 首次启动会自动初始化 Hub 管理员，并将原 2.0 单用户数据（含 `customized_skills/`、`active_skills/`、历史会话、记忆与配置）无损复制到该管理员的个人工作区。
   - 管理员登录 Web Console 后，可在 Hub 管理页生成邀请码，供其他医生注册独立隔离账号。

## 3. 正式切换与 1 分钟回滚
- **正式切换**：确认测试通过后，在正式目录执行：
  ```bash
  DRCLAW_PUBLIC_BASE_URL="http://<CentOS内网IP>:8088" \
  DRCLAW_AUTH_USERNAME=admin \
  DRCLAW_AUTH_PASSWORD="YourStrongPassword123!" \
  bash load_and_start.sh /opt/drclaw-prod
  ```
  脚本会自动停旧容器并将旧版 `./drclaw` 完整打包至 `cold_backups/latest_cold_backup.tar.gz`。
- **一键回滚**：
  ```bash
  bash rollback.sh /opt/drclaw-prod
  ```
