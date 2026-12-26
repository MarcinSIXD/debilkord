import tkinter as tk
from tkinter import messagebox
import threading, urllib.request, urllib.error, json, time
from urllib.parse import quote
import queue
from datetime import datetime

SERVER_URL = "https://debilkord.onrender.com"
MAX_NICK_LENGTH = 24
POLL_SECONDS = 1.5
last_id = 0
nick = ""
running = True
chat_session = 0

def request_json(path, data=None, timeout=15, method=None):
    url = SERVER_URL.rstrip("/") + path
    body = None if data is None else json.dumps(data, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        raw = error.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw).get("error")
        except (json.JSONDecodeError, AttributeError):
            detail = None
        raise RuntimeError(detail or f"Błąd serwera HTTP {error.code}.") from error

def show_chat():
    global nick, last_id, chat_session
    active_group = None
    nick = nick_entry.get().strip()
    if not nick:
        messagebox.showwarning("debilkord", "Wpisz nick.")
        return
    try:
        request_json("/api/health")
    except Exception as e:
        messagebox.showerror("Nie można połączyć", f"Nie udało się połączyć z serwerem.\n\n{e}")
        return

    chat_session += 1
    this_session = chat_session

    root.title("debilkord - gadanie")
    root.geometry("1200x700")
    root.minsize(760, 450)
    for widget in root.winfo_children():
        widget.destroy()

    top = tk.Frame(root, bg="#202225")
    top.pack(fill="x")
    chat_title = tk.Label(top, text="debilkord - gadanie", fg="white", bg="#202225",
                          font=("Arial", 16, "bold"), pady=10)
    chat_title.pack(side="left", padx=12)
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
    groups_button = tk.Button(users_panel, text="grupy", command=lambda: open_groups_window(),
                              bg="#5865f2", fg="white", activebackground="#4752c4",
                              activeforeground="white", relief="flat", pady=8)
    groups_button.pack(side="bottom", fill="x", padx=8, pady=8)
    if nick == "admin":
        tk.Button(users_panel, text="admin", command=lambda: open_admin_window(),
                  bg="#55595f", fg="white", activebackground="#686d73",
                  activeforeground="white", relief="flat", pady=8).pack(
                      side="bottom", fill="x", padx=8, pady=(0, 4))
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

    wheel_remainder = 0.0

    def mouse_wheel(event):
        nonlocal wheel_remainder, follow_bottom
        delta = getattr(event, "delta", 0)
        if delta:
            # Windows often sends 120 per wheel notch; trackpads may send
            # smaller fractional steps, so keep the remainder between events.
            wheel_remainder += -delta / 120 * 3
            units = int(wheel_remainder)
            wheel_remainder -= units
        elif getattr(event, "num", None) == 4:
            units = -3
        elif getattr(event, "num", None) == 5:
            units = 3
        else:
            return
        if units:
            canvas.yview_scroll(units, "units")
            follow_bottom = canvas.yview()[1] >= 0.98
        return "break"

    # Bind globally while the chat is open so the wheel also works when the
    # pointer is over a message, the input, or another child widget.
    root.bind_all("<MouseWheel>", mouse_wheel)
    root.bind_all("<Button-4>", mouse_wheel)
    root.bind_all("<Button-5>", mouse_wheel)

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
        selectable.insert("1.0", label_text)
        selectable.configure(state="disabled")
        selectable.place(x=0, y=0, relwidth=1, relheight=1)

        def copy_text(_event=None):
            try:
                selected = selectable.get("sel.first", "sel.last")
            except tk.TclError:
                return "break"
            root.clipboard_clear()
            root.clipboard_append(selected)
            return "break"

        selectable.bind("<Control-c>", copy_text)
        selectable.bind("<Control-a>", lambda event: (
            selectable.tag_add("sel", "1.0", "end-1c"), "break")[1])

    def refresh_users(users):
        users = [user for user in users if user.get("nick") != "admin"]
        if active_group is not None:
            allowed = set(active_group.get("members", []))
            users = [user for user in users if user.get("nick") in allowed]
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

    def open_groups_window():
        groups_window = tk.Toplevel(root)
        groups_window.title("debilkord - grupy")
        groups_window.geometry("420x720")
        groups_window.minsize(360, 330)
        groups_window.configure(bg="#202225")
        groups_window.transient(root)
        groups_window.grab_set()
        tk.Label(groups_window, text="GRUPY", bg="#202225", fg="white",
                 font=("Arial", 15, "bold"), pady=12).pack(fill="x")
        list_wrap = tk.Frame(groups_window, bg="#36393f", padx=8, pady=8)
        list_wrap.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        list_canvas = tk.Canvas(list_wrap, bg="#36393f", highlightthickness=0)
        list_scrollbar = tk.Scrollbar(list_wrap, orient="vertical", command=list_canvas.yview)
        groups_content = tk.Frame(list_canvas, bg="#36393f")
        content_window = list_canvas.create_window((0, 0), window=groups_content, anchor="nw")
        groups_content.bind("<Configure>", lambda _event: list_canvas.configure(scrollregion=list_canvas.bbox("all")))
        list_canvas.bind("<Configure>", lambda event: list_canvas.itemconfigure(content_window, width=event.width))
        list_canvas.configure(yscrollcommand=list_scrollbar.set)
        list_scrollbar.pack(side="right", fill="y")
        list_canvas.pack(side="left", fill="both", expand=True)
        group_rows = []
        selected_group_id = None
        group_buttons = {}

        def refresh_groups(select_id=None):
            nonlocal group_rows, selected_group_id
            try:
                result = request_json("/api/groups")
            except Exception as e:
                messagebox.showerror("Błąd", str(e), parent=groups_window)
                return
            group_rows = result.get("groups", [])
            for widget in groups_content.winfo_children():
                widget.destroy()
            group_buttons.clear()
            if select_id is not None:
                selected_group_id = select_id
            elif selected_group_id not in {group.get("id") for group in group_rows}:
                selected_group_id = None
            for group in group_rows:
                row = tk.Frame(groups_content, bg="#36393f")
                row.pack(fill="x", pady=2)
                group_id = group.get("id")
                name_button = tk.Button(row, text=group.get("name", ""), anchor="w",
                                        bg="#5865f2" if group_id == selected_group_id else "#36393f",
                                        fg="white", activebackground="#5865f2", activeforeground="white",
                                        relief="flat", font=("Arial", 11), padx=8, pady=5,
                                        command=lambda value=group_id: select_group(value))
                name_button.pack(side="left", fill="x", expand=True)
                group_buttons[group_id] = name_button
                if nick == "admin":
                    tk.Button(row, text="usuń", command=lambda value=group_id: delete_selected_group(value),
                              bg="#36393f", fg="#ff5555", activebackground="#40444b",
                              activeforeground="#ff7777", relief="flat", font=("Arial", 10, "bold"),
                              padx=8, pady=5).pack(side="right")
            if not group_rows:
                tk.Label(groups_content, text="Nie ma jeszcze żadnych grup.",
                         bg="#36393f", fg="#b9bbbe", font=("Arial", 10)).pack(anchor="w", padx=8, pady=8)

        def select_group(group_id):
            nonlocal selected_group_id
            selected_group_id = group_id
            for item_id, button in group_buttons.items():
                button.config(bg="#5865f2" if item_id == selected_group_id else "#36393f")

        def delete_selected_group(group_id):
            nonlocal active_group
            try:
                request_json(f"/api/groups/{group_id}", {"nick": nick}, method="DELETE")
            except Exception as e:
                messagebox.showerror("Nie można usunąć grupy", str(e), parent=groups_window)
                return
            if active_group is not None and active_group.get("id") == group_id:
                switch_to_public()
            refresh_groups()

        def join_selected():
            global last_id
            nonlocal active_group
            if selected_group_id is None:
                messagebox.showinfo("debilkord - grupy", "Najpierw wybierz grupę.", parent=groups_window)
                return
            group = next((item for item in group_rows if item.get("id") == selected_group_id), None)
            if group is None:
                return
            try:
                request_json(f"/api/groups/{group['id']}/join", {"nick": nick})
            except Exception as e:
                messagebox.showerror("Nie można dołączyć", str(e), parent=groups_window)
                return
            active_group = group
            title = f"debilkord - gadanie - {group['name']}"
            root.title(title)
            chat_title.config(text=title)
            for widget in messages_frame.winfo_children():
                widget.destroy()
            timestamps.clear()
            last_id = 0
            follow_to_bottom()
            groups_window.destroy()

        def create_group_window():
            create_window = tk.Toplevel(groups_window)
            create_window.title("debilkord - tworzenie grupy")
            create_window.geometry("440x560")
            create_window.minsize(380, 440)
            create_window.configure(bg="#202225")
            create_window.transient(groups_window)
            create_window.grab_set()
            inner = tk.Frame(create_window, bg="#202225", padx=16, pady=12)
            inner.pack(fill="both", expand=True)
            tk.Label(inner, text="Nazwa grupy", bg="#202225", fg="white",
                     font=("Arial", 12, "bold")).pack(anchor="w", pady=(0, 5))
            group_name = tk.Entry(inner, font=("Arial", 12))
            group_name.configure(validate="key", validatecommand=(root.register(lambda value: len(value) <= 14), "%P"))
            group_name.pack(fill="x", ipady=5, pady=(0, 12))
            tk.Label(inner, text="Dodaj osoby", bg="#202225", fg="white",
                     font=("Arial", 12, "bold")).pack(anchor="w", pady=(0, 5))
            people_list = tk.Listbox(inner, selectmode="multiple", bg="#36393f", fg="white",
                                     selectbackground="#5865f2", selectforeground="white",
                                     highlightthickness=0, borderwidth=0, font=("Arial", 11), exportselection=False)
            people_list.pack(fill="both", expand=True, pady=(0, 12))
            try:
                people = request_json("/api/users").get("users", [])
            except Exception as e:
                people = []
                messagebox.showerror("Błąd", str(e), parent=create_window)
            people.sort(key=lambda person: person.get("nick", "").lower())
            for person in people:
                people_list.insert(tk.END, person.get("nick", ""))
                if person.get("nick") == nick:
                    people_list.selection_set(people_list.size() - 1)

            def create_group():
                name = group_name.get().strip()
                if not name:
                    messagebox.showwarning("debilkord - tworzenie grupy", "Wpisz nazwę grupy.", parent=create_window)
                    return
                members = [people_list.get(index) for index in people_list.curselection()]
                try:
                    created = request_json("/api/groups", {"name": name, "nick": nick, "members": members})
                except Exception as e:
                    messagebox.showerror("Nie można utworzyć grupy", str(e), parent=create_window)
                    return
                create_window.destroy()
                groups_window.grab_set()
                refresh_groups(created.get("id"))

            def cancel_create():
                create_window.destroy()
                groups_window.grab_set()

            actions = tk.Frame(inner, bg="#202225")
            actions.pack(fill="x")
            tk.Button(actions, text="Stwórz", command=create_group, bg="#5865f2", fg="white",
                      activebackground="#4752c4", relief="flat", padx=18, pady=7).pack(side="left", expand=True, fill="x", padx=(0, 5))
            tk.Button(actions, text="Anuluj", command=cancel_create, bg="#40444b", fg="white",
                      activebackground="#55595f", relief="flat", padx=18, pady=7).pack(side="left", expand=True, fill="x", padx=(5, 0))
            create_window.protocol("WM_DELETE_WINDOW", cancel_create)

        tk.Button(groups_window, text="Stwórz grupę", command=create_group_window,
                  bg="#5865f2", fg="white", activebackground="#4752c4",
                  relief="flat", pady=8).pack(fill="x", padx=12, pady=(0, 5))
        tk.Button(groups_window, text="Dołącz do grupy", command=join_selected,
                  bg="#40444b", fg="white", activebackground="#55595f",
                  relief="flat", pady=8).pack(fill="x", padx=12, pady=5)
        tk.Button(groups_window, text="Wyjdź z grupy", command=lambda: (switch_to_public(), groups_window.destroy()),
                  state="normal" if active_group is not None else "disabled",
                  bg="#40444b", fg="white", activebackground="#55595f",
                  relief="flat", pady=8).pack(fill="x", padx=12, pady=5)
        tk.Button(groups_window, text="Anuluj", command=groups_window.destroy,
                  bg="#40444b", fg="white", activebackground="#55595f",
                  relief="flat", pady=8).pack(fill="x", padx=12, pady=(5, 12))
        refresh_groups()

    def open_admin_window():
        admin_window = tk.Toplevel(root)
        admin_window.title("admin")
        admin_window.geometry("1200x700")
        admin_window.minsize(760, 450)
        admin_window.configure(bg="#36393f")
        admin_window.transient(root)
        admin_window.grab_set()
        header = tk.Frame(admin_window, bg="#202225")
        header.pack(fill="x")
        tk.Label(header, text="admin", fg="white", bg="#202225",
                 font=("Arial", 16, "bold"), pady=10).pack(side="left", padx=12)
        body = tk.Frame(admin_window, bg="#36393f", padx=18, pady=16)
        body.pack(fill="both", expand=True)
        tk.Label(body, text="UŻYTKOWNICY", bg="#36393f", fg="#b9bbbe",
                 font=("Arial", 10, "bold")).pack(anchor="w", pady=(0, 8))
        list_wrap = tk.Frame(body, bg="#2f3136", padx=8, pady=8, height=360)
        list_wrap.pack(fill="x", expand=False)
        list_wrap.pack_propagate(False)
        list_canvas = tk.Canvas(list_wrap, bg="#2f3136", highlightthickness=0)
        list_scrollbar = tk.Scrollbar(list_wrap, orient="vertical", command=list_canvas.yview)
        rows_frame = tk.Frame(list_canvas, bg="#2f3136")
        window_id = list_canvas.create_window((0, 0), window=rows_frame, anchor="nw")
        rows_frame.bind("<Configure>", lambda _event: list_canvas.configure(scrollregion=list_canvas.bbox("all")))
        list_canvas.bind("<Configure>", lambda event: list_canvas.itemconfigure(window_id, width=event.width))
        list_canvas.configure(yscrollcommand=list_scrollbar.set)
        list_scrollbar.pack(side="right", fill="y")
        list_canvas.pack(side="left", fill="both", expand=True)

        def refresh_admin_users():
            try:
                users = request_json("/api/admin/users?nick=admin").get("users", [])
            except Exception as e:
                messagebox.showerror("Błąd", str(e), parent=admin_window)
                return
            for widget in rows_frame.winfo_children():
                widget.destroy()
            if not users:
                tk.Label(rows_frame, text="Brak użytkowników.", bg="#2f3136", fg="#b9bbbe",
                         font=("Arial", 11)).pack(anchor="w", padx=8, pady=8)
                return
            for username in users:
                row = tk.Frame(rows_frame, bg="#2f3136")
                row.pack(fill="x", pady=2)
                tk.Label(row, text=username, bg="#2f3136", fg="white",
                         font=("Arial", 12), anchor="w").pack(side="left", fill="x", expand=True, padx=8, pady=5)
                tk.Button(row, text="USUŃ", command=lambda target=username: remove_user(target),
                          bg="#2f3136", fg="#ff5555", activebackground="#40444b",
                          activeforeground="#ff7777", relief="flat", font=("Arial", 10, "bold"),
                          padx=10, pady=5).pack(side="right")

        def remove_user(username):
            try:
                request_json(f"/api/admin/users/{quote(username, safe='')}", {"nick": nick}, method="DELETE")
            except Exception as e:
                messagebox.showerror("Nie można usunąć użytkownika", str(e), parent=admin_window)
                return
            refresh_admin_users()

        refresh_admin_users()

        actions = tk.Frame(body, bg="#36393f")
        actions.pack(fill="x", pady=(12, 0))

        def reset_server():
            confirmed = messagebox.askyesno(
                "WYCZYŚĆ I ZRESETUJ SERWER",
                "To usunie wszystkie konta (także admina), wiadomości, grupy i obecność. Kontynuować?",
                parent=admin_window
            )
            if not confirmed:
                return
            try:
                request_json("/api/admin/reset", {"nick": nick})
            except Exception as e:
                messagebox.showerror("Nie można zresetować serwera", str(e), parent=admin_window)

        def open_message_window():
            message_window = tk.Toplevel(admin_window)
            message_window.title("wiadomość")
            message_window.geometry("470x570")
            message_window.minsize(410, 470)
            message_window.configure(bg="#202225")
            message_window.transient(admin_window)
            message_window.grab_set()
            inner = tk.Frame(message_window, bg="#202225", padx=16, pady=12)
            inner.pack(fill="both", expand=True)
            tk.Label(inner, text="nazwa okna wiadomości", bg="#202225", fg="white",
                     font=("Arial", 11, "bold")).pack(anchor="w", pady=(0, 5))
            title_entry = tk.Entry(inner, font=("Arial", 12))
            title_entry.pack(fill="x", ipady=5, pady=(0, 12))
            tk.Label(inner, text="wiadomość", bg="#202225", fg="white",
                     font=("Arial", 11, "bold")).pack(anchor="w", pady=(0, 5))
            body_text = tk.Text(inner, height=6, wrap="word", bg="#36393f", fg="white",
                                borderwidth=0, highlightthickness=0, font=("Arial", 11), padx=8, pady=8)
            body_text.pack(fill="x", pady=(0, 12))
            tk.Label(inner, text="Odbiorcy", bg="#202225", fg="#b9bbbe",
                     font=("Arial", 10, "bold")).pack(anchor="w", pady=(0, 5))
            recipients = tk.Listbox(inner, selectmode="multiple", bg="#36393f", fg="white",
                                    selectbackground="#5865f2", selectforeground="white",
                                    highlightthickness=0, borderwidth=0, font=("Arial", 11),
                                    exportselection=False)
            recipients.pack(fill="both", expand=True, pady=(0, 12))
            try:
                users = request_json("/api/admin/users?nick=admin").get("users", [])
            except Exception as e:
                users = []
                messagebox.showerror("Błąd", str(e), parent=message_window)
            for username in users:
                recipients.insert(tk.END, username)

            def send_message():
                title = title_entry.get().strip()
                content = body_text.get("1.0", "end-1c").strip()
                selected = [recipients.get(index) for index in recipients.curselection()]
                if not title or not content:
                    messagebox.showwarning("wiadomość", "Wpisz nazwę okna i treść wiadomości.", parent=message_window)
                    return
                if not selected:
                    messagebox.showwarning("wiadomość", "Zaznacz przynajmniej jednego odbiorcę.", parent=message_window)
                    return
                try:
                    result = request_json("/api/admin/message", {
                        "nick": nick, "title": title, "message": content, "users": selected
                    })
                except Exception as e:
                    messagebox.showerror("Nie można wysłać wiadomości", str(e), parent=message_window)
                    return
                message_window.destroy()
                messagebox.showinfo("wiadomość", f"Wysłano do {result.get('sent', 0)} użytkowników.", parent=admin_window)

            buttons = tk.Frame(inner, bg="#202225")
            buttons.pack(fill="x")
            tk.Button(buttons, text="Anuluj", command=message_window.destroy,
                      bg="#40444b", fg="white", activebackground="#55595f",
                      relief="flat", padx=18, pady=7).pack(side="left", expand=True, fill="x", padx=(0, 5))
            tk.Button(buttons, text="WYŚLIJ", command=send_message,
                      bg="#5865f2", fg="white", activebackground="#4752c4",
                      relief="flat", padx=18, pady=7).pack(side="left", expand=True, fill="x", padx=(5, 0))

        tk.Button(actions, text="WIADOMOŚĆ", command=open_message_window,
                  bg="#5865f2", fg="white", activebackground="#4752c4",
                  relief="flat", pady=8).pack(side="left", fill="x", expand=True, padx=(0, 5))
        tk.Button(actions, text="WYCZYŚĆ I ZRESETUJ SERWER", command=reset_server,
                  bg="#8f3232", fg="white", activebackground="#a43b3b",
                  relief="flat", pady=8).pack(side="left", fill="x", expand=True, padx=(5, 0))

    def forced_logout(message):
        error_window = tk.Toplevel(root)
        error_window.title("ERROR")
        error_window.geometry("370x180")
        error_window.resizable(False, False)
        error_window.configure(bg="#202225")
        error_window.transient(root)
        error_window.grab_set()
        tk.Label(error_window, text="ERROR", bg="#202225", fg="#ff5555",
                 font=("Arial", 16, "bold")).pack(pady=(22, 10))
        tk.Label(error_window, text=message, bg="#202225", fg="white",
                 font=("Arial", 11), wraplength=330).pack(padx=16, pady=(0, 14))
        tk.Button(error_window, text="Wyloguj", command=lambda: return_to_login(),
                  bg="#5865f2", fg="white", activebackground="#4752c4",
                  relief="flat", padx=22, pady=7).pack()
        error_window.protocol("WM_DELETE_WINDOW", lambda: return_to_login())

    def show_admin_message(notice):
        message_window = tk.Toplevel(root)
        message_window.title(notice.get("title", "wiadomość"))
        message_window.geometry("480x300")
        message_window.minsize(360, 220)
        message_window.configure(bg="#202225")
        message_window.transient(root)
        message_window.grab_set()
        tk.Label(message_window, text=notice.get("title", "wiadomość"), bg="#202225", fg="white",
                 font=("Arial", 14, "bold"), wraplength=440).pack(fill="x", padx=16, pady=(18, 10))
        content = tk.Text(message_window, wrap="word", bg="#36393f", fg="white",
                          borderwidth=0, highlightthickness=0, font=("Arial", 11), padx=10, pady=10)
        content.insert("1.0", notice.get("message", ""))
        content.configure(state="disabled")
        content.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        tk.Button(message_window, text="OK", command=message_window.destroy,
                  bg="#5865f2", fg="white", activebackground="#4752c4",
                  relief="flat", padx=22, pady=7).pack(pady=(0, 12))
        message_window.protocol("WM_DELETE_WINDOW", message_window.destroy)

    def follow_to_bottom():
        nonlocal follow_bottom
        follow_bottom = True
        canvas.yview_moveto(1)
        root.after_idle(update_scroll)

    def switch_to_public():
        global last_id
        nonlocal active_group
        active_group = None
        last_id = 0
        root.title("debilkord - gadanie")
        chat_title.config(text="debilkord - gadanie")
        for widget in messages_frame.winfo_children():
            widget.destroy()
        timestamps.clear()
        follow_to_bottom()

    def send(event=None):
        text = entry.get().strip()
        if not text:
            return "break"
        if len(text) > 1000:
            messagebox.showwarning("debilkord", "Wiadomość może mieć maksymalnie 1000 znaków.")
            return "break"
        try:
            payload = {"nick": nick, "text": text}
            if active_group is not None:
                payload["group_id"] = active_group["id"]
            request_json("/api/messages", payload)
            entry.delete(0, tk.END)
        except Exception as e:
            status.config(text="Brak połączenia", fg="#ff7777")
            messagebox.showerror("Błąd wysyłania", str(e))
        return "break"

    entry.bind("<Return>", send)

    events = queue.Queue()
    follow_bottom = True

    def update_scroll():
        bounds = canvas.bbox("all")
        if bounds:
            canvas.configure(scrollregion=bounds)
            if follow_bottom:
                canvas.yview_moveto(1)

    def scroll_from_bar(*args):
        nonlocal follow_bottom
        canvas.yview(*args)
        follow_bottom = canvas.yview()[1] >= 0.98

    scrollbar.configure(command=scroll_from_bar)

    def drain_events():
        nonlocal follow_bottom
        if this_session != chat_session:
            return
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
                channel_id, message = value
                current_id = active_group.get("id") if active_group is not None else None
                if channel_id == current_id:
                    add_message(message)
                    added = True
            elif kind == "users":
                channel_id, users = value
                current_id = active_group.get("id") if active_group is not None else None
                if channel_id == current_id:
                    refresh_users(users)
            elif kind == "group_deleted":
                current_id = active_group.get("id") if active_group is not None else None
                if current_id == value:
                    switch_to_public()
            elif kind == "account_deleted":
                forced_logout("Errno 1 - konto jest usunięte")
            elif kind == "admin_message":
                show_admin_message(value)
            elif kind == "status":
                status.config(text=value[0], fg=value[1])
        if added:
            root.after_idle(update_scroll)
        if running and this_session == chat_session:
            root.after(100, drain_events)

    def poll():
        global last_id
        while running and this_session == chat_session:
            try:
                session = request_json("/api/session?nick=" + quote(nick, safe=""))
                if not session.get("exists"):
                    events.put(("account_deleted", None))
                    break
                admin_message = session.get("admin_message")
                if admin_message:
                    events.put(("admin_message", admin_message))
                request_json("/api/presence", {"nick": nick})
                current_group = active_group
                if current_group is not None:
                    available = request_json("/api/groups").get("groups", [])
                    if not any(group.get("id") == current_group.get("id") for group in available):
                        events.put(("group_deleted", current_group.get("id")))
                        current_group = None
                channel_id = current_group.get("id") if current_group is not None else None
                path = f"/api/messages?after={last_id}&nick={quote(nick, safe='')}"
                if channel_id is not None:
                    path += f"&group_id={channel_id}"
                result = request_json(path)
                if current_group is active_group:
                    for message in result.get("messages", []):
                        last_id = max(last_id, int(message["id"]))
                        events.put(("message", (channel_id, message)))
                people = request_json("/api/users")
                if current_group is active_group and current_group is not None:
                    members = set(current_group.get("members", []))
                    people["users"] = [person for person in people.get("users", []) if person.get("nick") in members]
                if current_group is active_group:
                    events.put(("users", (channel_id, people.get("users", []))))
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

def return_to_login():
    global nick, last_id, login_open, nick_entry, login_button, create_button
    global login_status, checked_nick, check_timer, chat_session
    if nick:
        try:
            request_json("/api/offline", {"nick": nick}, timeout=2)
        except Exception:
            pass
    nick = ""
    last_id = 0
    chat_session += 1
    login_open = True
    checked_nick = None
    if check_timer is not None:
        try:
            root.after_cancel(check_timer)
        except tk.TclError:
            pass
        check_timer = None
    while True:
        try:
            login_results.get_nowait()
        except queue.Empty:
            break
    root.unbind_all("<MouseWheel>")
    root.unbind_all("<Button-4>")
    root.unbind_all("<Button-5>")
    for widget in root.winfo_children():
        widget.destroy()
    root.title("debilkord - login")
    root.geometry("460x300")
    root.resizable(False, False)
    root.configure(bg="#202225")
    tk.Label(root, text="wpisz nik", font=("Arial", 18, "bold"),
             fg="white", bg="#202225").pack(pady=(28, 16))
    nick_entry = tk.Entry(root, font=("Arial", 14), justify="center")
    nick_entry.configure(validate="key", validatecommand=(root.register(lambda proposed: len(proposed) <= MAX_NICK_LENGTH), "%P"))
    nick_entry.pack(ipady=5, padx=35, fill="x")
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
    nick_entry.bind("<KeyRelease>", check_changed)
    nick_entry.bind("<<Paste>>", lambda e: root.after_idle(check_changed))
    nick_entry.bind("<Return>", lambda e: login_button.invoke() if login_button["state"] == "normal" else None)
    check_changed()
    root.after(100, receive_login_results)

nick_entry.bind("<KeyRelease>", check_changed)
nick_entry.bind("<<Paste>>", lambda e: root.after_idle(check_changed))
nick_entry.bind("<Return>", lambda e: login_button.invoke() if login_button["state"] == "normal" else None)
check_changed()
root.after(100, receive_login_results)
root.protocol("WM_DELETE_WINDOW", close_app)
root.mainloop()
