"""
REFLEX — sight-reading trainer backend.
Serves the static frontend and a tiny sync API backed by SQLite.

Endpoints
  GET  /api/progress         -> {"state": {<midi>: {s, seen, lat}}}
  PUT  /api/progress  {state} -> persists the full note-mastery state
  POST /api/session   {...}   -> logs one completed practice session
  GET  /api/sessions?limit=N  -> recent sessions (newest first)
  GET  /api/stats             -> quick aggregates over your history
  /                           -> the trainer (static/index.html)
"""
import os, json, sqlite3, datetime
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

DB = os.environ.get("REFLEX_DB", "/data/reflex.db")
os.makedirs(os.path.dirname(DB) or ".", exist_ok=True)

# Shared song library: drop .musicxml/.xml/.mxl files here on the machine running
# the server (e.g. the Mac) and every device on the LAN can load them in play.html
# without copying files around. Override location with $REFLEX_SONGS.
SONGS = os.environ.get("REFLEX_SONGS", "songs")
os.makedirs(SONGS, exist_ok=True)
SONG_EXT = (".musicxml", ".xml", ".mxl")


def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init():
    c = db()
    c.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT)")
    c.execute(
        """CREATE TABLE IF NOT EXISTS sessions (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            ts        TEXT,
            notes     INTEGER,
            correct   INTEGER,
            accuracy  REAL,
            median_ms INTEGER,
            instinct  INTEGER
        )"""
    )
    # migration: tag sessions with which trainer they came from
    try:
        c.execute("ALTER TABLE sessions ADD COLUMN app TEXT DEFAULT 'reflex'")
    except sqlite3.OperationalError:
        pass  # column already exists
    c.commit()
    c.close()


init()
app = FastAPI(title="REFLEX")


@app.get("/api/progress")
def get_progress(app: str = "reflex"):
    c = db()
    r = c.execute("SELECT v FROM kv WHERE k=?", ("state:" + app,)).fetchone()
    if r is None and app == "reflex":  # fall back to pre-namespacing key
        r = c.execute("SELECT v FROM kv WHERE k='state'").fetchone()
    c.close()
    return {"state": json.loads(r["v"]) if r else {}}


@app.put("/api/progress")
async def put_progress(req: Request, app: str = "reflex"):
    body = await req.json()
    app = body.get("app", app)
    state = body.get("state", {})
    c = db()
    c.execute(
        "INSERT INTO kv(k, v) VALUES(?, ?) "
        "ON CONFLICT(k) DO UPDATE SET v = excluded.v",
        ("state:" + app, json.dumps(state)),
    )
    c.commit()
    c.close()
    return {"ok": True}


@app.post("/api/session")
async def post_session(req: Request):
    b = await req.json()
    app = b.get("app", "reflex")
    notes = int(b.get("notes", 0) or 0)
    correct = int(b.get("correct", 0) or 0)
    acc = round(correct / notes, 4) if notes else 0.0
    ts = datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z"
    c = db()
    c.execute(
        "INSERT INTO sessions(ts, notes, correct, accuracy, median_ms, instinct, app) "
        "VALUES(?,?,?,?,?,?,?)",
        (ts, notes, correct, acc, b.get("median_ms"), int(b.get("instinct", 0) or 0), app),
    )
    c.commit()
    c.close()
    return {"ok": True}


@app.get("/api/sessions")
def get_sessions(limit: int = 100, app: str | None = None):
    c = db()
    if app:
        rows = c.execute(
            "SELECT * FROM sessions WHERE app=? ORDER BY id DESC LIMIT ?", (app, limit)
        ).fetchall()
    else:
        rows = c.execute(
            "SELECT * FROM sessions ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    c.close()
    return {"sessions": [dict(r) for r in rows]}


@app.get("/api/stats")
def get_stats(app: str | None = None):
    c = db()
    where = "WHERE app=?" if app else ""
    params = (app,) if app else ()
    r = c.execute(
        "SELECT COUNT(*) sessions, COALESCE(SUM(notes),0) notes, "
        "COALESCE(SUM(correct),0) correct, "
        "ROUND(AVG(accuracy),4) avg_accuracy, "
        "ROUND(AVG(median_ms)) avg_median_ms "
        "FROM sessions " + where,
        params,
    ).fetchone()
    c.close()
    return dict(r)


# ---- song library: shared MusicXML files served to any device on the LAN ---
@app.get("/api/songs")
def list_songs():
    try:
        files = sorted(
            f for f in os.listdir(SONGS)
            if not f.startswith(".") and f.lower().endswith(SONG_EXT)
        )
    except FileNotFoundError:
        files = []
    return {"dir": os.path.abspath(SONGS), "songs": files}


@app.get("/api/song")
def get_song(file: str):
    name = os.path.basename(file)  # strip any path components -> no traversal
    if not name.lower().endswith(SONG_EXT):
        raise HTTPException(status_code=404)
    path = os.path.join(SONGS, name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404)
    return FileResponse(path)


# ---- MIDI bridge: relay note events between machines -----------------------
# A capture page on the Mac (where the P-145 is plugged in) reads Web MIDI and
# sends {"note": <int>} over this socket; every other connected client (e.g. the
# iPad running the trainer in plain Safari) receives it and plays the note.
class Hub:
    def __init__(self):
        self.conns = set()

    async def join(self, ws):
        await ws.accept()
        self.conns.add(ws)

    def leave(self, ws):
        self.conns.discard(ws)

    async def relay(self, sender, data):
        for c in list(self.conns):
            if c is sender:
                continue
            try:
                await c.send_text(data)
            except Exception:
                self.conns.discard(c)


hub = Hub()
bridge_events = []
bridge_seq = 0


def add_bridge_event(event):
    global bridge_seq
    bridge_seq += 1
    item = {"seq": bridge_seq, **event}
    bridge_events.append(item)
    del bridge_events[:-100]
    return item


@app.post("/api/bridge")
async def post_bridge(req: Request):
    body = await req.json()
    event = {"bridge": True}
    if isinstance(body.get("midiInputs"), int):
        event["midiInputs"] = body["midiInputs"]
    if isinstance(body.get("note"), int):
        event["note"] = body["note"]
    item = add_bridge_event(event)
    await hub.relay(None, json.dumps(item))
    return {"ok": True, "seq": item["seq"]}


@app.get("/api/bridge")
def get_bridge(since: int = 0):
    return {"events": [e for e in bridge_events if e["seq"] > since], "seq": bridge_seq}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await hub.join(ws)
    try:
        while True:
            data = await ws.receive_text()
            await hub.relay(ws, data)
    except WebSocketDisconnect:
        hub.leave(ws)
    except Exception:
        hub.leave(ws)


# Frontend (registered last so /api/* and /ws win). html=True serves index.html.
app.mount("/", StaticFiles(directory="static", html=True), name="static")
