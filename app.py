import os
import secrets
from collections import defaultdict
from datetime import datetime, timezone
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, render_template, request, session, jsonify
from flask_socketio import SocketIO, emit, join_room

load_dotenv()
app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY") or secrets.token_hex(32)
socketio = SocketIO(app, cors_allowed_origins=None, async_mode="threading")

MAX_GUESTS = 5000
DEV_PASSWORD = os.getenv("DEV_PASSWORD", "CHANGE_THIS_PASSWORD")

# Starter version: presence and messages are held in memory and reset on restart.
users = {}          # username -> {name, sid, joined}
sid_to_username = {}
public_history = []
private_history = defaultdict(list)
blocked = defaultdict(set)

def now():
    return datetime.now(timezone.utc).isoformat()

def clean(value, limit=40):
    return str(value or "").strip()[:limit]

@app.get("/")
def index():
    return render_template("index.html")

@app.post("/api/dev-login")
def dev_login():
    data = request.get_json(silent=True) or {}
    if not secrets.compare_digest(str(data.get("password", "")), DEV_PASSWORD):
        return jsonify(ok=False, error="Incorrect developer password."), 401
    session["is_dev"] = True
    return jsonify(ok=True)

@app.post("/api/dev-logout")
def dev_logout():
    session.pop("is_dev", None)
    return jsonify(ok=True)

@app.get("/api/dev-status")
def dev_status():
    return jsonify(is_dev=bool(session.get("is_dev")))

@app.get("/api/dev-users")
def dev_users():
    if not session.get("is_dev"):
        return jsonify(error="Not authorized"), 401
    return jsonify(users=[{"username": u, "name": info["name"]} for u, info in users.items()])

@app.post("/api/dev-remove")
def dev_remove():
    if not session.get("is_dev"):
        return jsonify(error="Not authorized"), 401
    username = clean((request.get_json(silent=True) or {}).get("username"), 24).lower()
    info = users.get(username)
    if info:
        socketio.emit("removed", {"message": "You were removed by the developer."}, to=info["sid"])
        socketio.disconnect(info["sid"], namespace="/")
    return jsonify(ok=True)

@socketio.on("join")
def on_join(data):
    name = clean((data or {}).get("name"), 32)
    username = clean((data or {}).get("username"), 24).lower()
    identity = clean((data or {}).get("identity"), 40)
    wlw = clean((data or {}).get("wlw"), 12)
    if not name or not username or not username.replace("_", "").isalnum():
        emit("join_error", {"message": "Enter a name and a valid username (letters, numbers, underscore)."})
        return
    old = sid_to_username.get(request.sid)
    if old and old in users:
        users.pop(old, None)
    if username in users and users[username]["sid"] != request.sid:
        emit("join_error", {"message": "That username is already in use. Please choose another."})
        return
    if len(users) >= MAX_GUESTS and username not in users:
        emit("join_error", {"message": "The guest limit has been reached. Please try again later."})
        return
    users[username] = {"name": name, "sid": request.sid, "joined": now(), "identity": identity, "wlw": wlw}
    sid_to_username[request.sid] = username
    join_room("public")
    emit("joined", {"username": username, "name": name, "history": public_history[-100:]})
    socketio.emit("presence", {"users": [{"username": u, "name": v["name"], "identity": v.get("identity","")} for u, v in users.items()]})

@socketio.on("public_message")
def on_public_message(data):
    username = sid_to_username.get(request.sid)
    if not username:
        return
    message = clean((data or {}).get("message"), 1000)
    if not message:
        return
    item = {"username": username, "name": users[username]["name"], "message": message, "time": now()}
    public_history.append(item)
    del public_history[:-200]
    socketio.emit("public_message", item, room="public")

@socketio.on("private_message")
def on_private_message(data):
    sender = sid_to_username.get(request.sid)
    if not sender:
        return
    recipient = clean((data or {}).get("to"), 24).lower()
    message = clean((data or {}).get("message"), 1000)
    if not message or recipient not in users or recipient == sender:
        emit("private_error", {"message": "That guest is unavailable."})
        return
    if recipient in blocked[sender] or sender in blocked[recipient]:
        emit("private_error", {"message": "This private conversation is unavailable."})
        return
    item = {"from": sender, "from_name": users[sender]["name"], "to": recipient,
            "message": message, "time": now()}
    key = tuple(sorted((sender, recipient)))
    private_history[key].append(item)
    del private_history[key][:-200]
    socketio.emit("private_message", item, to=users[sender]["sid"])
    socketio.emit("private_message", item, to=users[recipient]["sid"])

@socketio.on("get_private_history")
def on_private_history(data):
    sender = sid_to_username.get(request.sid)
    recipient = clean((data or {}).get("with"), 24).lower()
    if not sender or recipient not in users:
        emit("private_history", {"with": recipient, "messages": []})
        return
    key = tuple(sorted((sender, recipient)))
    emit("private_history", {"with": recipient, "messages": private_history[key]})

@socketio.on("disconnect")
def on_disconnect():
    username = sid_to_username.pop(request.sid, None)
    if username and username in users and users[username]["sid"] == request.sid:
        users.pop(username, None)
        socketio.emit("presence", {"users": [{"username": u, "name": v["name"], "identity": v.get("identity","")} for u, v in users.items()]})

@socketio.on("block_user")
def on_block(data):
    username = sid_to_username.get(request.sid)
    target = clean((data or {}).get("username"), 24).lower()
    if username and target and target != username:
        blocked[username].add(target)
        emit("block_result", {"ok": True, "username": target})

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    socketio.run(app, host="0.0.0.0", port=port, debug=False, allow_unsafe_werkzeug=True)
