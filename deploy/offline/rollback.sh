#!/usr/bin/env bash
# CentOS 离线环境：1 分钟无损回滚至升级前冷备数据与旧版 2.0 镜像
set -euo pipefail

DEPLOY_ROOT="${1:-$(pwd)}"
COLD_BACKUP_DIR="${DEPLOY_ROOT}/cold_backups"
BACKUP_ARCHIVE="${2:-${COLD_BACKUP_DIR}/latest_cold_backup.tar.gz}"
OLD_IMAGE_FILE="${COLD_BACKUP_DIR}/latest_previous_image.txt"

if [ ! -f "${BACKUP_ARCHIVE}" ]; then
  echo "ERROR: Cold backup archive not found: ${BACKUP_ARCHIVE}" >&2
  exit 1
fi

OLD_IMAGE="${DRCLAW_ROLLBACK_IMAGE:-}"
if [ -z "${OLD_IMAGE}" ] && [ -f "${OLD_IMAGE_FILE}" ]; then
  OLD_IMAGE="$(cat "${OLD_IMAGE_FILE}")"
fi
OLD_IMAGE="${OLD_IMAGE:-drclaw:2.0.0}"

echo "==> [1/3] Stopping Dr.Claw 2.3.0 container ..."
docker stop drclaw 2>/dev/null || true
docker rm drclaw 2>/dev/null || true

echo "==> [2/3] Restoring cold backup (${BACKUP_ARCHIVE}) ..."
if [ -d "${DEPLOY_ROOT}/drclaw" ]; then
  mv "${DEPLOY_ROOT}/drclaw" "${DEPLOY_ROOT}/drclaw.2.3.rollback.$(date +%Y%m%d_%H%M%S)"
fi
tar -xzf "${BACKUP_ARCHIVE}" -C "${DEPLOY_ROOT}"

echo "==> [3/3] Starting previous 2.0 container (${OLD_IMAGE}) ..."
cd "${DEPLOY_ROOT}"
if docker compose version >/dev/null 2>&1; then
  DRCLAW_IMAGE="${OLD_IMAGE}" docker compose up -d drclaw
else
  DRCLAW_IMAGE="${OLD_IMAGE}" docker-compose up -d drclaw
fi

echo "✓ Rollback to ${OLD_IMAGE} complete."
