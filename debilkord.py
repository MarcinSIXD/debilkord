import tkinter as tk
from tkinter import messagebox
import threading
import urllib.request
import urllib.error
import json
import time

# Wklej tutaj adres serwera po wdrozeniu, np. https://debilkord.onrender.com
SERVER_URL = "https://TU-WKLEJ-ADRES-SERWERA.onrender.com"

POLL_SECONDS = 1.5
last_id = 0
nick = ""
running = True

def request_json(path, data=None, timeout=12):
    url = SERVER_URL.rstrip("/") + path
    headers = {"Content-Type": "application/json"}
    body = None if data is None else json.dumps(data, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read().decode("utf-8")
        return json.loads(raw) if raw else {}

def show_chat():
    global nick, last_id

    nick = nick_entry.get().strip()[:24]
    if not nick:
        messagebox.showwarning("debilkord", "Wpisz nick.")
        return

    if "TU-WKLEJ-ADRES" in SERVER_URL:
        messagebox.showerror(
            "Brak adresu serwera",
            "Najpierw trzeba wdrożyć serwer i wkleić jego adres do SERVER_URL w pliku debilkord.py."
        )
        return

    try:
        request_json("/api/health")
    except Exception as e:
        messagebox.showerror("Nie można połączyć", f"Nie udało się połączyć z serwerem.\n\n{e}")
        return

    root.title("debilkord - gadanie")
    root.geometry("820x600")
    for widget in root.winfo_children():
        widget.destroy()

    top = tk.Frame(root, bg="#202225")
    top.pack(fill="x")
    tk.Label(top, text="debilkord - gadanie", fg="white", bg="#202225",
             font=("Arial", 16, "bold"), pady=10).pack(side="left", padx=12)
    status = tk.Label(top, text="Połączono", fg="#8ee28e", bg="#202225")
    status.pack(side="right", padx=12)

    body = tk.Frame(root, bg="#36393f")
    body.pack(fill="both", expand=True)

    canvas = tk.Canvas(body, bg="#36393f", highlightthickness=0)
    scrollbar = tk.Scrollbar(body, orient="vertical", command=canvas.yview)
    messages_frame = tk.Frame(canvas, bg="#36393f")
    window_id = canvas.create_window((0, 0), window=messages_frame, anchor="nw")

    def resize_frame(event):
        canvas.itemconfigure(window_id, width=event.width)
    canvas.bind("<Configure>", resize_frame)
    messages_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)

    bottom = tk.Frame(root, bg="#202225", padx=10, pady=10)
    bottom.pack(fill="x")
    entry = tk.Entry(bottom, font=("Arial", 13))
    entry.pack(side="left", fill="x", expand=True, ipady=8)

    def add_message(message):
        row = tk.Frame(messages_frame, bg="#36393f")
        row.pack(fill="x", padx=12, pady=5)
        mine = message.get("nick") == nick
        bubble_bg = "#5865f2" if mine else "#40444b"
        anchor = "e" if mine else "w"
        label_text = f"(ty) :  {message.get('text', '')}" if mine else f"{message.get('nick', 'ktoś')} :  {message.get('text', '')}"
        bubble = tk.Label(row, text=label_text, bg=bubble_bg, fg="white",
                          font=("Arial", 12), padx=12, pady=8,
                          wraplength=560, justify="left")
        bubble.pack(side=anchor, padx=(80, 0) if mine else (0, 80))
        canvas.update_idletasks()
        canvas.yview_moveto(1)

    def send(event=None):
        text = entry.get().strip()
        if not text:
            return
        if len(text) > 1000:
            messagebox.showwarning("debilkord", "Wiadomość może mieć maksymalnie 1000 znaków.")
            return
        try:
            request_json("/api/messages", {"nick": nick, "text": text})
            entry.delete(0, tk.END)
        except Exception as e:
            status.config(text="Brak połączenia", fg="#ff7777")
            messagebox.showerror("Błąd wysyłania", str(e))

    entry.bind("<Return>", send)
    tk.Button(bottom, text="WYŚLIJ", command=send, bg="#5865f2", fg="white",
              activebackground="#4752c4", relief="flat", padx=18, pady=8).pack(side="right", padx=(8, 0))

    def poll():
        global last_id, running
        while running:
            try:
                result = request_json(f"/api/messages?after={last_id}")
                for message in result.get("messages", []):
                    last_id = max(last_id, int(message["id"]))
                    root.after(0, add_message, message)
                root.after(0, lambda: status.config(text="Połączono", fg="#8ee28e"))
            except Exception:
                root.after(0, lambda: status.config(text="Łączenie...", fg="#ffcc66"))
            time.sleep(POLL_SECONDS)

    threading.Thread(target=poll, daemon=True).start()
    entry.focus_set()

def close_app():
    global running
    running = False
    root.destroy()

root = tk.Tk()
root.title("debilkord")
root.geometry("360x190")
root.resizable(False, False)
root.configure(bg="#202225")
tk.Label(root, text="wpisz nik", font=("Arial", 18, "bold"),
         fg="white", bg="#202225").pack(pady=(28, 16))
nick_entry = tk.Entry(root, font=("Arial", 14), justify="center")
nick_entry.pack(ipady=5, padx=35, fill="x")
nick_entry.bind("<Return>", lambda event: show_chat())
tk.Button(root, text="WEJDŹ", command=show_chat, bg="#5865f2", fg="white",
          relief="flat", padx=20, pady=7).pack(pady=15)
root.protocol("WM_DELETE_WINDOW", close_app)
root.mainloop()
