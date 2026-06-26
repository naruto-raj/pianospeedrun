# CLAUDE.md

## Why
A piano speed-trainer. Two browser drills that grade you on reaction time and
schedule weak items with latency-weighted spaced repetition:
- **Reading** — read a note on the grand staff, play the key.
- **Chords/scales** — read a theory label ("G major scale", "C dominant 7th"),
  play the right keys.
Goal is instinctive recognition: symbol/label -> fingers, fast.

## What
- **Backend**: one FastAPI app (`app.py`) that serves the static frontend and a
  small sync + MIDI-bridge API, backed by SQLite.
- **Frontend**: vanilla JS, no build step. Each trainer is a self-contained
  HTML page in `static/`. VexFlow (music engraving) is vendored at
  `static/vendor/vexflow.js` — do not swap for a CDN; offline must keep working.
- **Persistence**: SQLite at `$REFLEX_DB` (default `/data/reflex.db`). `kv` holds
  per-trainer mastery state (`state:<app>`); `sessions` logs each finished
  session. Progress is namespaced per trainer via `?app=reflex` / `?app=chords`.
- **MIDI bridge**: lets a Mac (where Web MIDI works) capture a MIDI keyboard and
  relay note events to another device (e.g. iPad Safari). Dual transport:
  WebSocket `/ws` plus HTTP fallback `POST/GET /api/bridge` (polled). The server
  relays HTTP-posted events to WS listeners too, so both paths converge.

## How
Run locally (uv):
```bash
mkdir -p data
REFLEX_DB=./data/reflex.db uv run uvicorn app:app --host 0.0.0.0 --port 8000
```
Open `http://localhost:8000` (reading) and `/chords.html` (chords).

Key files:
- `app.py` — endpoints + WS hub + SQLite. API: `GET/PUT /api/progress`,
  `POST/GET /api/session`, `GET /api/sessions`, `GET /api/stats` (all take
  `?app=`), `WS /ws`, `POST/GET /api/bridge`.
- `static/index.html` — reading trainer (single notes, C3-C6 grand staff).
- `static/chords.html` — chord/scale trainer (triads, scales, 7ths, 12 roots).
- `static/bridge.html` — Mac-side MIDI capture page; posts notes to the bridge.
- `static/vendor/vexflow.js` — vendored engraving engine.

## Conventions / constraints
- No frontend build/bundler. Keep pages dependency-free except vendored VexFlow.
- Frontend auto-detects transport: served over http -> syncs to server + bridge;
  opened as a file or static host with no `/api` -> falls back to `localStorage`.
  Keep that fallback intact in any frontend change.
- SRS uses stdlib `sqlite3` only; don't add an ORM. Keep endpoints thin.
- Grading: per-note latency thresholds (INSTINCT < 700ms, GOOD < 1300ms). Chords
  and scales grade on latency / note-count so they're comparable.
- The `/ws` relay is LAN-only with no auth — fine for personal use; do not expose
  it raw to the public internet.

## Gotchas
- **Web MIDI** works only in desktop Chrome/Edge. Safari/iOS has none — on iPad
  you play by touch, or via the bridge from a Mac.
- `pyproject.toml` pins `requires-python >=3.14`; make sure your local
  interpreter satisfies it (or relax the pin) before running.
- Don't commit `data/` (SQLite + progress) — it's gitignored.

## Workflow
Explore -> plan -> implement -> commit. Prefer small diffs. Run the server and
click through both trainers after frontend changes. Use conventional commit
prefixes (feat:, fix:, refactor:, docs:).
