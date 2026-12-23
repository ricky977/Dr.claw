#!/usr/bin/env bash
# CentOS 离线环境：校验离线包 -> 导入镜像 -> 冷备现有 2.0 数据 -> 启动 Dr.Claw 2.3.0 Hub 多用户服务
set -euo pipefail

BUNDLE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_ROOT="${1:-$(pwd)}"
ARCHIVE_PATH="${BUNDLE_DIR}/drclaw-2.3.0-amd64.tar.gz"

echo "==> [1/4] Verifying SHA256 checksums ..."
(
  cd "${BUNDLE_DIR}"
  sha256sum -c SHA256SUMS
)

echo "==> [2/4] Loading offline Docker image (${ARCHIVE_PATH}) ..."
docker load -i "${ARCHIVE_PATH}"

TS="$(date +%Y%m%d_%H%M%S)"
COLD_BACKUP_DIR="${DEPLOY_ROOT}/cold_backups"
mkdir -p "${COLD_BACKUP_DIR}"

if [ -d "${DEPLOY_ROOT}/drclaw" ]; then
  echo "==> [3/4] Stopping existing drclaw container (if running) and creating immutable cold backup ..."
  if docker ps -a --format '{{.Names}}' | grep -qx 'drclaw'; then
    OLD_IMAGE="$(docker inspect --format '{{.Config.Image}}' drclaw 2>/dev/null || true)"
    if [ -n "${OLD_IMAGE}" ]; then
      printf '%s\n' "${OLD_IMAGE}" > "${COLD_BACKUP_DIR}/previous_image_${TS}.txt"
      ln -sfn "previous_image_${TS}.txt" "${COLD_BACKUP_DIR}/latest_previous_image.txt"
    fi
    docker stop drclaw || true
  fi
  tar -czf "${COLD_BACKUP_DIR}/drclaw_2.0_cold_backup_${TS}.tar.gz" -C "${DEPLOY_ROOT}" drclaw
  ln -sfn "drclaw_2.0_cold_backup_${TS}.tar.gz" "${COLD_BACKUP_DIR}/latest_cold_backup.tar.gz"
  echo "✓ Cold backup saved: ${COLD_BACKUP_DIR}/drclaw_2.0_cold_backup_${TS}.tar.gz"
else
  echo "==> [3/4] Fresh install detected in ${DEPLOY_ROOT}/drclaw (creating directories) ..."
  mkdir -p "${DEPLOY_ROOT}/drclaw/data" "${DEPLOY_ROOT}/drclaw/secrets" "${DEPLOY_ROOT}/drclaw/backups"
fi

echo "==> [4/4] Starting Dr.Claw 2.3.0 (Multi-user Hub mode) ..."
if [ ! -f "${DEPLOY_ROOT}/docker-compose.yml" ]; then
  cp "${BUNDLE_DIR}/docker-compose.yml" "${DEPLOY_ROOT}/docker-compose.yml"
fi

cd "${DEPLOY_ROOT}"
if docker compose version >/dev/null 2>&1; then
  docker compose up -d drclaw
else
  docker-compose up -d drclaw
fi

echo "✓ Dr.Claw 2.3.0 container started. Checking initial logs:"
sleep 3
docker logs --tail 40 drclaw || true
