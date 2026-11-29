import asyncio
import json
import textwrap

import httpx
import pytest

from muse_hub.adapters.gemini import GeminiAgent
from muse_hub.adapters.manus import ManusAgent
from muse_hub.adapters.openai_compat import OpenAICompatAgent
from muse_hub.base import Agent, Task
from muse_hub.orchestrator import Orchestrator
from muse_hub.registry import _resolve_env, load_config


class FakeResponse:
    def __init__(self, status_code=200, json_data=None, text=""):
        self.status_code = status_code
        self._json = json_data
        if text:
            self.text = text
        elif json_data is not None:
            self.text = json.dumps(json_data)
        else:
            self.text = ""
        self.reason_phrase = "OK"

    def json(self):
        if self._json is None:
            raise ValueError("not json")
        return self._json


class FakeClient:
    """Pengganti httpx.AsyncClient untuk tes (dipatch via monkeypatch)."""

    def __init__(self, responses, **kw):
        self._responses = responses if isinstance(responses, list) else [responses]
        self._i = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, *a, **kw):
        r = self._responses[min(self._i, len(self._responses) - 1)]
        self._i += 1
        return r

    async def get(self, *a, **kw):
        r = self._responses[min(self._i, len(self._responses) - 1)]
        self._i += 1
        return r


def patch_client(monkeypatch, responses):
    monkeypatch.setattr(httpx, "AsyncClient",
                        lambda **kw: FakeClient(responses, **kw))


# ---------- registry / config ----------

def test_resolve_env(monkeypatch):
    monkeypatch.setenv("HUB_TEST_KEY", "rahasia")
    out = _resolve_env({"api_key_env": "HUB_TEST_KEY", "model": "m1"})
    assert out == {"api_key": "rahasia", "model": "m1"}


def test_load_config_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("DS_KEY", "k-deepseek")
    monkeypatch.setenv("OA_KEY", "k-openai")
    cfg = tmp_path / "agents.yaml"
    cfg.write_text(textwrap.dedent("""\
        planner: deepseek
        default_agent: chatgpt
        settings:
          max_context_chars: 1234
        agents:
          - name: deepseek
            type: openai_compat
            base_url: https://api.deepseek.com/v1
            api_key_env: DS_KEY
            model: deepseek-chat
          - name: chatgpt
            type: openai_compat
            base_url: https://api.openai.com/v1
            api_key_env: OA_KEY
            model: gpt-4o
        """))
    agents, planner, default, settings = load_config(cfg)
    assert planner == "deepseek"
    assert default == "chatgpt"
    assert settings["max_context_chars"] == 1234
    assert set(agents) == {"deepseek", "chatgpt"}
    assert agents["deepseek"].options["api_key"] == "k-deepseek"


def test_load_config_unknown_type(tmp_path):
    cfg = tmp_path / "agents.yaml"
    cfg.write_text(textwrap.dedent("""\
        planner: muse
        agents:
          - name: muse
            type: muse
        """))
    with pytest.raises(ValueError, match="Tipe agen tidak dikenal"):
        load_config(cfg)


# ---------- error handling adapter ----------

def test_openai_error_body_dibaca(monkeypatch):
    patch_client(monkeypatch, FakeResponse(
        401, {"error": {"message": "Incorrect API key"}}))
    agent = OpenAICompatAgent("deepseek", base_url="https://x", api_key="k",
                              model="m", retries=0)
    res = asyncio.run(agent.safe_run(Task("halo")))
    assert not res.ok
    assert "HTTP 401" in res.error and "Incorrect API key" in res.error


def test_openai_respons_tak_terduga(monkeypatch):
    patch_client(monkeypatch, FakeResponse(200, {"foo": 1}))
    agent = OpenAICompatAgent("deepseek", base_url="https://x", api_key="k",
                              model="m", retries=0)
    res = asyncio.run(agent.safe_run(Task("halo")))
    assert not res.ok
    assert "tidak terduga" in res.error


def test_gemini_diblokir_safety(monkeypatch):
    patch_client(monkeypatch, FakeResponse(
        200, {"promptFeedback": {"blockReason": "SAFETY"}}))
    agent = GeminiAgent("gemini", api_key="k", model="gemini-3.6-flash", retries=0)
    res = asyncio.run(agent.safe_run(Task("halo")))
    assert not res.ok
    assert "SAFETY" in res.error and "blokir" in res.error


def test_gemini_ok(monkeypatch):
    patch_client(monkeypatch, FakeResponse(200, {"candidates": [
        {"content": {"parts": [{"text": "jawaban"}]}}]}))
    agent = GeminiAgent("gemini", api_key="k", model="gemini-3.6-flash", retries=0)
    res = asyncio.run(agent.safe_run(Task("halo")))
    assert res.ok and res.text == "jawaban"


def test_manus_status_tak_dikenal(monkeypatch):
    patch_client(monkeypatch, [
        FakeResponse(200, {"id": "t1"}),
        FakeResponse(200, {"status": "weird"}),
    ])
    agent = ManusAgent("manus", base_url="https://api.manus.ai",
                       api_key="k", retries=0)
    res = asyncio.run(agent.safe_run(Task("halo")))
    assert not res.ok
    assert "tak dikenal" in res.error


def test_manus_deadline(monkeypatch):
    patch_client(monkeypatch, FakeResponse(200, {"id": "t1"}))
    agent = ManusAgent("manus", base_url="https://api.manus.ai",
                       api_key="k", retries=0, poll_deadline_s=0)
    res = asyncio.run(agent.safe_run(Task("halo")))
    assert not res.ok
    assert "batas polling" in res.error


# ---------- server: lokal saja, token wajib ----------

def test_server_menolak_host_bukan_localhost(monkeypatch):
    monkeypatch.setenv("MUSE_HUB_TOKEN", "tes-token")
    import muse_hub.server as srv
    assert srv.ALLOWED_HOST == "127.0.0.1"
    with pytest.raises(ValueError, match="DITOLAK"):
        srv.run(host="0.0.0.0")
    with pytest.raises(ValueError, match="DITOLAK"):
        srv.run(host="192.168.1.10")


def test_server_menolak_start_tanpa_token():
    import os
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    env = {"PATH": os.environ["PATH"], "PYTHONPATH": str(root / "src")}
    r = subprocess.run([sys.executable, "-c", "import muse_hub.server"],
                       capture_output=True, text=True, env=env, cwd=root)
    assert r.returncode != 0
    assert "MUSE_HUB_TOKEN" in r.stderr


# ---------- cap konteks ----------

class Fake(Agent):
    def __init__(self, name, reply, **kw):
        super().__init__(name, description=name, retries=0, **kw)
        self.reply = reply
        self.seen = []

    async def run(self, task: Task) -> str:
        self.seen.append(task.prompt)
        return self.reply(task) if callable(self.reply) else self.reply


def test_cap_context_menandai_pemotongan():
    orch = Orchestrator({"a": Fake("a", "x")}, "a", max_context_chars=10)
    out = orch._cap_context("0123456789ABCDEF")
    assert out.startswith("[konteks dipotong]")
    assert out.endswith("6789ABCDEF")


def test_cap_context_dipakai_di_execute():
    a = Fake("a", "x" * 5000)
    b = Fake("b", "B")
    orch = Orchestrator({"a": a, "b": b}, "a", max_context_chars=100)
    steps = [{"agent": "a", "prompt": "p1", "stage": 0},
             {"agent": "b", "prompt": "p2", "stage": 1}]
    from muse_hub.orchestrator import Step
    steps = [Step(**s) for s in steps]
    asyncio.run(orch.execute(steps))
    assert "[konteks dipotong]" in b.seen[0]
    assert len(b.seen[0]) < 5000
