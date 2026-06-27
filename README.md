# REFLEX

A MIDI/touch sight-reading reflex trainer. Reads engraved notation with
VexFlow, grades you on reaction time, and schedules notes with latency-weighted
spaced repetition. Progress persists in SQLite and syncs across every device
that hits the same instance.

Three trainers share the server, sync and MIDI bridge:

- **Reading** (`/`) — single notes, symbol -> key.
- **Chords/scales** (`/chords.html`) — a theory label ("G major scale",
  "C dominant 7th") -> play the right keys. Triads, scales and 7th chords across
  all 12 roots, graded per note, with a notation aid in guide mode. Choose what
  to drill in the "what to drill" panel.
- **Song practice** (`/play.html`) — load your own sheet music and play it, one
  chord at a time (Flowkey-style). It waits for the right notes before advancing,
  loops a measure range, and isolates left / right / both hands. See below.

Each trainer keeps separate progress and session history
(`/api/progress?app=reflex` vs `?app=chords`); a `state:<app>` key and an `app`
column on `sessions` keep them apart. Existing pre-namespacing progress is
preserved via a fallback read.

## Features

- Grand-staff note drills across C3-C6.
- USB MIDI input on desktop Chrome/Edge, plus touch input on the on-screen piano.
- iPad-friendly practice mode: capture MIDI on a Mac and relay it to Safari.
- Optional keyboard hiding so you focus on reading notation, not matching keys.
- Immediate feedback overlays: correct note names, wrong note names, pitch
  distance, and the wrong note rendered in red on the staff.
- Per-note mastery map and session stats backed by SQLite.

## Run it

```bash
pip install -r requirements.txt
REFLEX_DB=./data/reflex.db uvicorn app:app --host 0.0.0.0 --port 8000
```

Open **http://localhost:8000**. That's it. The SQLite DB lives in `./data`
(git-ignored), so your progress survives restarts.

## Song practice (`/play.html`)

Practise an actual piece, not just flashcards. Open `/play.html` and load a
**MusicXML** (`.musicxml` / `.xml`) or compressed **`.mxl`** file — export one
from MuseScore, Finale, Sibelius, or any notation app. The score is engraved
with [Verovio](https://www.verovio.org) (vendored, runs offline; your file never
leaves the browser).

**Load it two ways:**

- **From a file** — tap *Load file…* and pick a `.musicxml` / `.xml` / `.mxl`,
  or drag one onto the score (the file is read in your browser, never uploaded).
- **From the shared library** — drop scores into the `songs/` folder on the
  machine running the server (the Mac), and a *▾ from server* dropdown lets any
  device on the LAN load them. The files live once on the Mac — no copying a
  `.mxl` onto your iPad, which Safari won't even let you pick from Files. Change
  the folder with `$REFLEX_SONGS`; it's git-ignored.

Then play it at your own pace:

- **Wait mode** — the next chord is highlighted and the trainer waits until you
  play exactly those notes before advancing. Wrong notes don't move it forward.
- **Loop a passage** — step to a bar with **◀ m / m ▶**, hit **⟮ start**, step to
  the last bar, hit **end ⟯**. The looped bars are shaded right on the score and
  repeat until you nail them.
- **Listen** — hit **▶ listen** to hear the loop (or whole song) play itself
  while the keys and notes light up, so you learn the sound and the keystrokes.
  Slow it down with the **½× / ¾× / 1×** speed button.
- **One hand or both** — **L / both / R** isolate the left or right hand; the
  idle hand's notes are skipped so you can woodshed each part.
- **MIDI or touch** — same input layer as the drills: a USB keyboard in desktop
  Chrome/Edge, the on-screen piano, or notes relayed from a Mac via the bridge.

Progress (current score + settings) is remembered locally per device. Note: it
needs structured note data, so PDF/image scans (most of IMSLP) won't work; look
for MusicXML sources like [OpenScore](https://musescore.org/en/openscore) or the
[Mutopia Project](https://www.mutopiaproject.org).

## Two devices, one brain

You practise on two devices — iPad (touch) and a computer with the P-145 (MIDI,
Chrome/Edge only; Safari/iOS has no Web MIDI). To share progress between them,
run this on one always-on machine and point both at it:

- Same Wi-Fi: open `http://<that-machine-ip>:8000` on the iPad.
- Anywhere: deploy to any host (Fly.io, Render, a VPS) and use that URL.

The frontend auto-detects: served over http → syncs to the server; opened as a
plain file or on a static host with no `/api` → falls back to local storage.
Same `index.html`, no config.

## Play the P-145 on the Mac, see it on the iPad (MIDI bridge)

You don't need MIDI on the iPad at all. Capture MIDI where it works, usually
the Mac in Chrome, and stream the notes to the iPad over your LAN:

1. Plug the P-145 into the **Mac**. Run the server **natively on the Mac**:
   ```bash
   pip install -r requirements.txt
   REFLEX_DB=./data/reflex.db uvicorn app:app --host 0.0.0.0 --port 8000
   ```
2. On the **Mac**, open `http://localhost:8000/bridge.html` in **Chrome/Edge**,
   allow MIDI. Leave that tab open — it forwards every note you play.
3. On the **iPad**, open `http://<mac-ip>:8000` in plain **Safari**, press Start.

Important: do not open `static/bridge.html` directly as a `file://` URL. It can
see MIDI in that mode, but it cannot relay notes to the iPad. The bridge page
must be loaded from the running server: `http://localhost:8000/bridge.html`.

Notes played on the Mac appear on the iPad over the LAN. The app uses WebSocket
relay when available and an HTTP polling fallback for Safari/iPad reliability.
The iPad is pure display; the Mac is the MIDI capture. No MIDIWeb app, no shim.

> The relay endpoints (`/ws` and `/api/bridge`) are unauthenticated. Fine for
> personal LAN use; don't expose them to the open internet as-is.

*No-browser-tab variant:* if you'd rather not keep a Chrome tab open on the Mac,
read the P-145 natively with `python-rtmidi` and post notes to `/api/bridge`
from a small script. Not included (native build deps); easy to add if you want it.

## Practice UI

- **Start / Pause / Stop** control the current session.
- **Guide** highlights the matching key on the on-screen piano.
- **Keys** hides or shows the on-screen piano. The setting is saved in your
  browser.
- After each answer, the staff shows the note name, for example `C4`.
- On a miss, the staff keeps the target note in cyan and overlays the played
  note in red, including accidentals when needed. The text feedback also shows
  whether the played note was high or low.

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
| POST   | `/api/bridge`    | HTTP MIDI bridge note/meta event |
| GET    | `/api/bridge`    | poll bridge events after `since` |
| WS     | `/ws`            | MIDI bridge relay (note events)  |

## Data


`data/` is ignored — back it up separately (it's just a SQLite file). To wipe
progress, stop the app and `rm data/reflex.db`, or use **Reset all progress**
in the app's mastery panel.

## Notes

- P-145 MIDI works only on desktop Chrome/Edge. Allow the MIDI prompt.
- Offline: once served (or as the standalone file), everything is local — the
  notation engine is vendored, no CDN.
- The drill target pool is naturals only, grand staff C3-C6. Wrong-note feedback
  can still render accidental notes that you play.
- VexFlow 4.2.2 is vendored at `static/vendor/vexflow.js`. See
  <https://github.com/0xfe/vexflow> for upstream license and source.
