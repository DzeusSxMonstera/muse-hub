"""Server HTTP OPSIONAL (mode utama tetap CLI lokal).
Jalankan: python -m muse_hub.server   (atau uvicorn muse_hub.server:app --host 127.0.0.1 --port 8000)

ATURAN KERAS — LOKAL SAJA:
- Server HANYA bind 127.0.0.1 (localhost). JANGAN PERNAH 0.0.0.0 atau IP publik.
  Fungsi run() di bawah MENOLAK host lain dengan error jelas.
- Token Bearer (MUSE_HUB_TOKEN) TETAP WAJIB walau localhost-only: server menolak
  start tanpa token, dan setiap request wajib membawa header
  `Authorization: Bearer <token>`.
- JANGAN expose server ini ke internet/publik. JANGAN jalankan di VPS tanpa
  firewall + auth — pelanggaran ini = kunci API bisa dipakai orang lain."""

import os

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from .orchestrator import Orchestrator
from .registry import load_config

# Satu-satunya host yang diizinkan. 0.0.0.0 / IP publik DILARANG.
ALLOWED_HOST = "127.0.0.1"

TOKEN = os.environ.get("MUSE_HUB_TOKEN", "")
if not TOKEN:
    raise RuntimeError(
        "MUSE_HUB_TOKEN belum di-set. Server menolak start tanpa token auth. "
        "Set env MUSE_HUB_TOKEN ke string rahasia, lalu kirim di setiap request "
        "sebagai header: Authorization: Bearer <token>.")

app = FastAPI(title="Muse Hub")
agents, planner, default, settings = load_config()
orch = Orchestrator(agents, planner, default,
                    max_context_chars=int(settings.get("max_context_chars", 8000)))

_bearer = HTTPBearer(auto_error=False)


def require_auth(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)):
    if not creds or creds.credentials != TOKEN:
        raise HTTPException(status_code=401, detail="token auth tidak valid")
    return True


class Goal(BaseModel):
    goal: str


@app.get("/agents")
def list_agents(_: bool = Depends(require_auth)):
    return [{"name": a.name, "description": a.description} for a in agents.values()]


@app.post("/run")
async def run(body: Goal, _: bool = Depends(require_auth)):
    return await orch.run(body.goal)


def run(host: str = ALLOWED_HOST, port: int = 8000):
    """Jalankan server HANYA di localhost. Host lain ditolak keras."""
    if host not in (ALLOWED_HOST, "localhost"):
        raise ValueError(
            f"Host '{host}' DITOLAK: muse-hub hanya boleh bind 127.0.0.1 "
            "(localhost). 0.0.0.0 / IP publik tidak pernah diizinkan — "
            "kunci API bisa dipakai orang lain.")
    import uvicorn
    uvicorn.run(app, host=ALLOWED_HOST, port=port)


if __name__ == "__main__":
    run(host=os.environ.get("MUSE_HUB_HOST", ALLOWED_HOST),
        port=int(os.environ.get("MUSE_HUB_PORT", "8000")))
