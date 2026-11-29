from __future__ import annotations

import os
from pathlib import Path

import yaml

from .base import Agent

AGENT_TYPES: dict[str, type[Agent]] = {}


def register(type_name: str):
    def deco(cls):
        AGENT_TYPES[type_name] = cls
        return cls
    return deco


def _resolve_env(opts: dict) -> dict:
    """Ubah key `xxx_env: NAMA` menjadi `xxx: <nilai env NAMA>`."""
    out = {}
    for k, v in opts.items():
        if k.endswith("_env"):
            out[k[:-4]] = os.environ.get(v, "")
        else:
            out[k] = v
    return out


def load_config(path: str | Path = "config/agents.yaml"):
    from . import adapters  # noqa: F401  (memicu registrasi)

    cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    agents: dict[str, Agent] = {}
    for item in cfg.get("agents", []):
        if not item.get("enabled", True):
            continue
        item = dict(item)
        type_name = item.pop("type")
        item.pop("enabled", None)
        if type_name not in AGENT_TYPES:
            raise ValueError(f"Tipe agen tidak dikenal: {type_name}")
        agents[item["name"]] = AGENT_TYPES[type_name](**_resolve_env(item))
    settings = cfg.get("settings", {}) or {}
    return agents, cfg.get("planner"), cfg.get("default_agent"), settings
