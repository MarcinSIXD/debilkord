import tkinter as tk
from tkinter import messagebox
import threading, urllib.request, json, time
from urllib.parse import quote
import queue
import re
from datetime import datetime
from functools import lru_cache

EMOJI_PATTERN = re.compile(
    r"([\U0001F1E6-\U0001F1FF]{2}|[\U0001F000-\U0001FAFF\u2600-\u27BF]"
    r"[\uFE0F\U0001F3FB-\U0001F3FF]*(?:\u200D[\U0001F000-\U0001FAFF\u2600-\u27BF]"
    r"[\uFE0F\U0001F3FB-\U0001F3FF]*)*)"
)

@lru_cache(maxsize=1)
def color_emoji_font():
    try:
        import os
        from PIL import ImageFont
        path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "seguiemj.ttf")
        return ImageFont.truetype(path, 20)
    except (ImportError, OSError):
        return None

def emoji_picture(symbol, master):
    font = color_emoji_font()
    if font is None:
        return None
    try:
        from PIL import Image, ImageDraw, ImageTk
        left, top, right, bottom = font.getbbox(symbol)
        if right <= left or bottom <= top:
            return None
        image = Image.new("RGBA", (right - left, bottom - top))
        ImageDraw.Draw(image).text((-left, -top), symbol, font=font, embedded_color=True)
        return ImageTk.PhotoImage(image, master=master)
    except (ImportError, OSError, ValueError):
        return None

SERVER_URL = "https://debilkord.onrender.com"
MAX_NICK_LENGTH = 24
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
    nick = nick_entry.get().strip()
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
    canvas = tk.Canvas(messages_wrap, bg="#36393f", highlightthickness=0)
    scrollbar = tk.Scrollbar(messages_wrap, orient="vertical", command=canvas.yview)
    messages_frame = tk.Frame(canvas, bg="#36393f")
    window_id = canvas.create_window((0, 0), window=messages_frame, anchor="nw")
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window_id, width=e.width))
    messages_frame.bind("<Configure>", lambda e: root.after_idle(update_scroll))
    canvas.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)

    def mouse_wheel(event):
        if getattr(event, "delta", 0):
            canvas.yview_scroll(int(-event.delta / 120), "units")
        elif getattr(event, "num", None) == 4:
            canvas.yview_scroll(-3, "units")
        elif getattr(event, "num", None) == 5:
            canvas.yview_scroll(3, "units")
        return "break"

    def bind_wheel(_event=None):
        canvas.bind_all("<MouseWheel>", mouse_wheel)
        canvas.bind_all("<Button-4>", mouse_wheel)
        canvas.bind_all("<Button-5>", mouse_wheel)

    def unbind_wheel(_event=None):
        canvas.unbind_all("<MouseWheel>")
        canvas.unbind_all("<Button-4>")
        canvas.unbind_all("<Button-5>")

    canvas.bind("<Enter>", bind_wheel)
    canvas.bind("<Leave>", unbind_wheel)

    bottom = tk.Frame(chat_area, bg="#202225", padx=10, pady=10)
    bottom.pack(fill="x")
    entry = tk.Entry(bottom, font=("Arial", 13))
    entry.pack(side="left", fill="x", expand=True, ipady=8)

    timestamps = []
    stamp_day = datetime.now().date()

    def update_timestamps():
        nonlocal stamp_day
        stamp_day = datetime.now().date()
        for label, sent in timestamps:
            short = sent.strftime("%H.%M") if sent.date() == stamp_day else sent.strftime("%d.%m.%Yr")
            label.config(text=short)

    def add_message(message):
        row = tk.Frame(messages_frame, bg="#36393f")
        row.pack(fill="x", padx=12, pady=5)
        mine = message.get("nick") == nick
        label_text = f"(ty) :  {message.get('text', '')}" if mine else f"{message.get('nick', 'ktoś')} :  {message.get('text', '')}"
        bubble_color = "#5865f2" if mine else "#40444b"
        # Measure the original label to retain its bubble dimensions.
        measure = tk.Label(row, text=label_text, bg=bubble_color,
                           fg="white", font=("Arial", 12), padx=12, pady=8,
                           wraplength=560, justify="left")
        width, height = measure.winfo_reqwidth(), measure.winfo_reqheight()
        measure.destroy()
        bubble = tk.Frame(row, bg=bubble_color, width=width, height=height)
        bubble.pack(side="right" if mine else "left")

        # Czas serwera jest znacznikiem Unix. Wyświetlamy go w lokalnej strefie.
        try:
            sent = datetime.fromtimestamp(float(message["created"]))
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            sent = None
        if sent is not None:
            today = sent.date() == datetime.now().date()
            clock = sent.strftime("%H.%M")
            date = sent.strftime("%d.%m.%Y")
            short = clock if today else date + "r"
            stamp = tk.Label(row, text=short, bg="#36393f", fg="#92969c",
                             font=("Arial", 9), cursor="arrow")
            stamp.pack(side="right" if mine else "left", anchor="s", padx=5)
            timestamps.append((stamp, sent))

            def show_stamp(_event):
                if sent.date() != datetime.now().date():
                    stamp.config(text=f"{date} [godz. {clock}]")

            def hide_stamp(_event):
                stamp.config(text=clock if sent.date() == datetime.now().date() else date + "r")

            stamp.bind("<Enter>", show_stamp)
            stamp.bind("<Leave>", hide_stamp)
        selectable = tk.Text(bubble, bg=bubble_color, fg="white",
                             font=("Arial", 12), wrap="word", borderwidth=0,
                             highlightthickness=0, padx=12, pady=8,
                             cursor="xterm", exportselection=False)
        emoji_images = []
        image_symbols = {}
        for part in EMOJI_PATTERN.split(label_text):
            if part:
                picture = emoji_picture(part, selectable) if EMOJI_PATTERN.fullmatch(part) else None
                if picture is None:
                    selectable.insert("end", part)
                else:
                    emoji_images.append(picture)
                    name = selectable.image_create("end", image=picture, align="center")
                    image_symbols[name] = part
        selectable.emoji_images = emoji_images
        selectable.configure(state="disabled")
        selectable.place(x=0, y=0, relwidth=1, relheight=1)

        def copy_text(_event=None):
            try:
                pieces = selectable.dump("sel.first", "sel.last", text=True, image=True)
                selected = "".join(value if kind == "text" else image_symbols.get(value, "")
                                   for kind, value, _index in pieces)
            except tk.TclError:
                return "break"
            root.clipboard_clear()
            root.clipboard_append(selected)
            return "break"

        selectable.bind("<Control-c>", copy_text)
        selectable.bind("<Control-a>", lambda event: (
            selectable.tag_add("sel", "1.0", "end-1c"), "break")[1])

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
    follow_bottom = True

    def update_scroll():
        bounds = canvas.bbox("all")
        if bounds:
            canvas.configure(scrollregion=bounds)
            if follow_bottom:
                canvas.yview_moveto(1)

    def drain_events():
        nonlocal follow_bottom
        if datetime.now().date() != stamp_day:
            update_timestamps()
        follow_bottom = canvas.yview()[1] >= 0.98
        added = False
        # Limit each batch so the window remains responsive.
        for _ in range(50):
            try:
                kind, value = events.get_nowait()
            except queue.Empty:
                break
            if kind == "message":
                add_message(value)
                added = True
            elif kind == "users":
                refresh_users(value)
            elif kind == "status":
                status.config(text=value[0], fg=value[1])
        if added:
            root.after_idle(update_scroll)
        if running:
            root.after(100, drain_events)

    def poll():
        global last_id
        while running:
            try:
                request_json("/api/presence", {"nick": nick})
                result = request_json(f"/api/messages?after={last_id}")
                for message in result.get("messages", []):
                    last_id = max(last_id, int(message["id"]))
                    events.put(("message", message))
                people = request_json("/api/users")
                events.put(("users", people.get("users", [])))
                events.put(("status", ("Połączono", "#8ee28e")))
            except Exception:
                events.put(("status", ("Łączenie...", "#ffcc66")))
            time.sleep(POLL_SECONDS)

    root.after(100, drain_events)
    threading.Thread(target=poll, daemon=True).start()
    entry.focus_set()
    return True

def close_app():
    global running
    running = False
    if nick:
        try:
            request_json("/api/offline", {"nick": nick}, timeout=2)
        except Exception:
            pass
    root.destroy()

root = tk.Tk()
root.title("debilkord - login")
root.geometry("460x300")
root.resizable(False, False)
root.configure(bg="#202225")
tk.Label(root, text="wpisz nik", font=("Arial", 18, "bold"),
         fg="white", bg="#202225").pack(pady=(28, 16))
nick_entry = tk.Entry(root, font=("Arial", 14), justify="center")
nick_entry.configure(validate="key", validatecommand=(root.register(lambda proposed: len(proposed) <= 24), "%P"))
nick_entry.pack(ipady=5, padx=35, fill="x")

login_results = queue.Queue()
check_timer = None
checked_nick = None
login_open = True

def enter_account(create=False):
    global login_open
    name = nick_entry.get().strip()
    if not name or len(name) > MAX_NICK_LENGTH or name != checked_nick:
        return
    try:
        if create:
            request_json("/api/accounts", {"nick": name})
        else:
            result = request_json("/api/accounts/check?nick=" + quote(name, safe=""))
            if not result.get("exists"):
                check_changed()
                return
        if show_chat():
            login_open = False
        else:
            check_changed()
    except Exception as e:
        messagebox.showerror("Błąd konta", str(e))
        check_changed()

login_button = tk.Button(root, text="ZALOGUJ", command=enter_account,
                         bg="#5865f2", fg="white", relief="flat", padx=24, pady=7,
                         state="disabled")
login_button.pack(pady=(15, 5))
create_button = tk.Button(root, text="stwórz konto", command=lambda: enter_account(True),
                          bg="#43b581", fg="white", relief="flat", padx=20, pady=7,
                          state="disabled")
create_button.pack(pady=5)
login_status = tk.Label(root, text="", bg="#202225", fg="#b9bbbe")
login_status.pack(pady=4)

def check_changed(*_):
    global check_timer, checked_nick
    checked_nick = None
    login_button.config(state="disabled")
    create_button.config(state="disabled")
    if check_timer is not None:
        root.after_cancel(check_timer)
        check_timer = None
    name = nick_entry.get().strip()
    if not name or len(name) > MAX_NICK_LENGTH:
        login_status.config(text=f"Wpisz nick (1–{MAX_NICK_LENGTH} znaków).")
        return
    login_status.config(text="Sprawdzanie konta...")
    def start_check():
        global check_timer
        check_timer = None
        def worker():
            try:
                exists = request_json("/api/accounts/check?nick=" + quote(name, safe=""))["exists"]
                login_results.put((name, exists))
            except Exception:
                login_results.put((name, None))
        threading.Thread(target=worker, daemon=True).start()
    check_timer = root.after(300, start_check)

def receive_login_results():
    global checked_nick
    if not login_open:
        return
    while True:
        try:
            name, exists = login_results.get_nowait()
        except queue.Empty:
            break
        if name != nick_entry.get().strip():
            continue
        if exists is None:
            checked_nick = None
            login_button.config(state="disabled")
            create_button.config(state="disabled")
            login_status.config(text="Brak połączenia. Zmień nick, aby ponowić.")
        else:
            checked_nick = name
            login_button.config(state="normal" if exists else "disabled")
            create_button.config(state="disabled" if exists else "normal")
            login_status.config(text="Konto istnieje." if exists else "Możesz utworzyć konto.")
    root.after(100, receive_login_results)

nick_entry.bind("<KeyRelease>", check_changed)
nick_entry.bind("<<Paste>>", lambda e: root.after_idle(check_changed))
nick_entry.bind("<Return>", lambda e: login_button.invoke() if login_button["state"] == "normal" else None)
check_changed()
root.after(100, receive_login_results)
root.protocol("WM_DELETE_WINDOW", close_app)
root.mainloop()
