from __future__ import annotations

import argparse
import asyncio
import json

from .base import Task
from .orchestrator import Orchestrator
from .registry import load_config


def main():
    p = argparse.ArgumentParser(prog="muse-hub")
    p.add_argument("-c", "--config", default="config/agents.yaml")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    a = sub.add_parser("ask"); a.add_argument("agent"); a.add_argument("prompt")
    r = sub.add_parser("run"); r.add_argument("goal"); r.add_argument("--json", action="store_true")
    args = p.parse_args()

    agents, planner, default, settings = load_config(args.config)
    if args.cmd == "list":
        for ag in agents.values():
            print(f"{ag.name:12} {ag.description}")
    elif args.cmd == "ask":
        res = asyncio.run(agents[args.agent].safe_run(Task(args.prompt)))
        print(res.text if res.ok else f"GAGAL: {res.error}")
    else:
        out = asyncio.run(Orchestrator(
            agents, planner, default,
            max_context_chars=int(settings.get("max_context_chars", 8000))
        ).run(args.goal))
        print(json.dumps(out, ensure_ascii=False, indent=2) if args.json else out["final"])


if __name__ == "__main__":
    main()
