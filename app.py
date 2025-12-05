# server/app.py
import os
import json
import time
from threading import Lock
from flask import Flask, jsonify
from flask_cors import CORS
from flask_socketio import SocketIO, emit
from flask import request

# ---- config ----
COUNTER_FILE = "counter.json"
# ---- app ----
app = Flask(__name__)
CORS(app)  # разрешаем CORS для REST (SocketIO настраивается отдельно)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="eventlet")  # eventlet recommended

# thread-safety
lock = Lock()
connected_sids = set()

# load/save simple persistence (optional)
def load_counter():
    try:
        if os.path.exists(COUNTER_FILE):
            with open(COUNTER_FILE, "r") as f:
                data = json.load(f)
                return int(data.get("count", 0))
    except Exception:
        pass
    return 0

def save_counter(value):
    try:
        with open(COUNTER_FILE, "w") as f:
            json.dump({"count": int(value), "updated_at": time.time()}, f)
    except Exception:
        pass

# initialize
counter = load_counter()

# REST endpoint to fetch current state (helpful for debugging / client fallback)
@app.route("/state")
def state():
    return jsonify({"count": counter, "users": len(connected_sids)})

# Socket.IO events
@socketio.on("connect")
def handle_connect():
    sid = request.sid
    with lock:
        connected_sids.add(sid)
    # send full state to the connecting client
    emit("state", {"count": counter, "users": len(connected_sids)})
    # broadcast users count to everyone (so UI can show online users)
    socketio.emit("users", {"users": len(connected_sids)})

@socketio.on("disconnect")
def handle_disconnect():
    sid = request.sid
    with lock:
        connected_sids.discard(sid)
    socketio.emit("users", {"users": len(connected_sids)})

@socketio.on("click")
def handle_click(payload=None):
    # payload can optionally contain info (e.g. user id). Not required.
    global counter
    with lock:
        counter += 1
        save_counter(counter)
        update = {
            "count": counter,
            "by": payload if payload else None,
            "ts": int(time.time())
        }
    # broadcast updated counter to all clients
    socketio.emit("update", update)

@socketio.on("reset")  # optional admin reset event (no auth here; use with caution)
def handle_reset():
    global counter
    with lock:
        counter = 0
        save_counter(counter)
    socketio.emit("update", {"count": counter, "by": "reset", "ts": int(time.time())})

if __name__ == "__main__":
    # For local development (do not use this in Render production)
    socketio.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
