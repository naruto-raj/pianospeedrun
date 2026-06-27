# CLAUDE.md

## Why
A piano speed-trainer. Browser drills that grade you on reaction time and
schedule weak items with latency-weighted spaced repetition:
- **Reading** — read a note on the grand staff, play the key.
- **Chords/scales** — read a theory label ("G major scale", "C dominant 7th"),
  play the right keys.
Goal is instinctive recognition: symbol/label -> fingers, fast.

Plus a **song-practice** mode (Flowkey-style) that is *not* a speed drill: load
your own sheet music and play it, one chord at a time. It waits for the correct
notes before advancing, loops a measure range, isolates left/right/both hands,
and can play a passage back (synth audio + lit keys) so you learn it by ear.

## What
- **Backend**: one FastAPI app (`app.py`) that serves the static frontend and a
  small sync + MIDI-bridge API, backed by SQLite.
- **Frontend**: vanilla JS, no build step. Each trainer is a self-contained
  HTML page in `static/`. Two engraving engines are vendored — do not swap
  either for a CDN; offline must keep working:
  - `static/vendor/vexflow.js` — VexFlow, used by the reading/chords drills.
  - `static/vendor/verovio/verovio-toolkit-wasm.js` — Verovio (WASM, ~7 MB),
    used by the song-practice page to render MusicXML and drive wait-mode.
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
Open `http://localhost:8000` (reading), `/chords.html` (chords), and
`/play.html` (song practice). The trainers cross-link in their headers.

Key files:
- `app.py` — endpoints + WS hub + SQLite. API: `GET/PUT /api/progress`,
  `POST/GET /api/session`, `GET /api/sessions`, `GET /api/stats` (all take
  `?app=`), `WS /ws`, `POST/GET /api/bridge`, `GET /api/songs` +
  `GET /api/song?file=` (shared MusicXML library from `$REFLEX_SONGS`, default
  `./songs`; `get_song` strips to basename so there's no path traversal).
- `static/index.html` — reading trainer (single notes, C3-C6 grand staff).
- `static/chords.html` — chord/scale trainer (triads, scales, 7ths, 12 roots).
- `static/play.html` — song practice. Loads a MusicXML/`.mxl` either from a
  local file picker (read in-browser, never uploaded) or from the shared server
  library (see below); renders it with Verovio and runs a wait-mode engine.
- `static/bridge.html` — Mac-side MIDI capture page; posts notes to the bridge.
- `static/vendor/vexflow.js` — vendored engraving engine (reading/chords).
- `static/vendor/verovio/` — vendored Verovio toolkit (song practice).

### Song-practice engine (`play.html`)
The hard part lives client-side. On load: `tk.loadData(xml)` (or
`loadZipDataBuffer` for `.mxl`), then build a step list from
`tk.renderToTimemap()` — each timemap entry's `on[]` note ids become a chord
"step". Per note: MIDI pitch from `tk.getMIDIValuesForElement(id).pitch`
(**only valid after renderToTimemap/render**), staff number parsed from the MEI
(`tk.getMEI()`), measure index from the timemap's `measureOn`. Tied-note ends
and grace notes are excluded as required onsets. Wait-mode: highlight the
current step's notes (filtered by active hand), accumulate played notes, and
advance once every required pitch has been pressed. Loop bounds are **measure
indices**, not step indices (a measure can repeat). Verovio is configured with
`svgHtml5:true`, so SVG note ids land on `data-id` (not `id`) — select highlight
targets with `[data-id="..."]`. **Listen mode** drives the same step list on a
timer using each step's `tstamp` (deltas = note durations) and synthesises a
piano-ish tone with the Web Audio API (additive sines + decay envelope, no
sample files — keeps it offline). It reuses the practice highlight/scroll code
and wraps at the loop bounds.

## Conventions / constraints
- No frontend build/bundler. Keep pages dependency-free except vendored VexFlow
  and Verovio.
- Frontend auto-detects transport: served over http -> syncs to server + bridge;
  opened as a file or static host with no `/api` -> falls back to `localStorage`.
  Keep that fallback intact in any frontend change. `play.html` reuses the same
  input layer (Web MIDI + bridge + touch piano) and keeps its progress (current
  song + settings) in `localStorage`. Its only server use is the read-only song
  library (`/api/songs`, `/api/song`); with no `/api` the library hides and the
  local file picker still works. When a library song is loaded it stores just
  the filename (re-fetched on reload) instead of the file bytes.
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
- **Verovio call order**: `getMIDIValuesForElement` returns `undefined` pitch
  until `renderToTimemap()` (or a render) has run for the loaded score. Build the
  step list off the timemap first, then read pitches.
- **MusicXML accidentals**: Verovio's importer takes the notated `<accidental>`,
  not just `<alter>`. Real exports (MuseScore/Finale/Sibelius) always include
  both, so this is only a trap for hand-written test files.
- Song practice needs **uncompressed `.musicxml`/`.xml` or `.mxl`**. PDF/image
  scans (e.g. most of IMSLP) won't work — they aren't structured note data.

## Workflow
Explore -> plan -> implement -> commit. Prefer small diffs. Run the server and
click through the trainers after frontend changes. Use conventional commit
prefixes (feat:, fix:, refactor:, docs:).
