from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class Task:
    prompt: str
    system: str | None = None
    meta: dict = field(default_factory=dict)


@dataclass
class Result:
    agent: str
    ok: bool
    text: str = ""
    error: str | None = None
    latency_s: float = 0.0


class Agent(ABC):
    """Antarmuka tunggal. Tiap layanan AI cukup mengimplementasikan run()."""

    def __init__(self, name: str, description: str = "", capabilities: list[str] | None = None,
                 timeout: float = 120.0, retries: int = 1, **options):
        self.name = name
        self.description = description
        self.capabilities = capabilities or []
        self.timeout = timeout
        self.retries = retries
        self.options = options

    @abstractmethod
    async def run(self, task: Task) -> str:
        ...

    async def safe_run(self, task: Task) -> Result:
        start = time.monotonic()
        last_err = None
        for attempt in range(self.retries + 1):
            try:
                text = await asyncio.wait_for(self.run(task), timeout=self.timeout)
                return Result(self.name, True, text, latency_s=time.monotonic() - start)
            except Exception as e:  # noqa: BLE001
                last_err = f"{type(e).__name__}: {e}"
                await asyncio.sleep(min(2 ** attempt, 5))
        return Result(self.name, False, error=last_err, latency_s=time.monotonic() - start)
