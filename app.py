
import os
from datetime import datetime
from functools import wraps
from collections import defaultdict

from flask import (
    Flask, render_template, request,
    jsonify, session, abort
)
from flask_socketio import SocketIO, emit, disconnect
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

app.config["SECRET_KEY"] = os.getenv(
    "SECRET_KEY",
    "change-this-local-secret"
)

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.getenv("COOKIE_SECURE", "false").lower() == "true"
)

socketio = SocketIO(app)

DEV_URL_TOKEN = os.getenv("DEV_URL_TOKEN", "")
DEV_ACCESS_KEY = os.getenv("DEV_ACCESS_KEY", "")

MAX_GUESTS = 5000

# -------------------------
# CHAT STORAGE
# -------------------------

users = {}
sid_to_user = {}

public_history = []
private_history = defaultdict(list)
developer_history = defaultdict(list)

blocked_users = set()


# -------------------------
# HELPER FUNCTIONS
# -------------------------

def clean_username(value):
    return str(value or "").strip()[:24]


def clean_message(value):
    return str(value or "").strip()[:2000]


def get_time():
    return datetime.now().strftime("%I:%M %p")


def find_online_user(username):
    wanted = username.lower()

    for name in users:
        if name.lower() == wanted:
            return name

    return None


def online_users():
    return [
        {"username": username, "name": username}
        for username in users
    ]


def send_online_list():
    socketio.emit("online_users", online_users())


def valid_dev_token(token):
    return bool(DEV_URL_TOKEN) and token == DEV_URL_TOKEN


def developer_required(function):
    @wraps(function)
    def wrapper(token, *args, **kwargs):
        if not valid_dev_token(token):
            abort(404)

        if not session.get("is_dev"):
            return jsonify({
                "error": "Not authorized. Please log in."
            }), 401

        return function(token, *args, **kwargs)

    return wrapper


# -------------------------
# PUBLIC WEBSITE
# -------------------------

@app.route("/")
def home():
    return render_template("index.html")


# -------------------------
# DEVELOPER PRIVATE PAGE
# -------------------------

@app.route("/developer-inbox/<token>")
def developer_page(token):
    if not valid_dev_token(token):
        abort(404)

    return render_template(
        "developer.html",
        access_token=token
    )


@app.post("/api/dev-login/<token>")
def dev_login(token):
    if not valid_dev_token(token):
        abort(404)

    if not DEV_ACCESS_KEY:
        return jsonify({
            "error": "Developer access key is not configured."
        }), 500

    data = request.get_json(silent=True) or {}
    supplied_key = str(data.get("access_key", ""))

    if supplied_key != DEV_ACCESS_KEY:
        return jsonify({
            "error": "Incorrect access key."
        }), 401

    session.clear()
    session["is_dev"] = True

    return jsonify({"success": True})


@app.post("/api/dev-logout/<token>")
@developer_required
def dev_logout(token):
    session.clear()
    return jsonify({"success": True})


@app.get("/api/dev-status/<token>")
@developer_required
def dev_status(token):
    return jsonify({"is_dev": True})


@app.get("/api/dev-users/<token>")
@developer_required
def dev_users(token):
    return jsonify({"users": online_users()})


@app.get("/api/dev-inbox/<token>")
@developer_required
def dev_inbox(token):
    conversations = []

    for username, messages in developer_history.items():
        conversations.append({
            "username": username,
            "name": username,
            "messages": messages
        })

    conversations.sort(
        key=lambda item: item["username"].lower()
    )

    return jsonify({
        "conversations": conversations
    })


# -------------------------
# DEVELOPER REPLY
# -------------------------

@app.post("/api/dev-reply/<token>")
@developer_required
def dev_reply(token):
    data = request.get_json(silent=True) or {}

    username = clean_username(data.get("username"))
    message = clean_message(data.get("message"))

    if not username or not message:
        return jsonify({
            "error": "Username and message are required."
        }), 400

    item = {
        "author": "AC/ALI",
        "message": message,
        "time": get_time()
    }

    developer_history[username].append(item)

    # Find the guest's current socket connection.
    actual_username = find_online_user(username)

    if actual_username:
        guest_sid = users.get(actual_username)

        if guest_sid:
            socketio.emit(
                "developer_reply",
                item,
                to=guest_sid
            )

    return jsonify({"success": True})


# -------------------------
# REMOVE GUEST
# -------------------------

@app.post("/api/dev-remove/<token>")
@developer_required
def dev_remove(token):
    data = request.get_json(silent=True) or {}

    username = clean_username(data.get("username"))

    actual_username = find_online_user(username)

    if actual_username:
        guest_sid = users.get(actual_username)

        blocked_users.add(actual_username.lower())

        if guest_sid:
            socketio.emit(
                "removed",
                {"message": "You were removed by the developer."},
                to=guest_sid
            )

            users.pop(actual_username, None)
            sid_to_user.pop(guest_sid, None)

            disconnect(guest_sid, namespace="/")

        send_online_list()

    return jsonify({"success": True})


# -------------------------
# GUEST CONNECTION
# -------------------------

@socketio.on("connect")
def on_connect():
    pass


@socketio.on("join_chat")
def join_chat(data):
    data = data or {}

    username = clean_username(data.get("username"))

    if not username:
        emit("error_message", {
            "message": "Please enter a username."
        })
        return

    key = username.lower()

    if key in blocked_users:
        emit("error_message", {
            "message": "This username is not available."
        })
        return

    if find_online_user(username):
        emit("error_message", {
            "message": "That username is already in use."
        })
        return

    if len(users) >= MAX_GUESTS:
        emit("error_message", {
            "message": "The chat is currently full."
        })
        return

    users[username] = request.sid
    sid_to_user[request.sid] = username

    emit("join_success", {
        "username": username
    })

    emit("public_history", public_history[-100:])

    emit(
        "developer_history",
        developer_history.get(username, [])
    )

    send_online_list()

    socketio.emit("system_message", {
        "message": f"{username} joined the chat."
    })


# -------------------------
# PUBLIC MESSAGES
# -------------------------

@socketio.on("public_message")
def public_message(data):
    username = sid_to_user.get(request.sid)

    if not username:
        return

    data = data or {}
    message = clean_message(data.get("message"))

    if not message:
        return

    item = {
        "author": username,
        "message": message,
        "time": get_time()
    }

    public_history.append(item)

    if len(public_history) > 300:
        del public_history[:-300]

    socketio.emit("public_message", item)


# -------------------------
# GUEST PRIVATE MESSAGES
# -------------------------

@socketio.on("private_message")
def private_message(data):
    sender = sid_to_user.get(request.sid)

    if not sender:
        return

    data = data or {}

    recipient = clean_username(data.get("to"))
    message = clean_message(data.get("message"))

    if not recipient or not message:
        return

    actual_recipient = find_online_user(recipient)

    if not actual_recipient:
        emit("error_message", {
            "message": "That guest is not online."
        })
        return

    if actual_recipient.lower() == sender.lower():
        emit("error_message", {
            "message": "You cannot message yourself."
        })
        return

    item = {
        "author": sender,
        "to": actual_recipient,
        "message": message,
        "time": get_time()
    }

    pair = tuple(sorted([
        sender.lower(),
        actual_recipient.lower()
    ]))

    private_history[pair].append(item)

    recipient_sid = users.get(actual_recipient)

    if recipient_sid:
        socketio.emit(
            "private_message",
            item,
            to=recipient_sid
        )

    emit("private_message", item)


@socketio.on("request_private_history")
def request_private_history(data):
    username = sid_to_user.get(request.sid)

    if not username:
        return

    data = data or {}

    recipient = clean_username(data.get("to"))

    if not recipient:
        return

    pair = tuple(sorted([
        username.lower(),
        recipient.lower()
    ]))

    emit("private_history", {
        "to": recipient,
        "messages": private_history.get(pair, [])
    })


# -------------------------
# GUEST TO DEVELOPER CHAT
# -------------------------

@socketio.on("developer_message")
def developer_message(data):
    username = sid_to_user.get(request.sid)

    if not username:
        return

    data = data or {}

    message = clean_message(data.get("message"))

    if not message:
        return

    item = {
        "author": username,
        "message": message,
        "time": get_time()
    }

    developer_history[username].append(item)

    emit("developer_message_sent", item)


@socketio.on("request_developer_history")
def request_developer_history():
    username = sid_to_user.get(request.sid)

    if not username:
        return

    emit(
        "developer_history",
        developer_history.get(username, [])
    )


# -------------------------
# DISCONNECT
# -------------------------

@socketio.on("disconnect")
def on_disconnect():
    username = sid_to_user.pop(request.sid, None)

    if username:
        users.pop(username, None)

        send_online_list()

        socketio.emit("system_message", {
            "message": f"{username} left the chat."
        })


# -------------------------
# START SERVER
# -------------------------

if __name__ == "__main__":
    socketio.run(
        app,
        host="0.0.0.0",
        port=int(os.getenv("PORT", 5000)),
        debug=False
    )

