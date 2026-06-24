# REFLEX

A MIDI/touch sight-reading reflex trainer. Reads engraved notation (VexFlow),
grades you on reaction time, and schedules notes with latency-weighted spaced
repetition. Progress persists in SQLite and syncs across every device that
hits the same instance.

## Run it

```bash
docker compose up --build
```

Open **http://localhost:8000**. That's it. The SQLite DB lives in `./data`
(mounted volume, git-ignored), so your progress survives rebuilds.

No Docker? Same thing, bare:

```bash
pip install -r requirements.txt
REFLEX_DB=./data/reflex.db uvicorn app:app --reload --port 8000
```

## Two devices, one brain

You practise on two devices — iPad (touch) and a computer with the P-145 (MIDI,
Chrome/Edge only; Safari/iOS has no Web MIDI). To share progress between them,
run this on one always-on machine and point both at it:

- Same Wi-Fi: open `http://<that-machine-ip>:8000` on the iPad.
- Anywhere: deploy the container to any host (Fly.io, Render, a VPS) and use that URL.

The frontend auto-detects: served over http → syncs to the server; opened as a
plain file or on a static host with no `/api` → falls back to local storage.
Same `index.html`, no config.

## Play the P-145 on the Mac, see it on the iPad (MIDI bridge)

You don't need MIDI on the iPad at all. Capture MIDI where it works (the Mac,
in Chrome) and stream the notes to the iPad over your LAN:

1. Plug the P-145 into the **Mac**. Run the server **natively on the Mac** (not
   Docker — Docker on macOS can't see USB MIDI):
   ```bash
   pip install -r requirements.txt
   REFLEX_DB=./data/reflex.db uvicorn app:app --host 0.0.0.0 --port 8000
   ```
2. On the **Mac**, open `http://localhost:8000/bridge.html` in **Chrome/Edge**,
   allow MIDI. Leave that tab open — it forwards every note you play.
3. On the **iPad**, open `http://<mac-ip>:8000` in plain **Safari**, press Start.

Notes played on the Mac appear on the iPad in ~5–20 ms (LAN WebSocket). The iPad
is pure display; the Mac is the MIDI capture. No MIDIWeb app, no shim.

> The relay (`/ws`) just rebroadcasts `{"note": <int>}` to other clients — LAN,
> no auth. Fine for personal use; don't expose it to the open internet as-is.

*No-browser-tab variant:* if you'd rather not keep a Chrome tab open on the Mac,
read the P-145 natively with `python-rtmidi` and post notes to `/ws` from a small
script. Not included (native build deps); easy to add if you want it.

## Your data

```bash
sqlite3 data/reflex.db
```

```sql
-- progress over time
SELECT ts, notes, ROUND(accuracy*100) AS acc_pct, median_ms, instinct
FROM sessions ORDER BY id DESC LIMIT 20;

-- are you actually getting faster?
SELECT date(ts) AS day, ROUND(AVG(median_ms)) AS med_ms, ROUND(AVG(accuracy)*100) AS acc
FROM sessions GROUP BY day ORDER BY day;
```

`kv['state']` holds the live per-note mastery blob the app reads/writes.

## API

| Method | Path             | Purpose                          |
|--------|------------------|----------------------------------|
| GET    | `/api/progress`  | current note-mastery state       |
| PUT    | `/api/progress`  | persist full state `{state:{…}}` |
| POST   | `/api/session`   | log a finished session           |
| GET    | `/api/sessions`  | recent sessions (newest first)   |
| GET    | `/api/stats`     | lifetime aggregates              |
| WS     | `/ws`            | MIDI bridge relay (note events)  |

## Git

```bash
git init && git add . && git commit -m "REFLEX trainer"
```

`data/` is ignored — back it up separately (it's just a SQLite file). To wipe
progress, stop the app and `rm data/reflex.db`, or use **Reset all progress**
in the app's mastery panel.

## Notes

- P-145 MIDI works only on desktop Chrome/Edge. Allow the MIDI prompt.
- Offline: once served (or as the standalone file), everything is local — the
  notation engine is vendored, no CDN.
- Naturals only, grand staff C3–C6. Accidentals / interval mode are the obvious
  next additions.
