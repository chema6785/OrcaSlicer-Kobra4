#!/usr/bin/env python3
"""Kobra 4 Server: a window for the server mode, so nobody needs a command line.

It finds OrcaSlicer and the Anycubic token by itself, starts and stops the server, shows the address and a QR code to
open on the phone, checks the printer and its ACE slots, and can keep running next to the clock and start with Windows.
Built into Kobra4Server.exe by .github/workflows/kobra4_server_exe.yml.
"""

from __future__ import annotations

import json
import os
import queue
import secrets
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import anycubic_cloud as ac  # noqa: E402
import autodetect as ad  # noqa: E402
import k4server  # noqa: E402
import live_video  # noqa: E402
import local_camera  # noqa: E402

try:  # optional: QR code and tray icon (bundled in the .exe)
    import qrcode
    from PIL import Image, ImageDraw, ImageTk
except ImportError:
    qrcode = None
try:
    import pystray
except ImportError:
    pystray = None

CONFIG_PATH = os.path.join(ad.config_dir(), "config.json")
ACCENT = "#2563eb"


def load_settings() -> dict:
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    cfg.setdefault("recipes", ad.DEFAULT_RECIPES)
    cfg.setdefault("web", {})
    cfg["web"].setdefault("port", 8765)
    if not cfg["web"].get("password"):
        cfg["web"]["password"] = f"{secrets.randbelow(10**6):06d}"
    cfg.setdefault("watch", {"folder": "", "mode": "upload"})
    cfg.setdefault("auto_leveling", False)
    cfg.setdefault("start_on_open", True)
    return cfg


def save_settings(cfg: dict):
    os.makedirs(ad.config_dir(), exist_ok=True)
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    os.replace(tmp, CONFIG_PATH)


def tray_image():
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 4, 60, 60), 12, fill=ACCENT)
    d.rectangle((18, 18, 46, 30), fill="white")
    d.rectangle((14, 34, 50, 48), fill="white")
    return img


class App:
    def __init__(self, root: tk.Tk, minimized: bool):
        self.root = root
        self.cfg = load_settings()
        self.server = None
        self.stop_watch = None
        self.log_queue: queue.Queue = queue.Queue()
        self.tray = None
        self.qr_photo = None
        k4server.LOG_HOOKS.append(self.log_queue.put)

        root.title(f"Kobra 4 Server v{k4server.VERSION}")
        root.minsize(560, 640)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.build()
        self.detect(initial=True)
        self.root.after(200, self.drain_log)
        if self.cfg.get("start_on_open") and self.cfg.get("anycubic_token") and self.cfg.get("orca_path"):
            self.root.after(300, self.start)
        if minimized and pystray:
            self.root.after(500, self.hide_to_tray)

    # ---- Layout ----

    def build(self):
        pad = {"padx": 10, "pady": 4}
        top = ttk.Frame(self.root)
        top.pack(fill="x", **pad)
        self.status = tk.Label(top, text="● Detenido", fg="#b91c1c", font=("Segoe UI", 13, "bold"))
        self.status.pack(side="left")
        self.toggle_btn = ttk.Button(top, text="Iniciar", command=self.toggle)
        self.toggle_btn.pack(side="right")
        ttk.Button(top, text="Comprobar impresora", command=self.check).pack(side="right", padx=6)

        conn = ttk.LabelFrame(self.root, text="Conexión")
        conn.pack(fill="x", **pad)
        self.token_lbl = ttk.Label(conn, text="")
        self.token_lbl.grid(row=0, column=0, sticky="w", padx=6, pady=3)
        ttk.Button(conn, text="Leer del fork", command=self.detect).grid(row=0, column=1, padx=3)
        ttk.Button(conn, text="Pegar token…", command=self.paste_token).grid(row=0, column=2, padx=3)
        self.orca_lbl = ttk.Label(conn, text="")
        self.orca_lbl.grid(row=1, column=0, sticky="w", padx=6, pady=3)
        ttk.Button(conn, text="Cambiar…", command=self.pick_orca).grid(row=1, column=1, padx=3)
        conn.columnconfigure(0, weight=1)

        phone = ttk.LabelFrame(self.root, text="Móvil")
        phone.pack(fill="x", **pad)
        left = ttk.Frame(phone)
        left.pack(side="left", fill="both", expand=True, padx=6, pady=4)
        ttk.Label(left, text="Abre en el móvil (mismo wifi):").pack(anchor="w")
        self.url_lbl = tk.Label(left, text="", fg=ACCENT, cursor="hand2", font=("Segoe UI", 12, "underline"))
        self.url_lbl.pack(anchor="w", pady=2)
        self.url_lbl.bind("<Button-1>", lambda e: webbrowser.open(self.url()))
        row = ttk.Frame(left)
        row.pack(anchor="w", pady=2)
        ttk.Label(row, text="Contraseña:").pack(side="left")
        self.pw_var = tk.StringVar(value=self.cfg["web"]["password"])
        ttk.Entry(row, textvariable=self.pw_var, width=16).pack(side="left", padx=4)
        ttk.Label(left, text="(la pide la página del móvil la primera vez)", foreground="#666").pack(anchor="w")
        self.ts_var = tk.BooleanVar(value=bool(self.cfg.get("tailscale")))
        ttk.Checkbutton(left, text="Acceso desde fuera de casa (Tailscale, HTTPS)", variable=self.ts_var,
                        command=self.toggle_tailscale).pack(anchor="w", pady=(6, 0))
        self.ts_lbl = tk.Label(left, text="", fg=ACCENT, cursor="hand2")
        self.ts_lbl.pack(anchor="w")
        self.ts_lbl.bind("<Button-1>", lambda e: self.ts_url and webbrowser.open(self.ts_url))
        self.ts_url = ""
        ttk.Button(left, text="Copiar enlace", command=self.copy_url).pack(anchor="w", pady=4)
        self.qr_lbl = ttk.Label(phone)
        self.qr_lbl.pack(side="right", padx=6, pady=4)

        opts = ttk.LabelFrame(self.root, text="Opciones")
        opts.pack(fill="x", **pad)
        self.level_var = tk.BooleanVar(value=bool(self.cfg.get("auto_leveling")))
        ttk.Checkbutton(opts, text="Nivelar la cama antes de cada impresión", variable=self.level_var,
                        command=self.save).grid(row=0, column=0, columnspan=3, sticky="w", padx=6)
        self.watch_var = tk.BooleanVar(value=bool(self.cfg["watch"].get("folder")))
        ttk.Checkbutton(opts, text="Vigilar una carpeta (p. ej. de Google Drive):", variable=self.watch_var,
                        command=self.save).grid(row=1, column=0, sticky="w", padx=6)
        self.folder_lbl = ttk.Label(opts, text=self.cfg["watch"].get("folder_choice") or self.cfg["watch"].get("folder") or "—",
                                    foreground="#444")
        self.folder_lbl.grid(row=1, column=1, sticky="w")
        ttk.Button(opts, text="Elegir…", command=self.pick_folder).grid(row=1, column=2, padx=3)
        self.mode_var = tk.StringVar(value=self.cfg["watch"].get("mode", "upload"))
        mrow = ttk.Frame(opts)
        mrow.grid(row=2, column=0, columnspan=3, sticky="w", padx=24)
        ttk.Radiobutton(mrow, text="Solo subir a la nube", value="upload", variable=self.mode_var,
                        command=self.save).pack(side="left")
        ttk.Radiobutton(mrow, text="Imprimir directamente", value="print", variable=self.mode_var,
                        command=self.save).pack(side="left", padx=8)
        self.ntfy_var = tk.StringVar(value=self.cfg.get("ntfy_topic", ""))
        nrow = ttk.Frame(opts)
        nrow.grid(row=3, column=0, columnspan=3, sticky="w", padx=6, pady=2)
        ttk.Label(nrow, text="Avisos en el móvil (tema de ntfy, opcional):").pack(side="left")
        ttk.Entry(nrow, textvariable=self.ntfy_var, width=22).pack(side="left", padx=4)
        self.auto_var = tk.BooleanVar(value=ad.get_autostart())
        ttk.Checkbutton(opts, text="Arrancar con Windows (junto al reloj)", variable=self.auto_var,
                        command=self.toggle_autostart).grid(row=4, column=0, columnspan=3, sticky="w", padx=6)
        self.open_var = tk.BooleanVar(value=bool(self.cfg.get("start_on_open")))
        ttk.Checkbutton(opts, text="Iniciar el servidor al abrir el programa", variable=self.open_var,
                        command=self.save).grid(row=5, column=0, columnspan=3, sticky="w", padx=6)
        self.fail_var = tk.BooleanVar(value=bool(self.cfg.get("fail_watch")))
        ttk.Checkbutton(opts, text="Vigilar fallos con la cámara (experimental: foto cada 90 s, aviso con «Pausar» / «Ignorar»)",
                        variable=self.fail_var, command=self.save).grid(row=6, column=0, columnspan=3, sticky="w", padx=6)
        self.autopause_var = tk.BooleanVar(value=bool(self.cfg.get("fail_autopause")))
        ttk.Checkbutton(opts, text="Pausar sola si ve un fallo (nunca la detiene)", variable=self.autopause_var,
                        command=self.save).grid(row=7, column=0, columnspan=3, sticky="w", padx=24)
        self.layer_var = tk.BooleanVar(value=bool(self.cfg.get("first_layer_photo", True)))
        ttk.Checkbutton(opts, text="Avisar con una foto al terminar la primera capa", variable=self.layer_var,
                        command=self.save).grid(row=8, column=0, columnspan=3, sticky="w", padx=6)
        ttk.Button(opts, text="Spoolman, Home Assistant y Thingiverse…", command=self.ha_options).grid(
            row=9, column=0, columnspan=2, sticky="w", padx=6, pady=4)
        ttk.Button(opts, text="Cámara local…", command=self.local_camera_options).grid(row=9, column=2, padx=3)
        opts.columnconfigure(1, weight=1)

        ttk.Label(self.root, text=f"Kobra 4 Server v{k4server.VERSION} · creado por {k4server.CREATOR}",
                  foreground="#666").pack(side="bottom", pady=(0, 6))
        logf = ttk.LabelFrame(self.root, text="Actividad")
        logf.pack(fill="both", expand=True, **pad)
        self.log_txt = tk.Text(logf, height=10, state="disabled", wrap="word", font=("Consolas", 9))
        sb = ttk.Scrollbar(logf, command=self.log_txt.yview)
        self.log_txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.log_txt.pack(fill="both", expand=True)
        self.refresh_url()

    # ---- Helpers ----

    def url(self) -> str:
        return f"http://{ad.local_ip()}:{self.cfg['web']['port']}"

    def phone_url(self) -> str:
        """The address for the QR code: the Tailscale one when on, since it works at home and away."""
        return self.ts_url or self.url()

    def refresh_url(self):
        url = self.phone_url()
        if getattr(self, "jobs", None):
            self.jobs.cfg["public_url"] = url  # the notifications' buttons open the page (and camera) here
        self.url_lbl.configure(text=url)
        if qrcode:
            qr = qrcode.make(url, box_size=4, border=2)
            img = (qr.get_image() if hasattr(qr, "get_image") else qr._img).convert("RGB").resize((150, 150), Image.NEAREST)
            self.qr_photo = ImageTk.PhotoImage(img)
            self.qr_lbl.configure(image=self.qr_photo)

    def write_log(self, line: str):
        self.log_txt.configure(state="normal")
        self.log_txt.insert("end", line + "\n")
        self.log_txt.see("end")
        self.log_txt.configure(state="disabled")

    def drain_log(self):
        try:
            while True:
                self.write_log(self.log_queue.get_nowait())
        except queue.Empty:
            pass
        self.root.after(300, self.drain_log)

    def save(self):
        self.cfg["web"]["password"] = self.pw_var.get().strip()
        self.cfg["auto_leveling"] = self.level_var.get()
        self.cfg["watch"]["mode"] = self.mode_var.get()
        self.cfg["watch"]["folder"] = self.cfg["watch"].get("folder_choice", "") if self.watch_var.get() else ""
        self.cfg["ntfy_topic"] = self.ntfy_var.get().strip()
        self.cfg["start_on_open"] = self.open_var.get()
        self.cfg["fail_watch"] = self.fail_var.get()
        self.cfg["fail_autopause"] = self.autopause_var.get()
        self.cfg["first_layer_photo"] = self.layer_var.get()
        if getattr(self, "jobs", None):  # the running server reads these every time
            self.jobs.cfg["fail_watch"] = self.cfg["fail_watch"]
            self.jobs.cfg["fail_autopause"] = self.cfg["fail_autopause"]
            self.jobs.cfg["first_layer_photo"] = self.cfg["first_layer_photo"]
        save_settings(self.cfg)

    def update_labels(self):
        token = self.cfg.get("anycubic_token")
        self.token_lbl.configure(text="Cuenta de Anycubic: " + ("conectada ✔" if token else "falta el token ✖"))
        orca = self.cfg.get("orca_path")
        self.orca_lbl.configure(text="OrcaSlicer: " + (orca if orca else "no encontrado ✖"))

    # ---- Actions ----

    def detect(self, initial=False):
        if not self.cfg.get("orca_path") or not os.path.isfile(self.cfg["orca_path"]):
            self.cfg["orca_path"] = ad.find_orca()
        # Orca writes its token to disk only when the printer profile is saved, so the one there is often an expired
        # one: at start it only fills an empty token, and the button tries it with Anycubic before taking it.
        token, host = ad.find_token(self.cfg.get("orca_path", ""))  # also a portable Orca's own data folder
        self.cfg.setdefault("watch", {}).setdefault("folder_choice", self.cfg["watch"].get("folder", ""))
        if initial:
            if token and not self.cfg.get("anycubic_token"):
                self.cfg["anycubic_token"] = token
            save_settings(self.cfg)
            self.update_labels()
            if not self.cfg.get("anycubic_token"):
                k4server.log("Falta el token: abre Orca y entra en la pestaña Dispositivo con este programa abierto "
                             "(o en el fork, «Log in to Anycubic», guarda el perfil de la impresora y «Leer del fork»).")
            return
        save_settings(self.cfg)
        if not token:
            return k4server.log("No hay token guardado en el fork. Con este programa abierto, abre Orca y entra en la "
                                "pestaña Dispositivo: Orca pasa el token solo.")
        if token == self.cfg.get("anycubic_token"):
            k4server.log("El token guardado en el fork es el mismo que ya uso; lo compruebo…")
        threading.Thread(target=self._try_fork_token, args=(token,), daemon=True).start()

    def _try_fork_token(self, token: str):
        """Takes the fork's saved token only if Anycubic still accepts it (runs off the window's thread)."""
        try:
            ac.Client(token).list_printers()
        except ac.CloudError as e:
            expired = "rechazó el token" in str(e)
            return k4server.log("El token guardado en el fork ha caducado y no lo uso. Con este programa abierto, abre "
                                "Orca y entra en la pestaña Dispositivo: Orca pasa el bueno solo." if expired else
                                f"No puedo comprobar el token del fork ahora ({e}); no lo cambio.")
        except Exception as e:  # noqa: BLE001 - no internet...
            return k4server.log(f"No puedo comprobar el token del fork ahora ({e}); no lo cambio.")

        def take():
            changed = token != self.cfg.get("anycubic_token")
            self.cfg["anycubic_token"] = token
            if getattr(self, "jobs", None):
                self.jobs.set_token(token)  # the running server too, not only the next start
            save_settings(self.cfg)
            self.update_labels()
            k4server.log("Token leído del fork ✔" if changed else "El token sigue valiendo ✔")
        self.root.after(0, take)

    def took_orca_token(self, token: str):
        """Saves the token Orca handed over through the bridge, so the next start has it too."""
        self.cfg["anycubic_token"] = token
        save_settings(self.cfg)
        self.update_labels()

    def paste_token(self):
        win = tk.Toplevel(self.root)
        win.title("Token de Anycubic")
        ttk.Label(win, text="Pega el valor del campo «API key» de la impresora en el fork:").pack(padx=10, pady=6)
        txt = tk.Text(win, height=5, width=60)
        txt.pack(padx=10)

        def ok():
            value = txt.get("1.0", "end").strip()
            if value:
                self.cfg["anycubic_token"] = value
                if getattr(self, "jobs", None):
                    self.jobs.set_token(value)
                save_settings(self.cfg)
                self.update_labels()
            win.destroy()
        ttk.Button(win, text="Guardar", command=ok).pack(pady=8)

    def ha_options(self):
        """Three separate sections: Spoolman (its address; empty: the one on this PC, found by itself), Home Assistant
        (address and token, only for the printer's sensors) and the Thingiverse key. The user pastes the secrets here;
        they stay in config.json on this PC."""
        win = tk.Toplevel(self.root)
        win.title("Spoolman, Home Assistant y Thingiverse")
        variables = {}

        def section(title, help_text, fields):
            box = ttk.LabelFrame(win, text=title)
            box.pack(fill="x", padx=10, pady=(8, 2))
            for key, label, secret, default in fields:
                ttk.Label(box, text=label).pack(anchor="w", padx=8, pady=(4, 0))
                var = tk.StringVar(value=str(self.cfg.get(key) or default))
                ttk.Entry(box, textvariable=var, width=64, show="•" if secret else "").pack(padx=8, fill="x")
                variables[key] = var
            result = ttk.Label(box, text=help_text, foreground="#444", wraplength=480, justify="left")
            return box, result

        def test_button(box, result, text, report):
            def test():
                store()
                result.configure(text="Probando…")

                def work():
                    try:
                        lines = report(dict(self.cfg))
                    except Exception as e:
                        lines = [f"Error: {e}"]
                    self.root.after(0, lambda: result.winfo_exists() and result.configure(text="\n".join(lines)))
                threading.Thread(target=work, daemon=True).start()
            ttk.Button(box, text=text, command=test).pack(anchor="w", padx=8, pady=6)

        box, result = section(
            "Spoolman: tus bobinas",
            "Se instala en este PC con Spoolman-Setup.exe (en las Releases de GitHub) y Kobra 4 Server lo encuentra"
            " solo. Sin Spoolman, sigue contando los gramos que escribas.",
            [("spoolman_url", "Dirección de Spoolman (vacío: el de este PC):", False, ""),
             ("low_stock_grams", "Avisar cuando un color baje de (g):", False, "250")])
        result.pack(anchor="w", padx=8, pady=(4, 0))
        test_button(box, result, "Probar Spoolman", k4server.spoolman_report)

        box, result = section(
            "Home Assistant: sensores de la impresora (opcional)",
            "Solo para ver la impresora en tu casa domótica y usarla en automatizaciones. Las bobinas no dependen de él.",
            [("ha_url", "Dirección de Home Assistant (la de Nabu Casa, o la de casa con su puerto):", False, ""),
             ("ha_token", "Token de larga duración (en HA: tu perfil → Seguridad → Crear token):", True, "")])
        sensors = tk.BooleanVar(value=self.cfg.get("ha_sensors", True))
        ttk.Checkbutton(box, text="Publicar los sensores (sensor.kobra4_*)", variable=sensors).pack(
            anchor="w", padx=8, pady=(4, 0))
        result.pack(anchor="w", padx=8, pady=(4, 0))
        test_button(box, result, "Probar Home Assistant", k4server.sensors_report)

        section("Thingiverse (opcional)", "", [
            ("thingiverse_token", "Clave de app (thingiverse.com/developers):", True, "")])[0].pack_configure(ipady=4)

        def store():
            for key, var in variables.items():
                value = var.get().strip()
                if key == "spoolman_url":
                    value = k4server.homeassist.direct_url(value)
                    var.set(value)
                if key == "ha_url":
                    value = k4server.homeassist.ha_address(value)
                    var.set(value)
                if key == "low_stock_grams":
                    try:
                        value = max(0, int(float(value.replace(",", ".") or 250)))
                    except ValueError:
                        value = 250
                self.cfg[key] = value
            self.cfg["ha_sensors"] = sensors.get()
            save_settings(self.cfg)

        def ok():
            store()
            win.destroy()
            if getattr(self, "jobs", None):
                self.write_log("Reinicia el servidor (Detener → Iniciar) para usar los cambios de Spoolman y Home Assistant.")
        ttk.Button(win, text="Guardar", command=ok).pack(pady=8)

    def local_camera_options(self):
        """The optional second camera (local_camera.py). The password is typed here, saved encrypted and never shown
        again; nothing is saved until the camera has answered with a photo."""
        saved = dict(self.cfg.get("local_camera") or {})
        win = tk.Toplevel(self.root)
        win.title("Cámara local")
        ttk.Label(win, text="Otra cámara de tu red, para verla desde el móvil a través de este PC.",
                  wraplength=430, justify="left").pack(anchor="w", padx=10, pady=(10, 4))
        kind = tk.StringVar(value="dafang" if local_camera.is_dafang(saved) else "rtsp")
        pick = ttk.Frame(win)
        pick.pack(anchor="w", padx=10)
        holder = ttk.Frame(win)
        holder.pack(fill="x", padx=10)
        kept = "Contraseña" + (" (vacía: la guardada):" if saved.get("secret") else ":")
        frames, fields = {}, {}
        for name, title, rows, note in (
                ("dafang", "Xiaomi Dafang (Dafang-Hacks)",
                 (("ip", "IP de la cámara:"), ("user", "Usuario:"), ("password", kept), ("rtsp", "Dirección del vídeo (RTSP):")),
                 "La del vídeo se rellena sola; cámbiala solo si la has cambiado en la cámara."),
                ("rtsp", "Otra cámara RTSP",
                 (("rtsp", "Dirección del vídeo, por ejemplo rtsp://192.168.0.60:554/stream1"),
                  ("user", "Usuario (si lo pide):"), ("password", kept),
                  ("photo", "Dirección de una foto suya, http://… (opcional):")),
                 "Las direcciones vienen en el manual o la app de la cámara. El vídeo tiene que ser H264. Sin la de la foto, las "
                 "fotos las sigue haciendo la impresora. Muchas cámaras mandan la contraseña sin cifrar por tu red.")):
            ttk.Radiobutton(pick, text=title, variable=kind, value=name, command=lambda: show_kind()).pack(side="left", padx=(0, 12))
            frames[name], fields[name] = ttk.Frame(holder), {}
            mine = saved if kind.get() == name else {}
            for key, label in rows:
                ttk.Label(frames[name], text=label if mine or key != "password" else "Contraseña:").pack(anchor="w", pady=(4, 0))
                fields[name][key] = tk.StringVar(value="" if key == "password" else mine.get(key, ""))
                ttk.Entry(frames[name], textvariable=fields[name][key], width=60, show="•" if key == "password" else "").pack(fill="x")
            ttk.Label(frames[name], text=note, foreground="#666", wraplength=430, justify="left").pack(anchor="w")

        def show_kind():
            for name, frame in frames.items():
                frame.pack(fill="x") if name == kind.get() else frame.pack_forget()

        def follow_ip(*_):
            """The Dafang's usual video address follows its IP, unless the user has written another."""
            ip, box = fields["dafang"]["ip"].get().strip(), fields["dafang"]["rtsp"]
            if box.get().strip() in ("", follow_ip.last):
                box.set(local_camera.dafang_rtsp(ip) if ip else "")
            follow_ip.last = local_camera.dafang_rtsp(ip) if ip else ""

        follow_ip.last = ""
        follow_ip()
        fields["dafang"]["ip"].trace_add("write", follow_ip)
        show_kind()
        notice = tk.BooleanVar(value=bool(saved.get("notify")))
        ttk.Checkbutton(win, text="Mandar una foto suya aparte al terminar cada impresión (app y ntfy)", variable=notice).pack(
            anchor="w", padx=10, pady=(8, 0))
        photos = tk.BooleanVar(value=bool(saved.get("photos")))
        ttk.Checkbutton(win, text="Usar esta cámara para las fotos de la impresión", variable=photos).pack(
            anchor="w", padx=10, pady=(4, 0))
        ttk.Label(win, text="Si no responde, se usa la de la impresora. La vigilancia de fallos sigue siempre con la de la "
                  "impresora.", foreground="#666", wraplength=430, justify="left").pack(anchor="w", padx=10)
        video = tk.BooleanVar(value=bool(saved.get("video")))
        ttk.Checkbutton(win, text="Vídeo en directo (sin marcar: una foto por segundo)", variable=video).pack(
            anchor="w", padx=10, pady=(4, 0))
        ttk.Label(win, text=f"La primera vez descarga go2rtc {live_video.VERSION} (8 MB) de su GitHub. Solo funciona mientras "
                  "alguien mira.", foreground="#666", wraplength=430, justify="left").pack(anchor="w", padx=10)
        work_dir = self.cfg.get("work_dir") or ad.work_dir()
        go2rtc = live_video.folder_of(work_dir)
        ttk.Label(win, text="Con ntfy, las fotos pasan por los servidores de ntfy.sh. Con la app van directas desde este PC.",
                  foreground="#666", wraplength=430, justify="left").pack(anchor="w", padx=10)
        result = ttk.Label(win, text="", foreground="#444", wraplength=430, justify="left")
        result.pack(anchor="w", padx=10, pady=6)
        row = ttk.Frame(win)
        row.pack(pady=(0, 10))

        def keep(settings: dict):
            self.cfg["local_camera"] = settings
            if getattr(self, "jobs", None):  # the running server uses it at once
                self.jobs.cfg["local_camera"] = dict(settings)
            save_settings(self.cfg)

        def finish(settings, text, with_video=True):
            if settings is not None:
                if not with_video:
                    video.set(False)
                keep(dict(settings, notify=notice.get(), photos=photos.get(), video=video.get()))
                saved.clear()
                saved.update(self.cfg["local_camera"])
            if win.winfo_exists():
                button.configure(state="normal")
                if settings is not None:
                    for boxes in fields.values():
                        boxes["password"].set("")
                    for key in ("rtsp", "photo"):  # as saved: without its password
                        if settings.get(key):
                            fields[settings.get("kind", "dafang")][key].set(settings[key])
                result.configure(text=text)

        def ask_certificate(values):
            if win.winfo_exists() and messagebox.askyesno(
                    "Cámara local", "El certificado de la cámara no es el de la última vez. Es normal si la has "
                    "reinstalado; si no, podría ser otro aparato con su IP.\n\n¿Lo aceptas?", parent=win):
                run(values, True)
            else:
                finish(None, "Sin cambios: no he mandado la contraseña.")

        def run(values, accept=False):
            wants_video, dafang = video.get(), kind.get() == "dafang"

            def work():
                try:
                    if dafang:
                        settings = local_camera.set_up(dict(saved), values["ip"], values["user"], values["password"], accept,
                                                       values["rtsp"])
                    else:
                        settings = local_camera.set_up_other(dict(saved), values["rtsp"], values["photo"], values["user"],
                                                             values["password"], accept)
                    text, with_video = "Funciona ✔ Guardada. Recarga la página del móvil para ver el botón.", True
                    if wants_video:
                        try:
                            live_video.install(go2rtc)
                            text += " " + live_video.probe(work_dir, settings)
                        except local_camera.CameraError as e:
                            if not local_camera.gives_photos(settings):
                                raise
                            text, with_video = f"Guardada, pero sin vídeo. {e}", False
                    done = lambda: finish(settings, text, with_video)
                except local_camera.CertificateChanged:
                    done = lambda: ask_certificate(values)
                except local_camera.CameraError as e:
                    text = f"No guardada. {e}"
                    done = lambda: finish(None, text)
                except Exception as e:  # noqa: BLE001 - only its kind: never what was typed
                    text = f"No guardada. Error inesperado ({type(e).__name__})."
                    done = lambda: finish(None, text)
                self.root.after(0, done)
            threading.Thread(target=work, daemon=True).start()

        def save():
            values = {k: v.get() if k == "password" else v.get().strip() for k, v in fields[kind.get()].items()}
            if kind.get() == "rtsp" and not values["photo"] and not video.get():
                return result.configure(text="Marca «Vídeo en directo» o escribe la dirección de la foto: si no, no hay nada que ver.")
            before = {"password": "", "rtsp": local_camera.dafang_rtsp(saved.get("ip"))}
            if local_camera.configured(saved) and kind.get() == saved.get("kind", "dafang") and \
                    all(v == saved.get(k, before.get(k, "")) for k, v in values.items()) and \
                    (not video.get() or saved.get("video") and live_video.installed(go2rtc)):  # only the boxes changed
                return finish(dict(saved), "Guardado. Recarga la página del móvil.")
            button.configure(state="disabled")
            result.configure(text="Probando…")
            run(values)

        def remove():
            keep({})
            win.destroy()

        button = ttk.Button(row, text="Probar y guardar", command=save)
        button.pack(side="left", padx=4)
        if saved:
            ttk.Button(row, text="Quitar la cámara", command=remove).pack(side="left", padx=4)
        ttk.Button(row, text="Cerrar", command=win.destroy).pack(side="left", padx=4)
        return win, fields, notice, result, button

    def pick_orca(self):
        path = filedialog.askopenfilename(title="Busca orca-slicer.exe", filetypes=[("OrcaSlicer", "orca-slicer.exe"),
                                                                                    ("Programas", "*.exe")])
        if path:
            self.cfg["orca_path"] = os.path.normpath(path)
            self.cfg.pop("profiles_dir", None)
            save_settings(self.cfg)
            self.update_labels()
            if ad.portable_data_dir(self.cfg["orca_path"]):
                self.detect()  # a portable Orca keeps its own login: its token may be the newer one

    def pick_folder(self):
        path = filedialog.askdirectory(title="Carpeta donde dejarás los modelos")
        if path:
            self.cfg["watch"]["folder_choice"] = os.path.normpath(path)
            self.folder_lbl.configure(text=self.cfg["watch"]["folder_choice"])
            self.watch_var.set(True)
            self.save()

    def copy_url(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.phone_url())

    def toggle_tailscale(self):
        self.cfg["tailscale"] = self.ts_var.get()
        save_settings(self.cfg)
        if self.server or not self.ts_var.get():
            self.apply_tailscale()

    def apply_tailscale(self):
        port, enable = int(self.cfg["web"]["port"]), self.ts_var.get()
        k4server.log("Configurando Tailscale…" if enable else "Desactivando Tailscale…")

        def work():
            url, message = ad.tailscale_serve(port, enable)
            k4server.log(message)

            def done():
                self.ts_url = url
                self.ts_lbl.configure(text=url)
                if enable and not url:
                    self.ts_var.set(False)
                    self.cfg["tailscale"] = False
                    save_settings(self.cfg)
                self.refresh_url()
            self.root.after(0, done)
        threading.Thread(target=work, daemon=True).start()

    def toggle_autostart(self):
        try:
            ad.set_autostart(self.auto_var.get())
        except OSError as e:
            messagebox.showerror("Kobra 4 Server", f"No se pudo cambiar el inicio con Windows: {e}")
            self.auto_var.set(ad.get_autostart())

    def run_cfg(self) -> dict:
        self.save()
        cfg = json.loads(json.dumps(self.cfg))
        cfg["public_url"] = self.phone_url()
        return k4server.normalize_config(cfg, ad.work_dir())

    def check(self):
        try:
            cfg = self.run_cfg()
        except ValueError as e:
            return messagebox.showerror("Kobra 4 Server", str(e))
        k4server.log("Comprobando…")

        def work():
            try:
                for line in k4server.check_report(cfg):
                    k4server.log(line)
            except ac.CloudError as e:
                k4server.log(f"Error: {e}")
        threading.Thread(target=work, daemon=True).start()

    def toggle(self):
        self.stop() if self.server else self.start()

    def start(self):
        if self.server:
            return
        if not self.cfg.get("anycubic_token"):
            return messagebox.showwarning("Kobra 4 Server", "Falta el token de Anycubic. Abre Orca y entra en "
                                          "la pestaña Dispositivo con este programa abierto: Orca pasa el token solo.")
        if not self.cfg.get("orca_path") or not os.path.isfile(self.cfg["orca_path"]):
            return messagebox.showwarning("Kobra 4 Server", "No encuentro OrcaSlicer. Pulsa «Cambiar…» y busca "
                                          "orca-slicer.exe.")
        if not self.pw_var.get().strip():
            return messagebox.showwarning("Kobra 4 Server", "Pon una contraseña para la página del móvil.")
        try:
            cfg = self.run_cfg()
            jobs = k4server.Jobs(cfg)
            jobs.on_token = lambda token: self.root.after(0, self.took_orca_token, token)
            self.jobs = jobs
            self.server = k4server.make_server(cfg, jobs)
        except (OSError, ValueError) as e:
            self.server = None
            return messagebox.showerror("Kobra 4 Server", f"No se pudo iniciar: {e}")
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        if cfg["watch"].get("folder"):
            self.stop_watch = threading.Event()
            threading.Thread(target=k4server.watch_folder, args=(cfg, jobs, self.stop_watch), daemon=True).start()
            k4server.log(f"Vigilando {cfg['watch']['folder']}")
        self.refresh_url()
        k4server.log(f"Servidor en marcha: {self.url()}")
        if self.ts_var.get():
            self.apply_tailscale()
        self.status.configure(text="● Funcionando", fg="#15803d")
        self.toggle_btn.configure(text="Detener")

    def stop(self):
        if self.stop_watch:
            self.stop_watch.set()
            self.stop_watch = None
        if getattr(self, "jobs", None):
            self.jobs.close()
            self.jobs = None
        if self.server:
            server, self.server = self.server, None
            threading.Thread(target=lambda: (server.shutdown(), server.server_close()), daemon=True).start()
            k4server.log("Servidor detenido")
        self.status.configure(text="● Detenido", fg="#b91c1c")
        self.toggle_btn.configure(text="Iniciar")

    # ---- Tray ----

    def hide_to_tray(self):
        self.root.withdraw()
        if self.tray:
            return
        menu = pystray.Menu(pystray.MenuItem("Abrir", lambda: self.root.after(0, self.show), default=True),
                            pystray.MenuItem("Salir", lambda: self.root.after(0, self.quit)))
        self.tray = pystray.Icon("Kobra4Server", tray_image(), "Kobra 4 Server", menu)
        threading.Thread(target=self.tray.run, daemon=True).start()

    def show(self):
        if self.tray:
            self.tray.stop()
            self.tray = None
        self.root.deiconify()
        self.root.lift()

    def on_close(self):
        self.save()
        if self.server and pystray:
            self.hide_to_tray()
            k4server.log("Sigue funcionando junto al reloj")
            return
        if self.server and not messagebox.askyesno("Kobra 4 Server", "¿Detener el servidor y salir?"):
            return
        self.quit()

    def quit(self):
        self.stop()
        if self.tray:
            self.tray.stop()
        self.root.destroy()


def close_other_copies(root):
    """Another Kobra 4 Server (an older version, maybe running hidden next to the clock) would keep answering the
    phone, so it is closed before starting, without asking (chema6785 always wants the one just opened)."""
    others = ad.other_instances()
    if not others:
        return
    ad.close_instances(others)
    import time
    time.sleep(1.5)  # let Windows free the port


def main():
    root = tk.Tk()
    root.withdraw()
    close_other_copies(root)
    try:
        ad.refresh_autostart()
    except OSError:
        pass
    root.deiconify()
    try:
        ttk.Style().theme_use("vista")
    except tk.TclError:
        pass
    App(root, minimized="--minimized" in sys.argv)
    root.mainloop()


if __name__ == "__main__":
    main()
