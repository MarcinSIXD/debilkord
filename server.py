from flask import Flask, request, jsonify
from threading import Lock
from time import time
import os
import sqlite3

app = Flask(__name__)
messages = []
deleted_messages = []
DB_PATH = os.environ.get("PRESENCE_DB", os.path.join(os.path.dirname(__file__), "presence.sqlite3"))
database = sqlite3.connect(DB_PATH, check_same_thread=False)
database.execute("CREATE TABLE IF NOT EXISTS presence (nick TEXT PRIMARY KEY, seen REAL NOT NULL, offline INTEGER NOT NULL DEFAULT 0)")
database.execute("CREATE TABLE IF NOT EXISTS accounts (nick TEXT PRIMARY KEY)")
database.execute("CREATE TABLE IF NOT EXISTS chat_groups (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE)")
database.execute("CREATE TABLE IF NOT EXISTS group_members (group_id INTEGER NOT NULL, nick TEXT NOT NULL, PRIMARY KEY (group_id, nick))")
database.commit()
next_id = 1
lock = Lock()
admin_notices = {}
ONLINE_SECONDS = 45
REMOVE_AFTER_SECONDS = 3 * 24 * 60 * 60

@app.get("/api/accounts/check")
def check_account():
    nick = request.args.get("nick", "").strip()
    if not nick or len(nick) > 24:
        return jsonify({"error": "Nick musi mieć od 1 do 24 znaków."}), 400
    with lock:
        exists = database.execute("SELECT 1 FROM accounts WHERE nick = ?", (nick,)).fetchone() is not None
    return jsonify({"exists": exists})

@app.get("/api/session")
def check_session():
    nick = request.args.get("nick", "").strip()
    with lock:
        exists = database.execute("SELECT 1 FROM accounts WHERE nick = ?", (nick,)).fetchone() is not None
        admin_message = admin_notices.pop(nick, None)
    return jsonify({"exists": exists, "admin_message": admin_message})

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

def users_snapshot(now):
    # Caller holds lock.
    database.execute("DELETE FROM presence WHERE seen < ?", (now - REMOVE_AFTER_SECONDS,))
    rows = database.execute("SELECT nick, seen, offline FROM presence").fetchall()
    database.commit()
    result = [{"nick": name, "online": not offline and now - seen <= ONLINE_SECONDS}
              for name, seen, offline in rows]
    result.sort(key=lambda user: (not user["online"], user["nick"].lower()))
    return result

def is_admin(data):
    return str(data.get("nick", "")).strip() == "admin"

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
    raw_group_id = request.args.get("group_id")
    try:
        group_id = int(raw_group_id) if raw_group_id else None
    except ValueError:
        return jsonify({"error": "Nieprawidłowa grupa."}), 400
    with lock:
        if group_id is not None:
            member = database.execute(
                "SELECT 1 FROM group_members WHERE group_id = ? AND nick = ?",
                (group_id, request.args.get("nick", ""))
            ).fetchone()
            if not member:
                return jsonify({"error": "Nie należysz do tej grupy."}), 403
        result = [message for message in messages
                  if message["id"] > after and message.get("group_id") == group_id]
        deleted_ids = [item["id"] for item in deleted_messages if item.get("group_id") == group_id]
    return jsonify({"messages": result, "deleted_ids": deleted_ids})

@app.post("/api/messages")
def post_message():
    global next_id
    data = request.get_json(silent=True) or {}
    nick = str(data.get("nick", "")).strip()[:24]
    text = str(data.get("text", "")).strip()[:1000]
    raw_group_id = data.get("group_id")
    try:
        group_id = int(raw_group_id) if raw_group_id is not None else None
    except (TypeError, ValueError):
        return jsonify({"error": "Nieprawidłowa grupa."}), 400
    if not nick or not text:
        return jsonify({"error": "Nick i wiadomość są wymagane."}), 400
    with lock:
        exists = database.execute("SELECT 1 FROM accounts WHERE nick = ?", (nick,)).fetchone()
        if not exists:
            return jsonify({"error": "Takiego konta już nie ma."}), 403
        if group_id is not None:
            member = database.execute(
                "SELECT 1 FROM group_members WHERE group_id = ? AND nick = ?", (group_id, nick)
            ).fetchone()
            if not member:
                return jsonify({"error": "Nie należysz do tej grupy."}), 403
        message = {"id": next_id, "nick": nick, "text": text,
                   "created": int(time()), "group_id": group_id}
        next_id += 1
        messages.append(message)
        if len(messages) > 300:
            del messages[:-300]
    return jsonify({"ok": True, "id": message["id"]})

@app.delete("/api/messages/<int:message_id>")
def delete_message(message_id):
    data = request.get_json(silent=True) or {}
    nick = str(data.get("nick", "")).strip()[:24]
    if not nick:
        return jsonify({"error": "Nick jest wymagany."}), 400
    with lock:
        message = next((item for item in messages if item["id"] == message_id), None)
        if message is None:
            return jsonify({"error": "Ta wiadomość już nie istnieje."}), 404
        if message.get("nick") != nick:
            return jsonify({"error": "Możesz usuwać tylko swoje wiadomości."}), 403
        messages.remove(message)
        deleted_messages.append({"id": message_id, "group_id": message.get("group_id")})
        if len(deleted_messages) > 1000:
            del deleted_messages[:-1000]
    return jsonify({"ok": True})

@app.get("/api/groups")
def get_groups():
    with lock:
        rows = database.execute("SELECT id, name FROM chat_groups ORDER BY name COLLATE NOCASE").fetchall()
        result = []
        for group_id, name in rows:
            members = [row[0] for row in database.execute(
                "SELECT nick FROM group_members WHERE group_id = ? ORDER BY nick COLLATE NOCASE", (group_id,)
            ).fetchall()]
            result.append({"id": group_id, "name": name, "members": members})
    return jsonify({"groups": result})

@app.post("/api/groups")
def create_group():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    creator = str(data.get("nick", "")).strip()[:24]
    if not name or len(name) > 14:
        return jsonify({"error": "Nazwa grupy musi mieć od 1 do 14 znaków."}), 400
    if not creator:
        return jsonify({"error": "Nick jest wymagany."}), 400
    requested = data.get("members", [])
    if not isinstance(requested, list):
        return jsonify({"error": "Nieprawidłowa lista osób."}), 400
    members = {str(person).strip()[:24] for person in requested if str(person).strip()}
    members.add(creator)
    with lock:
        try:
            database.execute("INSERT INTO chat_groups (name) VALUES (?)", (name,))
            group_id = database.execute("SELECT last_insert_rowid()").fetchone()[0]
            for person in members:
                database.execute("INSERT OR IGNORE INTO group_members (group_id, nick) VALUES (?, ?)",
                                 (group_id, person))
            database.commit()
        except sqlite3.IntegrityError:
            database.rollback()
            return jsonify({"error": "Grupa o tej nazwie już istnieje."}), 409
    return jsonify({"ok": True, "id": group_id, "name": name,
                    "members": sorted(members, key=str.lower)})

@app.post("/api/groups/<int:group_id>/join")
def join_group(group_id):
    data = request.get_json(silent=True) or {}
    nick = str(data.get("nick", "")).strip()[:24]
    with lock:
        exists = database.execute("SELECT 1 FROM chat_groups WHERE id = ?", (group_id,)).fetchone()
        member = database.execute("SELECT 1 FROM group_members WHERE group_id = ? AND nick = ?",
                                  (group_id, nick)).fetchone()
    if not exists:
        return jsonify({"error": "Ta grupa już nie istnieje."}), 404
    if not member:
        return jsonify({"error": "Nie zostałeś dodany do tej grupy."}), 403
    return jsonify({"ok": True})

@app.delete("/api/groups/<int:group_id>")
def delete_group(group_id):
    data = request.get_json(silent=True) or {}
    if not is_admin(data):
        return jsonify({"error": "Tylko admin może usuwać grupy."}), 403
    with lock:
        exists = database.execute("SELECT 1 FROM chat_groups WHERE id = ?", (group_id,)).fetchone()
        if not exists:
            return jsonify({"error": "Ta grupa już nie istnieje."}), 404
        database.execute("DELETE FROM group_members WHERE group_id = ?", (group_id,))
        database.execute("DELETE FROM chat_groups WHERE id = ?", (group_id,))
        database.commit()
        messages[:] = [message for message in messages if message.get("group_id") != group_id]
        deleted_messages[:] = [item for item in deleted_messages if item.get("group_id") != group_id]
    return jsonify({"ok": True})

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
    return jsonify({"users": [user for user in result if user["nick"] != "admin"]})

@app.get("/api/admin/users")
def admin_users():
    if request.args.get("nick", "").strip() != "admin":
        return jsonify({"error": "Tylko admin ma dostęp."}), 403
    with lock:
        rows = database.execute("SELECT nick FROM accounts WHERE nick != 'admin' ORDER BY nick COLLATE NOCASE").fetchall()
    return jsonify({"users": [row[0] for row in rows]})

@app.delete("/api/admin/users/<path:target_nick>")
def delete_account(target_nick):
    data = request.get_json(silent=True) or {}
    if not is_admin(data):
        return jsonify({"error": "Tylko admin może usuwać konta."}), 403
    target_nick = target_nick.strip()[:24]
    if not target_nick or target_nick == "admin":
        return jsonify({"error": "Nie można usunąć tego konta."}), 400
    with lock:
        exists = database.execute("SELECT 1 FROM accounts WHERE nick = ?", (target_nick,)).fetchone()
        if not exists:
            return jsonify({"error": "Takiego konta już nie ma."}), 404
        database.execute("DELETE FROM accounts WHERE nick = ?", (target_nick,))
        database.execute("DELETE FROM group_members WHERE nick = ?", (target_nick,))
        database.execute("DELETE FROM presence WHERE nick = ?", (target_nick,))
        admin_notices.pop(target_nick, None)
        database.commit()
    return jsonify({"ok": True})

@app.post("/api/admin/message")
def send_admin_message():
    data = request.get_json(silent=True) or {}
    if not is_admin(data):
        return jsonify({"error": "Tylko admin może wysyłać wiadomości."}), 403
    title = str(data.get("title", "")).strip()[:60]
    content = str(data.get("message", "")).strip()[:4000]
    targets = data.get("users", [])
    if not title or not content:
        return jsonify({"error": "Nazwa okna i wiadomość są wymagane."}), 400
    if not isinstance(targets, list):
        return jsonify({"error": "Nieprawidłowa lista odbiorców."}), 400
    targets = {str(target).strip()[:24] for target in targets if str(target).strip() and str(target).strip() != "admin"}
    with lock:
        existing = {row[0] for row in database.execute(
            "SELECT nick FROM accounts WHERE nick IN ({})".format(",".join("?" for _ in targets)),
            tuple(targets)
        ).fetchall()} if targets else set()
        for target in existing:
            admin_notices[target] = {"title": title, "message": content}
    return jsonify({"ok": True, "sent": len(existing)})

@app.post("/api/admin/reset")
def reset_server():
    global next_id
    data = request.get_json(silent=True) or {}
    if not is_admin(data):
        return jsonify({"error": "Tylko admin może zresetować serwer."}), 403
    with lock:
        database.execute("DELETE FROM group_members")
        database.execute("DELETE FROM chat_groups")
        database.execute("DELETE FROM presence")
        database.execute("DELETE FROM accounts")
        database.commit()
        messages.clear()
        deleted_messages.clear()
        admin_notices.clear()
        next_id = 1
    return jsonify({"ok": True})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "10000")))
