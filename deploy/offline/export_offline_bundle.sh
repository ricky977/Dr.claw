#!/usr/bin/env bash
# 在联网构建机导出 CentOS 纯离线交付包（含镜像 tar.gz、SHA256SUMS、编排与运维脚本）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
IMAGE_TAG="${1:-drclaw:2.3.0}"
OUT_DIR="${2:-${REPO_ROOT}/dist-offline}"

mkdir -p "${OUT_DIR}"
ARCHIVE_NAME="drclaw-2.3.0-amd64.tar.gz"

echo "==> [1/3] Exporting Docker image ${IMAGE_TAG} -> ${OUT_DIR}/${ARCHIVE_NAME} ..."
docker save "${IMAGE_TAG}" | gzip -1 > "${OUT_DIR}/${ARCHIVE_NAME}"

echo "==> [2/3] Copying offline compose & deployment scripts ..."
cp -f "${REPO_ROOT}/docker-compose.yml" "${OUT_DIR}/docker-compose.yml"
cp -f "${REPO_ROOT}/deploy/hub.yaml" "${OUT_DIR}/hub.yaml"
cp -f "${SCRIPT_DIR}/load_and_start.sh" "${OUT_DIR}/load_and_start.sh"
cp -f "${SCRIPT_DIR}/rollback.sh" "${OUT_DIR}/rollback.sh"
cp -f "${SCRIPT_DIR}/README_offline_deploy.md" "${OUT_DIR}/README_offline_deploy.md"
cp -f "${REPO_ROOT}/docs/DRCLAW_2.3.0_DEPLOYMENT_MANUAL_zh.md" "${OUT_DIR}/DRCLAW_2.3.0_DEPLOYMENT_MANUAL_zh.md"
cp -f "${REPO_ROOT}/docs/DRCLAW_2.3.0_CHANGELOG_zh.md" "${OUT_DIR}/DRCLAW_2.3.0_CHANGELOG_zh.md"
chmod +x "${OUT_DIR}/load_and_start.sh" "${OUT_DIR}/rollback.sh"

echo "==> [3/3] Generating SHA256SUMS ..."
(
  cd "${OUT_DIR}"
  sha256sum "${ARCHIVE_NAME}" docker-compose.yml hub.yaml load_and_start.sh rollback.sh README_offline_deploy.md DRCLAW_2.3.0_DEPLOYMENT_MANUAL_zh.md DRCLAW_2.3.0_CHANGELOG_zh.md > SHA256SUMS
)

echo "✓ Offline delivery bundle ready in: ${OUT_DIR}"
ls -lh "${OUT_DIR}"
