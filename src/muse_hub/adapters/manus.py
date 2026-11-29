from __future__ import annotations

import asyncio
import time

import httpx

from ..base import Agent, Task
from ..registry import register
from .openai_compat import _api_error


@register("manus")
class ManusAgent(Agent):
    """Submit tugas lalu polling sampai selesai.
    PENTING: path & nama field di bawah adalah asumsi. Cocokkan dengan dokumentasi
    API Manus terbaru sebelum mengaktifkan agen ini. Polling dibatasi deadline
    total (default 600 detik, atur lewat `poll_deadline_s` di config)."""

    SUBMIT_PATH = "/v1/tasks"
    STATUS_PATH = "/v1/tasks/{id}"

    async def run(self, task: Task) -> str:
        o = self.options
        if not o.get("api_key"):
            raise RuntimeError("MANUS_API_KEY belum diisi")
        deadline = time.monotonic() + float(o.get("poll_deadline_s", 600))
        base = o["base_url"].rstrip("/")
        headers = {"Authorization": f"Bearer {o['api_key']}"}
        async with httpx.AsyncClient(timeout=30, headers=headers) as c:
            r = await c.post(base + self.SUBMIT_PATH, json={"prompt": task.prompt})
            if r.status_code >= 400:
                raise _api_error(self.name, r)
            try:
                task_id = r.json()["id"]
            except (KeyError, TypeError, ValueError):
                raise RuntimeError(
                    f"API '{self.name}': respons submit tidak berisi 'id': "
                    f"{r.text[:500]}")
            while True:
                if time.monotonic() > deadline:
                    raise RuntimeError(
                        f"API '{self.name}': tugas {task_id} belum selesai "
                        f"dalam batas polling ({o.get('poll_deadline_s', 600)} dtk).")
                await asyncio.sleep(5)
                s = await c.get(base + self.STATUS_PATH.format(id=task_id))
                if s.status_code >= 400:
                    raise _api_error(self.name, s)
                try:
                    data = s.json()
                except ValueError:
                    raise RuntimeError(
                        f"API '{self.name}': respons status bukan JSON: "
                        f"{s.text[:500]}")
                status = data.get("status")
                if status in ("completed", "done", "success"):
                    return str(data.get("output") or data.get("result") or data)
                if status in ("failed", "error"):
                    raise RuntimeError(f"API '{self.name}': tugas gagal: {data}")
                if status not in ("pending", "running", "queued", "processing",
                                  "in_progress"):
                    raise RuntimeError(
                        f"API '{self.name}': status tak dikenal '{status}' "
                        f"untuk tugas {task_id}: {data}")
