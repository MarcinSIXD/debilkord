from flask import Flask, request, jsonify
from threading import Lock
from time import time
import os

app = Flask(__name__)
messages = []
users = {}
next_id = 1
lock = Lock()
ONLINE_SECONDS = 45
REMOVE_AFTER_SECONDS = 3600

def users_snapshot(now):
    # Caller holds lock so presence updates and cleanup stay consistent.
    for name in [n for n, seen in users.items() if now - seen > REMOVE_AFTER_SECONDS]:
        del users[name]
    result = [{"nick": name, "online": now - seen <= ONLINE_SECONDS}
              for name, seen in users.items()]
    result.sort(key=lambda u: (not u["online"], u["nick"].lower()))
    return result

@app.get("/")
def home():
    return "Debilkord server is running."

@app.get("/api/health")
def health():
    return jsonify({"ok": True})

@app.get("/api/messages")
def get_messages():
    try:
        after = int(request.args.get("after", "0"))
    except ValueError:
        after = 0
    with lock:
        result = [m for m in messages if m["id"] > after]
    return jsonify({"messages": result})

@app.post("/api/messages")
def post_message():
    global next_id
    data = request.get_json(silent=True) or {}
    nick = str(data.get("nick", "")).strip()[:24]
    text = str(data.get("text", "")).strip()[:1000]
    if not nick or not text:
        return jsonify({"error": "Nick i wiadomość są wymagane."}), 400
    with lock:
        message = {"id": next_id, "nick": nick, "text": text, "created": int(time())}
        next_id += 1
        messages.append(message)
        if len(messages) > 300:
            del messages[:-300]
    return jsonify({"ok": True, "id": message["id"]})

@app.post("/api/presence")
def update_presence():
    data = request.get_json(silent=True) or {}
    nick = str(data.get("nick", "")).strip()[:24]
    if not nick:
        return jsonify({"error": "Nick jest wymagany."}), 400
    now = time()
    with lock:
        users[nick] = now
        result = users_snapshot(now)
    return jsonify({"ok": True, "users": result})

@app.get("/api/users")
def get_users():
    now = time()
    with lock:
        result = users_snapshot(now)
    return jsonify({"users": result})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "10000")))
