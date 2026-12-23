#!/bin/sh
# Dr.Claw 2.3.0 Container Entrypoint (Multi-user Hub mode by default; standalone fallback supported)
set -e

_first_set() {
  for name in "$@"; do
    eval "v=\${$name-}"
    if [ -n "$v" ]; then
      printf '%s' "$v"
      return 0
    fi
  done
  return 1
}

export DRCLAW_WORKING_DIR="$(_first_set DRCLAW_WORKING_DIR QWENPAW_WORKING_DIR COPAW_WORKING_DIR || true)"
DRCLAW_WORKING_DIR="${DRCLAW_WORKING_DIR:-/app/working}"
export DRCLAW_WORKING_DIR
export QWENPAW_WORKING_DIR="${DRCLAW_WORKING_DIR}"

export DRCLAW_SECRET_DIR="$(_first_set DRCLAW_SECRET_DIR QWENPAW_SECRET_DIR COPAW_SECRET_DIR || true)"
DRCLAW_SECRET_DIR="${DRCLAW_SECRET_DIR:-/app/working.secret}"
export DRCLAW_SECRET_DIR
export QWENPAW_SECRET_DIR="${DRCLAW_SECRET_DIR}"

export DRCLAW_BACKUP_DIR="$(_first_set DRCLAW_BACKUP_DIR QWENPAW_BACKUP_DIR COPAW_BACKUP_DIR || true)"
DRCLAW_BACKUP_DIR="${DRCLAW_BACKUP_DIR:-/app/working.backups}"
export DRCLAW_BACKUP_DIR
export QWENPAW_BACKUP_DIR="${DRCLAW_BACKUP_DIR}"

export DRCLAW_PORT="$(_first_set DRCLAW_PORT QWENPAW_PORT COPAW_PORT || true)"
DRCLAW_PORT="${DRCLAW_PORT:-8088}"
export DRCLAW_PORT
export QWENPAW_PORT="${DRCLAW_PORT}"

export DRCLAW_CHANNEL_PRESET="$(_first_set DRCLAW_CHANNEL_PRESET QWENPAW_CHANNEL_PRESET || true)"
DRCLAW_CHANNEL_PRESET="${DRCLAW_CHANNEL_PRESET:-channels-full}"
export DRCLAW_CHANNEL_PRESET
export QWENPAW_CHANNEL_PRESET="${DRCLAW_CHANNEL_PRESET}"

export DRCLAW_OFFLINE_MODE="${DRCLAW_OFFLINE_MODE:-true}"

RUNTIME_MODE="$(_first_set DRCLAW_RUNTIME_MODE QWENPAW_RUNTIME_MODE || true)"
RUNTIME_MODE="${RUNTIME_MODE:-hub}"
RUNTIME_MODE="$(printf '%s' "$RUNTIME_MODE" | tr '[:upper:]' '[:lower:]')"
export DRCLAW_RUNTIME_MODE="${RUNTIME_MODE}"

mkdir -p "${DRCLAW_WORKING_DIR}" "${DRCLAW_SECRET_DIR}" "${DRCLAW_BACKUP_DIR}"

if [ "${RUNTIME_MODE}" = "hub" ]; then
  HUB_DIR="$(_first_set DRCLAW_HUB_DIR QWENPAW_HUB_DIR || true)"
  HUB_DIR="${HUB_DIR:-${DRCLAW_WORKING_DIR}/hub}"
  export DRCLAW_HUB_DIR="${HUB_DIR}"
  export QWENPAW_HUB_DIR="${HUB_DIR}"
  mkdir -p "${HUB_DIR}"

  HUB_CONFIG_PATH="${DRCLAW_HUB_CONFIG:-${HUB_DIR}/hub.yaml}"
  if [ ! -f "${HUB_CONFIG_PATH}" ]; then
    cp /etc/drclaw/hub.yaml "${HUB_CONFIG_PATH}"
  fi

  PUBLIC_BASE_URL="$(_first_set DRCLAW_PUBLIC_BASE_URL QWENPAW_PUBLIC_BASE_URL || true)"
  if [ -z "${PUBLIC_BASE_URL}" ]; then
    PUBLIC_BASE_URL="http://127.0.0.1:${DRCLAW_PORT}"
  fi
  export DRCLAW_PUBLIC_BASE_URL="${PUBLIC_BASE_URL}"

  python - <<'PY'
import os
from pathlib import Path
import yaml
from qwenpaw.hub.bootstrap import bootstrap_container_hub

cfg_path = Path(os.environ.get("DRCLAW_HUB_CONFIG") or (Path(os.environ["DRCLAW_HUB_DIR"]) / "hub.yaml"))
raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
cp = raw.setdefault("control_plane", {})
explicit_url = os.environ.get("DRCLAW_PUBLIC_BASE_URL", "").strip()
if explicit_url and (not cp.get("public_base_url") or os.environ.get("DRCLAW_FORCE_PUBLIC_BASE_URL") == "1"):
    cp["public_base_url"] = explicit_url
    cfg_path.write_text(yaml.safe_dump(raw, sort_keys=False, allow_unicode=True), encoding="utf-8")

info = bootstrap_container_hub()
print(f"✓ Dr.Claw Hub ready at {info['hub_root']} (admin={info['admin_username']!r}, migrated_2_0={info['migrated_legacy_2_0']})")
if info["created_admin"] and info["used_default_password"]:
    print("============================================================")
    print(f"NOTICE: Initialized first Hub admin '{info['admin_username']}' with default password 'DrClaw@2026!'.")
    print("Please change the administrator password right after first login,")
    print("or set DRCLAW_AUTH_USERNAME and DRCLAW_AUTH_PASSWORD (>=8 chars) before first boot.")
    print("============================================================")
PY

  export DRCLAW_APP_COMMAND="drclaw hub --host 0.0.0.0 --port ${DRCLAW_PORT} --force-public --config ${HUB_CONFIG_PATH}"
else
  if [ ! -f "${DRCLAW_WORKING_DIR}/config.json" ]; then
    echo "📦 Initializing standalone Dr.Claw workspace in ${DRCLAW_WORKING_DIR}..."
    drclaw init --defaults --accept-security
  fi
  export DRCLAW_APP_COMMAND="drclaw app --host 0.0.0.0 --port ${DRCLAW_PORT}"
fi

envsubst '${DRCLAW_PORT} ${DRCLAW_APP_COMMAND}' \
  < /etc/supervisor/conf.d/supervisord.conf.template \
  > /etc/supervisor/conf.d/supervisord.conf
exec /usr/bin/supervisord -c /etc/supervisor/conf.d/supervisord.conf
