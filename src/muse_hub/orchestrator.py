from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass

from .base import Agent, Result, Task


@dataclass
class Step:
    agent: str
    prompt: str
    stage: int = 0


PLAN_SYSTEM = (
    "Kamu adalah orkestrator AI. Pecah tujuan pengguna menjadi langkah dan "
    "tugaskan ke agen yang paling cocok. Balas HANYA JSON: "
    '{"steps":[{"agent":"nama","prompt":"instruksi","stage":0}]}. '
    "Langkah dengan stage sama berjalan paralel; stage lebih tinggi menerima hasil "
    "stage sebelumnya. Maksimal 5 langkah."
)


def _extract_json(text: str) -> dict:
    a, b = text.find("{"), text.rfind("}")
    if a == -1 or b == -1:
        raise ValueError("tidak ada JSON")
    return json.loads(text[a:b + 1])


class Orchestrator:
    def __init__(self, agents: dict[str, Agent], planner: str, default_agent: str | None = None,
                 max_context_chars: int = 8000):
        if planner not in agents:
            raise ValueError(f"Planner '{planner}' tidak ada / tidak aktif")
        self.agents = agents
        self.planner = agents[planner]
        self.default_agent = default_agent or next(
            (n for n in agents if n != planner), planner)
        self.max_context_chars = max_context_chars

    def _catalog(self) -> str:
        return "\n".join(
            f"- {a.name}: {a.description} (kemampuan: {', '.join(a.capabilities) or '-'})"
            for a in self.agents.values() if a is not self.planner)

    async def plan(self, goal: str) -> list[Step]:
        task = Task(prompt=f"Agen tersedia:\n{self._catalog()}\n\nTujuan: {goal}", system=PLAN_SYSTEM)
        res = await self.planner.safe_run(task)
        try:
            if not res.ok:
                raise ValueError(res.error)
            steps = [Step(s["agent"], s["prompt"], int(s.get("stage", 0)))
                     for s in _extract_json(res.text)["steps"]]
            steps = [s for s in steps if s.agent in self.agents and s.agent != self.planner.name][:5]
            if not steps:
                raise ValueError("rencana kosong")
            return steps
        except Exception:  # noqa: BLE001  fallback aman
            return [Step(self.default_agent, goal, 0)]

    def _cap_context(self, context: str) -> str:
        """Batasi konteks antar-stage supaya tidak meledak.
        Bila dipotong, ambil bagian TERAKHIR dan beri penanda."""
        if len(context) <= self.max_context_chars:
            return context
        return "[konteks dipotong]\n" + context[-self.max_context_chars:]

    async def execute(self, steps: list[Step]) -> list[Result]:
        results: list[Result] = []
        for stage in sorted({s.stage for s in steps}):
            context = "\n\n".join(f"[{r.agent}]\n{r.text}" for r in results if r.ok)
            context = self._cap_context(context)
            batch = [s for s in steps if s.stage == stage]
            tasks = []
            for s in batch:
                prompt = s.prompt if not context else f"{s.prompt}\n\nKonteks dari langkah sebelumnya:\n{context}"
                tasks.append(self.agents[s.agent].safe_run(Task(prompt=prompt)))
            results.extend(await asyncio.gather(*tasks))
        return results

    async def synthesize(self, goal: str, results: list[Result]) -> str:
        body = "\n\n".join(
            f"[{r.agent}] " + (r.text if r.ok else f"GAGAL: {r.error}") for r in results)
        task = Task(
            prompt=f"Tujuan: {goal}\n\nHasil agen:\n{body}\n\nGabungkan menjadi satu jawaban akhir yang ringkas dan akurat. Sebutkan jika ada agen yang gagal.",
            system="Kamu adalah penyintesis hasil dari banyak AI.")
        res = await self.planner.safe_run(task)
        return res.text if res.ok else body

    async def run(self, goal: str) -> dict:
        steps = await self.plan(goal)
        results = await self.execute(steps)
        final = await self.synthesize(goal, results)
        return {"final": final, "steps": [s.__dict__ for s in steps],
                "results": [r.__dict__ for r in results]}
