# Muse Hub

Menyambungkan **Muse AI** dengan **Gemini Flow**, **Gemini**, **ChatGPT**, **DeepSeek**, **Dola**, dan **Manus** lewat satu antarmuka `Agent`.

Repo: https://github.com/DzeusSxMonstera/muse-hub

```
Tujuan pengguna
      │
      ▼
   Anya / Muse (perencana & penyintesis) ──► rencana: langkah + agen + stage
      │
      ├─ stage 0 ─► [gemini_flow] [deepseek] [chatgpt]   (paralel)
      ├─ stage 1 ─► [manus]  (menerima hasil stage 0)
      ▼
   Anya / Muse (sintesis) ──► jawaban akhir
```

**Model pemakaian yang benar — baca dulu:** Muse (asisten Meta) TIDAK punya
endpoint API publik yang bisa dipanggil pakai API key. Jadi tidak ada adapter
`muse` di sini. Yang jadi perencana dan penyintesis adalah **Anya** (asisten
Muse yang menjalankan hub ini), dan hub dipakai sebagai **alat fan-out** ke AI
lain lewat CLI. Planner otomatis di dalam kode (`planner:` di
`config/agents.yaml`) adalah model nyata — default `deepseek` (murah + kuat
untuk perencanaan); `chatgpt` tersedia sebagai alternatif.

## Mulai cepat (lokal)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,server]"
cp .env.example .env     # isi API key, lalu: export $(grep -v '^#' .env | xargs)

muse-hub list
muse-hub ask deepseek "Tulis fungsi fibonacci di Python"
muse-hub run "Riset tren EV di Asia Tenggara lalu buat ringkasan 5 poin"
pytest -q
```

Server HTTP (opsional, LOKAL SAJA): `python -m muse_hub.server` lalu
`POST /run {"goal": "..."}`. Lihat bagian Keamanan di bawah — server HANYA
bind 127.0.0.1 dan WAJIB token Bearer.

## Menambah agen baru

1. Layanan berformat OpenAI: cukup tambah blok `type: openai_compat` di `config/agents.yaml`.
2. Layanan lain: buat `src/muse_hub/adapters/nama.py`, subclass `Agent`, tulis `run()`, beri `@register("nama")`, impor di `adapters/__init__.py`.

## Yang WAJIB Anda verifikasi

- **Manus**: path `/v1/tasks` dan nama field adalah asumsi, BELUM terverifikasi ke dokumentasi resmi Manus. JANGAN aktifkan (`enabled: true`) sebelum mencocokkannya. Polling dibatasi deadline total (default 600 dtk, atur `poll_deadline_s`).
- **Gemini Flow**: `mode: http` mengasumsikan ada server dengan `POST /run`; atau pakai `mode: command` untuk CLI. Sesuaikan dengan instalasi Anda.
- **Dola**: isi `base_url` dan `model` (endpoint ID) dari konsol penyedia, lalu set `enabled: true`.
- **Nama model** (diperbarui 29 Nov 2026 — model lama sudah dimatikan vendor):
  - `deepseek-chat` PENSIUN 24 Jul 2026 → pakai `deepseek-v4-flash` (default thinking mode ON).
  - `gemini-2.0-flash` DIMATIKAN Google 1 Jun 2026 (404) → pakai `gemini-3.6-flash` (cek via ListModels bila tidak jalan).
  - `gpt-4o` masih jalan di API, TAPI dimatikan OpenAI 14 Jan 2027 → pengganti resmi `gpt-6-luna`.
  - Selalu cek daftar model aktif penyedia sebelum mengandalkan satu nama model.

## Keamanan

- **LOKAL SAJA — ATURAN KERAS.** Server FastAPI HANYA bind 127.0.0.1
  (localhost). Kode menolak host lain (`0.0.0.0` / IP publik) dengan error.
  JANGAN expose server ini ke internet/publik. JANGAN jalankan di VPS tanpa
  firewall + auth — pelanggaran ini = kunci API bisa dipakai orang lain.
- **Token Bearer tetap wajib walau localhost-only.** Set env `MUSE_HUB_TOKEN`
  sebelum menjalankan server; server menolak start tanpa token, dan setiap
  request wajib membawa header `Authorization: Bearer <token>`.
- API key hanya dari environment variable; `.env` sudah ada di `.gitignore`.
  JANGAN pernah commit file `.env` atau menempel kunci di chat/file.
- Hasil satu agen diteruskan ke agen lain sebagai konteks, jadi jangan kirim
  data sensitif ke agen yang tidak Anda percaya.
- Konteks antar-stage dibatasi (default maks 8000 karakter, atur
  `settings.max_context_chars` di `config/agents.yaml`); bila dipotong,
  disisipkan penanda `[konteks dipotong]`.

## Perubahan v0.1.0 (29 Nov 2026)

- Planner palsu dihapus: adapter `muse` (endpoint OpenAI-compatible yang tidak
  ada) diganti planner model nyata (default `deepseek`); README menjelaskan
  model pemakaian yang benar (Anya sebagai perencana).
- Manus: deadline total polling (default 600 dtk), status tak dikenal = gagal
  langsung, respons non-JSON ditangani.
- Server: token Bearer wajib (tolak start tanpa `MUSE_HUB_TOKEN`) + bind
  HANYA 127.0.0.1 (tolak host lain).
- Orkestrator: cap konteks antar-stage (default 8000 karakter).
- Adapter: error API dibaca dan dilempar sebagai pesan jelas (bukan KeyError);
  Gemini tanpa candidates (blokir safety filter) dijelaskan; respons non-JSON
  ditangani.
- Nama model diperbarui: `deepseek-v4-flash`, `gemini-3.6-flash`, catatan
  pensiun `gpt-4o` (14 Jan 2027).
- Tes: 15 tes (registry, config, error adapter, cap konteks, guard server).

> Catatan: file CI (`.github/workflows/ci.yml`) belum ada di repo ini — token
> yang dipakai untuk push tidak punya scope `workflow`, dan GitHub menolak
> push file workflow tanpa scope itu. Tambahkan lewat web GitHub (Add file →
> `.github/workflows/ci.yml`) dengan isi standar: `actions/checkout@v4`,
> `setup-python@v5` (3.12), `pip install -e ".[dev]"`, `pytest -q`.
> Atau push dengan PAT yang punya scope `workflow`.

## Lisensi

MIT
