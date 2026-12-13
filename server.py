from flask import Flask, request, jsonify
from threading import Lock
from time import time

app = Flask(__name__)

messages = []
next_id = 1
lock = Lock()
MAX_MESSAGES = 300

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
        message = {
            "id": next_id,
            "nick": nick,
            "text": text,
            "created": int(time())
        }
        next_id += 1
        messages.append(message)
        if len(messages) > MAX_MESSAGES:
            del messages[:-MAX_MESSAGES]

    return jsonify({"ok": True, "id": message["id"]})

if __name__ == "__main__":
    import os
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "10000")))
