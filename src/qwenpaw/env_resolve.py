# -*- coding: utf-8 -*-
"""应用环境变量解析：``DRCLAW_*`` 优先，兼容 ``QWENPAW_*`` 与 ``COPAW_*``。"""

from __future__ import annotations

import os

_ENV_PREFIXES = ("DRCLAW_", "QWENPAW_", "COPAW_")


def env_suffix(key: str) -> str | None:
    """从 ``DRCLAW_FOO`` / ``QWENPAW_FOO`` / ``COPAW_FOO`` 提取 ``FOO``。"""
    for prefix in _ENV_PREFIXES:
        if key.startswith(prefix):
            return key[len(prefix) :]
    return None


def drclaw_env(name: str) -> str:
    """返回规范环境变量名 ``DRCLAW_<name>``（*name* 可带或不带前缀）。"""
    suffix = env_suffix(name)
    if suffix is None:
        suffix = name
    return f"DRCLAW_{suffix}"


def get_env(key: str, default: str = "") -> str:
    """按 DRCLAW → QWENPAW → COPAW 顺序读取环境变量。"""
    suffix = env_suffix(key)
    if suffix is None:
        return os.environ.get(key, default)
    for prefix in _ENV_PREFIXES:
        full = prefix + suffix
        if full in os.environ:
            return os.environ[full]
    return default


def set_env(key: str, value: str) -> None:
    """写入规范 ``DRCLAW_*`` 键，并同步镜像到 ``QWENPAW_*``。"""
    suffix = env_suffix(key) or key
    os.environ[f"DRCLAW_{suffix}"] = value
    os.environ[f"QWENPAW_{suffix}"] = value


def pop_env(key: str) -> str | None:
    """移除 DRCLAW / QWENPAW / COPAW 三个别名中的全部匹配项。"""
    suffix = env_suffix(key) or key
    removed: str | None = None
    for prefix in _ENV_PREFIXES:
        full = prefix + suffix
        if full in os.environ:
            removed = os.environ.pop(full)
    return removed


def sync_drclaw_env_aliases() -> int:
    """将 ``DRCLAW_*``（及缺失时的 ``COPAW_*``）镜像同步至 ``QWENPAW_*``。

    确保 2.3.0 中直接调用 ``os.getenv("QWENPAW_*")`` / ``os.environ`` 的模块
    以及派生的插件、Hub 子进程都能透明读取 ``DRCLAW_*`` 配置。
    """
    synced = 0
    snapshot = list(os.environ.items())

    for key, value in snapshot:
        if key.startswith("DRCLAW_") and len(key) > len("DRCLAW_"):
            qwen_key = "QWENPAW_" + key[len("DRCLAW_") :]
            if os.environ.get(qwen_key) != value:
                os.environ[qwen_key] = value
                synced += 1

    for key, value in snapshot:
        if key.startswith("COPAW_") and len(key) > len("COPAW_"):
            suffix = key[len("COPAW_") :]
            if (
                f"DRCLAW_{suffix}" not in os.environ
                and f"QWENPAW_{suffix}" not in os.environ
            ):
                os.environ[f"QWENPAW_{suffix}"] = value
                synced += 1

    return synced
