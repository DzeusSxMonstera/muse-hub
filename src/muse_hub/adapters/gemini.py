from __future__ import annotations

import httpx

from ..base import Agent, Task
from ..registry import register
from .openai_compat import _api_error

BASE = "https://generativelanguage.googleapis.com/v1beta/models"


@register("gemini")
class GeminiAgent(Agent):
    async def run(self, task: Task) -> str:
        o = self.options
        if not o.get("api_key"):
            raise RuntimeError("GEMINI_API_KEY belum diisi")
        body = {"contents": [{"role": "user", "parts": [{"text": task.prompt}]}]}
        if task.system:
            body["systemInstruction"] = {"parts": [{"text": task.system}]}
        async with httpx.AsyncClient(timeout=self.timeout) as c:
            r = await c.post(f"{BASE}/{o['model']}:generateContent",
                             headers={"x-goog-api-key": o["api_key"]}, json=body)
            if r.status_code >= 400:
                raise _api_error(self.name, r)
            try:
                data = r.json()
            except ValueError:
                raise RuntimeError(
                    f"API '{self.name}': respons bukan JSON: {r.text[:500]}")
            candidates = data.get("candidates") or []
            if not candidates:
                feedback = data.get("promptFeedback") or {}
                block = feedback.get("blockReason")
                raise RuntimeError(
                    f"API '{self.name}': tidak ada jawaban dari Gemini. "
                    + (f"Alasan blokir: {block}. " if block else "")
                    + "Kemungkinan prompt diblokir safety filter — "
                    "coba ubah prompt atau periksa safety settings. "
                    f"Feedback: {feedback}")
            parts = candidates[0].get("content", {}).get("parts") or []
            text = "".join(p.get("text", "") for p in parts)
            if not text:
                raise RuntimeError(
                    f"API '{self.name}': jawaban kosong dari Gemini "
                    f"(finishReason: {candidates[0].get('finishReason')}).")
            return text
