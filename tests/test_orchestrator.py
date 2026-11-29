import asyncio
import json

from muse_hub.base import Agent, Task
from muse_hub.orchestrator import Orchestrator


class Fake(Agent):
    def __init__(self, name, reply, **kw):
        super().__init__(name, description=name, retries=0, **kw)
        self.reply = reply

    async def run(self, task: Task) -> str:
        return self.reply(task) if callable(self.reply) else self.reply


def test_parallel_then_synthesis():
    plan = json.dumps({"steps": [
        {"agent": "a", "prompt": "x", "stage": 0},
        {"agent": "b", "prompt": "y", "stage": 0},
        {"agent": "a", "prompt": "rangkum", "stage": 1}]})
    muse = Fake("muse", lambda t: plan if "Agen tersedia" in t.prompt else "FINAL")
    out = asyncio.run(Orchestrator(
        {"muse": muse, "a": Fake("a", "A"), "b": Fake("b", "B")}, "muse").run("tes"))
    assert out["final"] == "FINAL"
    assert len(out["results"]) == 3


def test_fallback_when_plan_invalid():
    muse = Fake("muse", "bukan json")
    out = asyncio.run(Orchestrator({"muse": muse, "a": Fake("a", "A")}, "muse", "a").run("tes"))
    assert out["steps"][0]["agent"] == "a"
