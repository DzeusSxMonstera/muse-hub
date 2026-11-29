from __future__ import annotations

import httpx

from ..base import Agent, Task
from ..registry import register


def _api_error(name: str, r: httpx.Response) -> RuntimeError:
    """Ubah respons error HTTP menjadi RuntimeError yang bisa dibaca manusia."""
    msg = ""
    try:
        data = r.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                msg = str(err.get("message") or err)
            elif err:
                msg = str(err)
            elif data.get("message"):
                msg = str(data["message"])
    except Exception:
        msg = r.text[:500]
    if not msg:
        msg = r.text[:500] or r.reason_phrase
    return RuntimeError(f"API '{name}': HTTP {r.status_code}: {msg}")


@register("openai_compat")
class OpenAICompatAgent(Agent):
    """ChatGPT, DeepSeek, Dola, dan semua layanan berformat /chat/completions."""

    async def run(self, task: Task) -> str:
        o = self.options
        if not o.get("api_key"):
            raise RuntimeError(f"API key untuk '{self.name}' belum diisi")
        messages = []
        if task.system:
            messages.append({"role": "system", "content": task.system})
        messages.append({"role": "user", "content": task.prompt})
        async with httpx.AsyncClient(timeout=self.timeout) as c:
            r = await c.post(
                o["base_url"].rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {o['api_key']}"},
                json={"model": o["model"], "messages": messages},
            )
            if r.status_code >= 400:
                raise _api_error(self.name, r)
            try:
                data = r.json()
                return data["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError, ValueError):
                raise RuntimeError(
                    f"API '{self.name}': respons tidak terduga (bukan format "
                    f"chat/completions): {r.text[:500]}")
