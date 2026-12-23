from flask import Flask, request, jsonify
from threading import Lock
from time import time
import os
import sqlite3

app = Flask(__name__)
messages = []
DB_PATH = os.environ.get("PRESENCE_DB", os.path.join(os.path.dirname(__file__), "presence.sqlite3"))
database = sqlite3.connect(DB_PATH, check_same_thread=False)
database.execute("CREATE TABLE IF NOT EXISTS presence (nick TEXT PRIMARY KEY, seen REAL NOT NULL, offline INTEGER NOT NULL DEFAULT 0)")
database.execute("CREATE TABLE IF NOT EXISTS accounts (nick TEXT PRIMARY KEY)")
database.commit()
next_id = 1
lock = Lock()

@app.get("/api/accounts/check")
def check_account():
    nick = request.args.get("nick", "").strip()
    if not nick or len(nick) > 24:
        return jsonify({"error": "Nick musi mieć od 1 do 24 znaków."}), 400
    with lock:
        exists = database.execute("SELECT 1 FROM accounts WHERE nick = ?", (nick,)).fetchone() is not None
    return jsonify({"exists": exists})

@app.post("/api/accounts")
def create_account():
    data = request.get_json(silent=True) or {}
    nick = str(data.get("nick", "")).strip()
    if not nick or len(nick) > 24:
        return jsonify({"error": "Nick musi mieć od 1 do 24 znaków."}), 400
    with lock:
        try:
            database.execute("INSERT INTO accounts (nick) VALUES (?)", (nick,))
            database.commit()
        except sqlite3.IntegrityError:
            database.rollback()
            return jsonify({"error": "Takie konto już istnieje."}), 409
    return jsonify({"ok": True})
ONLINE_SECONDS = 45
REMOVE_AFTER_SECONDS = 3 * 24 * 60 * 60

def users_snapshot(now):
    # Caller holds lock.
    database.execute("DELETE FROM presence WHERE seen < ?", (now - REMOVE_AFTER_SECONDS,))
    rows = database.execute("SELECT nick, seen, offline FROM presence").fetchall()
    database.commit()
    result = [{"nick": name, "online": not offline and now - seen <= ONLINE_SECONDS}
              for name, seen, offline in rows]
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
        database.execute("INSERT OR REPLACE INTO presence (nick, seen, offline) VALUES (?, ?, 0)", (nick, now))
        database.commit()
    return jsonify({"ok": True})

@app.post("/api/offline")
def mark_offline():
    data = request.get_json(silent=True) or {}
    nick = str(data.get("nick", "")).strip()[:24]
    if not nick:
        return jsonify({"error": "Nick jest wymagany."}), 400
    with lock:
        database.execute("UPDATE presence SET offline = 1 WHERE nick = ?", (nick,))
        database.commit()
    return jsonify({"ok": True})

@app.get("/api/users")
def get_users():
    now = time()
    with lock:
        result = users_snapshot(now)
    return jsonify({"users": result})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "10000")))
