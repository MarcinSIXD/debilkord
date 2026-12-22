import tkinter as tk
from tkinter import messagebox
import threading, urllib.request, json, time
import queue

SERVER_URL = "https://debilkord.onrender.com"
POLL_SECONDS = 1.5
last_id = 0
nick = ""
running = True

def request_json(path, data=None, timeout=15):
    url = SERVER_URL.rstrip("/") + path
    body = None if data is None else json.dumps(data, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read().decode("utf-8")
        return json.loads(raw) if raw else {}

def show_chat():
    global nick, last_id
    nick = nick_entry.get().strip()[:24]
    if not nick:
        messagebox.showwarning("debilkord", "Wpisz nick.")
        return
    try:
        request_json("/api/health")
    except Exception as e:
        messagebox.showerror("Nie można połączyć", f"Nie udało się połączyć z serwerem.\n\n{e}")
        return

    root.title("debilkord - gadanie")
    root.geometry("1000x650")
    root.minsize(760, 450)
    for widget in root.winfo_children():
        widget.destroy()

    top = tk.Frame(root, bg="#202225")
    top.pack(fill="x")
    tk.Label(top, text="debilkord - gadanie", fg="white", bg="#202225",
             font=("Arial", 16, "bold"), pady=10).pack(side="left", padx=12)
    status = tk.Label(top, text="Połączono", fg="#8ee28e", bg="#202225")
    status.pack(side="right", padx=12)

    main = tk.Frame(root, bg="#36393f")
    main.pack(fill="both", expand=True)

    users_panel = tk.Frame(main, bg="#2f3136", width=205)
    users_panel.pack(side="left", fill="y")
    users_panel.pack_propagate(False)
    tk.Label(users_panel, text="UŻYTKOWNICY", bg="#2f3136", fg="#b9bbbe",
             font=("Arial", 10, "bold")).pack(anchor="w", padx=13, pady=(15, 8))
    users_list = tk.Frame(users_panel, bg="#2f3136")
    users_list.pack(fill="both", expand=True, padx=8, pady=(0, 10))
    tk.Frame(main, bg="#202225", width=2).pack(side="left", fill="y")

    chat_area = tk.Frame(main, bg="#36393f")
    chat_area.pack(side="left", fill="both", expand=True)
    messages_wrap = tk.Frame(chat_area, bg="#36393f")
    messages_wrap.pack(fill="both", expand=True)
    chat_text = tk.Text(messages_wrap, bg="#36393f", fg="white",
                        font=("Arial", 12), wrap="word", borderwidth=0,
                        highlightthickness=0, padx=14, pady=10,
                        cursor="xterm", exportselection=False)
    scrollbar = tk.Scrollbar(messages_wrap, orient="vertical", command=chat_text.yview)
    chat_text.configure(yscrollcommand=scrollbar.set, state="disabled")
    chat_text.tag_configure("mine", background="#5865f2", foreground="white",
                            justify="right", lmargin1=60, lmargin2=60,
                            rmargin=8, spacing1=5, spacing3=5)
    chat_text.tag_configure("other", background="#40444b", foreground="white",
                            justify="left", lmargin1=8, lmargin2=8,
                            rmargin=60, spacing1=5, spacing3=5)
    scrollbar.pack(side="right", fill="y")
    chat_text.pack(side="left", fill="both", expand=True)

    def select_all(_event):
        chat_text.tag_add("sel", "1.0", "end-1c")
        return "break"

    chat_text.bind("<Control-a>", select_all)
    def copy_selection(_event=None):
        try:
            selected = chat_text.get("sel.first", "sel.last")
        except tk.TclError:
            return "break"
        root.clipboard_clear()
        root.clipboard_append(selected)
        return "break"

    chat_text.bind("<Control-c>", copy_selection)
    menu = tk.Menu(chat_text, tearoff=False)
    menu.add_command(label="Kopiuj", command=copy_selection)
    menu.add_command(label="Zaznacz wszystko", command=lambda: select_all(None))
    chat_text.bind("<Button-3>", lambda event: menu.tk_popup(event.x_root, event.y_root))

    bottom = tk.Frame(chat_area, bg="#202225", padx=10, pady=10)
    bottom.pack(fill="x")
    entry = tk.Entry(bottom, font=("Arial", 13))
    entry.pack(side="left", fill="x", expand=True, ipady=8)

    def add_message(message):
        at_bottom = chat_text.yview()[1] >= 0.98
        mine = message.get("nick") == nick
        label_text = f"(ty) :  {message.get('text', '')}" if mine else f"{message.get('nick', 'ktoś')} :  {message.get('text', '')}"
        chat_text.configure(state="normal")
        chat_text.insert("end", label_text + "\n", "mine" if mine else "other")
        chat_text.configure(state="disabled")
        if at_bottom:
            chat_text.see("end")

    def refresh_users(users):
        for widget in users_list.winfo_children():
            widget.destroy()
        users.sort(key=lambda u: (not u.get("online", False), u.get("nick", "").lower()))
        if not users:
            tk.Label(users_list, text="Nikogo jeszcze nie ma", bg="#2f3136",
                     fg="#888888", font=("Arial", 10)).pack(anchor="w", pady=4)
            return
        for user in users:
            online = user.get("online", False)
            line = tk.Frame(users_list, bg="#2f3136")
            line.pack(fill="x", pady=3)
            tk.Label(line, text="●", fg="#43b581" if online else "#747f8d",
                     bg="#2f3136", font=("Arial", 11)).pack(side="left", padx=(4, 8))
            name = user.get("nick", "nieznany")
            if name == nick:
                name += " (ty)"
            tk.Label(line, text=name, fg="#dcddde" if online else "#92969c",
                     bg="#2f3136", font=("Arial", 10)).pack(side="left")

    def send(event=None):
        text = entry.get().strip()
        if not text:
            return "break"
        if len(text) > 1000:
            messagebox.showwarning("debilkord", "Wiadomość może mieć maksymalnie 1000 znaków.")
            return "break"
        try:
            request_json("/api/messages", {"nick": nick, "text": text})
            entry.delete(0, tk.END)
        except Exception as e:
            status.config(text="Brak połączenia", fg="#ff7777")
            messagebox.showerror("Błąd wysyłania", str(e))
        return "break"

    entry.bind("<Return>", send)
    tk.Button(bottom, text="WYŚLIJ", command=send, bg="#5865f2", fg="white",
              activebackground="#4752c4", relief="flat", padx=18, pady=8).pack(side="right", padx=(8, 0))

    events = queue.Queue()

    def apply_events():
        try:
            while True:
                kind, value = events.get_nowait()
                if kind == "message":
                    add_message(value)
                elif kind == "users":
                    refresh_users(value)
                elif kind == "status":
                    status.config(text=value[0], fg=value[1])
        except queue.Empty:
            pass
        if running:
            root.after(100, apply_events)

    def poll():
        global last_id
        while running:
            connected = True
            try:
                presence = request_json("/api/presence", {"nick": nick})
                # Also support servers that do not return the user list here.
                people = presence if "users" in presence else request_json("/api/users")
                events.put(("users", people.get("users", [])))
            except Exception:
                connected = False
            try:
                result = request_json(f"/api/messages?after={last_id}")
                for message in result.get("messages", []):
                    last_id = max(last_id, int(message["id"]))
                    events.put(("message", message))
            except Exception:
                connected = False
            events.put(("status", ("Połączono", "#8ee28e") if connected
                        else ("Łączenie...", "#ffcc66")))
            time.sleep(POLL_SECONDS)

    root.after(100, apply_events)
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
