
import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, render_template, request, Response
from flask_socketio import SocketIO, emit, join_room

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
REPORTS_FILE = BASE_DIR / "reports.json"

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv(
    "SECRET_KEY",
    "change-this-secret-before-deploying"
)

socketio = SocketIO(
    app,
    cors_allowed_origins=None,
    async_mode="threading"
)

MAX_GUESTS = 5000

users = {}
sid_to_username = {}
public_history = []
private_history = defaultdict(list)
blocked = defaultdict(set)
restricted = defaultdict(set)
blocked_users = set()


def now():
    return datetime.now(timezone.utc).isoformat()


def clean(value, limit=40):
    return str(value or "").strip()[:limit]


def user_list():
    return [
        {
            "username": user["username"],
            "name": user["name"]
        }
        for user in users.values()
    ]


def broadcast_presence():
    socketio.emit("presence", {"users": user_list()})


def save_report(report):
    """Save member reports to a local JSON file."""
    try:
        if REPORTS_FILE.exists():
            try:
                saved = json.loads(
                    REPORTS_FILE.read_text(encoding="utf-8")
                )
                if not isinstance(saved, list):
                    saved = []
            except (json.JSONDecodeError, OSError):
                saved = []
        else:
            saved = []

        saved.append(report)

        REPORTS_FILE.write_text(
            json.dumps(saved, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

        return True

    except OSError as error:
        print(f"[REPORT SAVE ERROR] {error}", flush=True)
        return False


# =====================================
# WEBSITE AND GOOGLE SEO ROUTES
# =====================================

@app.get("/")
def index():
    return render_template("index.html")


@app.get("/robots.txt")
def robots():
    website_url = request.url_root.rstrip("/")

    content = (
        "User-agent: *\n"
        "Allow: /\n"
        f"Sitemap: {website_url}/sitemap.xml\n"
    )

    return Response(
        content,
        mimetype="text/plain"
    )


@app.get("/sitemap.xml")
def sitemap():
    website_url = request.url_root.rstrip("/")

    xml_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
    <url>
        <loc>{website_url}/</loc>
    </url>
</urlset>
"""

    return Response(
        xml_content,
        mimetype="application/xml"
    )


# =====================================
# MEMBER JOIN
# =====================================

@socketio.on("join")
def on_join(data):
    data = data or {}

    name = clean(data.get("name"), 32)
    username = clean(data.get("username"), 24).lower()

    if not name or not username or not username.replace("_", "").isalnum():
        emit("join_error", {
            "message": "Enter a name and a valid username (letters, numbers, underscore)."
        })
        return

    if username in blocked_users:
        emit("join_error", {
            "message": "This username is unavailable. Please contact the club developer."
        })
        return

    current_username = sid_to_username.get(request.sid)

    if current_username and current_username != username:
        users.pop(current_username, None)
        sid_to_username.pop(request.sid, None)

    if username in users and users[username]["sid"] != request.sid:
        emit("join_error", {
            "message": "That username is already in use. Please use your original username or try again later."
        })
        return

    if len(users) >= MAX_GUESTS and username not in users:
        emit("join_error", {
            "message": "The guest limit has been reached."
        })
        return

    users[username] = {
        "username": username,
        "name": name,
        "sid": request.sid,
        "joined": now()
    }

    sid_to_username[request.sid] = username

    join_room("public")

    emit("joined", {
        "username": username,
        "name": name,
        "history": public_history[-100:]
    })

    broadcast_presence()


# =====================================
# PUBLIC CHAT
# =====================================

@socketio.on("public_message")
def on_public_message(data):
    username = sid_to_username.get(request.sid)

    if not username:
        return

    message = clean((data or {}).get("message"), 1000)

    if not message:
        return

    item = {
        "username": username,
        "name": users[username]["name"],
        "message": message,
        "time": now()
    }

    public_history.append(item)
    del public_history[:-200]

    socketio.emit(
        "public_message",
        item,
        room="public"
    )


# =====================================
# PRIVATE CHAT
# =====================================

@socketio.on("private_message")
def on_private_message(data):
    sender = sid_to_username.get(request.sid)

    if not sender:
        return

    recipient = clean((data or {}).get("to"), 24).lower()
    message = clean((data or {}).get("message"), 1000)

    if not message or recipient not in users or recipient == sender:
        emit("private_error", {
            "message": "That user is unavailable."
        })
        return

    if recipient in blocked[sender] or sender in blocked[recipient]:
        emit("private_error", {
            "message": "This private conversation is blocked."
        })
        return

    if sender in restricted[recipient]:
        emit("private_error", {
            "message": "This user has limited private messages from your account."
        })
        return

    item = {
        "from": sender,
        "from_name": users[sender]["name"],
        "to": recipient,
        "to_name": users[recipient]["name"],
        "message": message,
        "time": now()
    }

    key = tuple(sorted((sender, recipient)))

    private_history[key].append(item)
    del private_history[key][:-200]

    socketio.emit(
        "private_message",
        item,
        to=users[sender]["sid"]
    )

    socketio.emit(
        "private_message",
        item,
        to=users[recipient]["sid"]
    )


@socketio.on("get_private_history")
def on_private_history(data):
    sender = sid_to_username.get(request.sid)
    recipient = clean((data or {}).get("with"), 24).lower()

    if not sender:
        return

    if (
        recipient not in users
        or recipient in blocked[sender]
        or sender in blocked[recipient]
    ):
        emit("private_history", {
            "with": recipient,
            "messages": []
        })
        return

    key = tuple(sorted((sender, recipient)))

    emit("private_history", {
        "with": recipient,
        "messages": private_history[key]
    })


# =====================================
# BLOCK USER
# =====================================

@socketio.on("block_user")
def on_block(data):
    username = sid_to_username.get(request.sid)
    target = clean((data or {}).get("username"), 24).lower()

    if not username or not target or target == username:
        emit("moderation_result", {
            "action": "block",
            "ok": False,
            "message": "Unable to block that user."
        })
        return

    blocked[username].add(target)

    emit("moderation_result", {
        "action": "block",
        "ok": True,
        "username": target
    })


# =====================================
# RESTRICT USER
# =====================================

@socketio.on("restrict_user")
def on_restrict(data):
    username = sid_to_username.get(request.sid)
    target = clean((data or {}).get("username"), 24).lower()

    if not username or not target or target == username:
        emit("moderation_result", {
            "action": "restrict",
            "ok": False,
            "message": "Unable to restrict that user."
        })
        return

    restricted[username].add(target)

    emit("moderation_result", {
        "action": "restrict",
        "ok": True,
        "username": target
    })


# =====================================
# REPORT USER
# =====================================

@socketio.on("report_user")
def on_report(data):
    reporter = sid_to_username.get(request.sid)

    target = clean(
        (data or {}).get("username"),
        24
    ).lower()

    reason = clean(
        (data or {}).get("reason"),
        500
    )

    if not reporter or not target or target == reporter or not reason:
        emit("moderation_result", {
            "action": "report",
            "ok": False,
            "message": "Choose a user and enter a reason."
        })
        return

    report = {
        "id": datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f"),
        "reporter_username": reporter,
        "reported_username": target,
        "reason": reason,
        "time": now(),
        "status": "Pending"
    }

    if not save_report(report):
        emit("moderation_result", {
            "action": "report",
            "ok": False,
            "message": "The report could not be saved. Please try again."
        })
        return

    print(
        f"[MEMBER REPORT] {report['time']} | "
        f"from @{reporter} | about @{target} | "
        f"reason: {reason}",
        flush=True
    )

    emit("moderation_result", {
        "action": "report",
        "ok": True,
        "message": "Report submitted and saved. Thank you for helping keep the club safe."
    })


# =====================================
# DISCONNECT
# =====================================

@socketio.on("disconnect")
def on_disconnect():
    username = sid_to_username.pop(request.sid, None)

    if (
        username
        and username in users
        and users[username]["sid"] == request.sid
    ):
        users.pop(username, None)
        broadcast_presence()


# =====================================
# RUN WEBSITE
# =====================================

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))

    socketio.run(
        app,
        host="0.0.0.0",
        port=port,
        debug=False,
        allow_unsafe_werkzeug=True
    )
