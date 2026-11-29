from __future__ import annotations

import asyncio

import httpx

from ..base import Agent, Task
from ..registry import register
from .openai_compat import _api_error


@register("gemini_flow")
class GeminiFlowAgent(Agent):
    """Jembatan ke Gemini Flow.
    mode=http    : POST {base_url}{run_path} dengan {"prompt": ...}, ambil field "output"/"result"/"text".
    mode=command : jalankan CLI; token {prompt} diganti prompt.
    Sesuaikan dengan cara Anda menjalankan Gemini Flow."""

    async def run(self, task: Task) -> str:
        o = self.options
        if o.get("mode", "http") == "command":
            cmd = [part.replace("{prompt}", task.prompt) for part in o["command"]]
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            out, err = await proc.communicate()
            if proc.returncode != 0:
                raise RuntimeError(err.decode()[:500])
            return out.decode()
        async with httpx.AsyncClient(timeout=self.timeout) as c:
            r = await c.post(o["base_url"].rstrip("/") + o.get("run_path", "/run"),
                             json={"prompt": task.prompt, "system": task.system})
            if r.status_code >= 400:
                raise _api_error(self.name, r)
            try:
                data = r.json()
            except ValueError:
                raise RuntimeError(
                    f"API '{self.name}': respons bukan JSON (HTTP {r.status_code}): "
                    f"{r.text[:500]}")
            if not isinstance(data, dict):
                return str(data)
            for key in ("output", "result", "text"):
                if key in data:
                    return str(data[key])
            return str(data)
