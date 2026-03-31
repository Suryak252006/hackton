"""
launcher.py - FacePlay Game Launcher
Tkinter launcher with:
  - Live webcam preview + head-direction card navigation
  - Voice recognition for game selection
  - Supabase-backed Play With Friends rooms
  - subprocess orchestration for game + face controller
"""

import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback

import team
from supabase_client import is_supabase_configured

try:
    import cv2
    import mediapipe as mp
    from PIL import Image, ImageTk

    face_mesh = mp.solutions.face_mesh
    CV_OK = True
except Exception as e:
    CV_OK = False
    print(f"[Launcher] Camera stack import failed: {e}")
    traceback.print_exc()
    print("[Launcher] OpenCV/Mediapipe not available - camera disabled.")

try:
    import speech_recognition as sr

    SR_OK = True
except ImportError:
    SR_OK = False
    print("[Launcher] SpeechRecognition not available - voice disabled.")


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MAIN_PY = os.path.join(BASE_DIR, "main.py")

GAME_INFO = [
    {
        "id": "flappy",
        "name": "Flappy Bird",
        "desc": "Blink to flap through pipes",
        "script": os.path.join(BASE_DIR, "Games", "Flappy-bird-python", "flappy.py"),
        "emoji": "FB",
        "color": "#4CAF8A",
        "voice": ["flappy", "flappy bird"],
    },
    {
        "id": "mario",
        "name": "Super Mario",
        "desc": "Tilt head to run, raise brows to jump",
        "script": os.path.join(BASE_DIR, "Games", "super-mario-python", "main.py"),
        "emoji": "SM",
        "color": "#E8402A",
        "voice": ["mario", "super mario"],
    },
    {
        "id": "snake",
        "name": "OG Snake",
        "desc": "Tilt head to steer, blink to dash",
        "script": os.path.join(BASE_DIR, "Games", "og-snake.py"),
        "emoji": "SN",
        "color": "#7CB342",
        "voice": ["snake", "og snake"],
    },
    {
        "id": "pacman",
        "name": "Pac-Man",
        "desc": "Tilt head to move, brows slow ghosts",
        "script": os.path.join(BASE_DIR, "Games", "PacMan", "pacman.py"),
        "emoji": "PM",
        "color": "#F9A825",
        "voice": ["pacman", "pac man", "pac-man"],
    },
    {
        "id": "snakeladders",
        "name": "Snake & Ladders",
        "desc": "Blink or nod up to roll, then race to 100",
        "script": os.path.join(BASE_DIR, "Games", "snake_ladders.py"),
        "emoji": "SL",
        "color": "#26A69A",
        "voice": ["snake and ladders", "snakes and ladders", "snake ladders"],
    },
]

NOSE_IDX = 4
L_EYE = 33
R_EYE = 263
FOREHEAD = 10
CHIN = 152


def head_direction_simple(landmarks):
    """Geometric head direction for launcher card navigation."""
    try:
        nx = landmarks[NOSE_IDX].x
        ny = landmarks[NOSE_IDX].y
        cx = (landmarks[L_EYE].x + landmarks[R_EYE].x) / 2
        fy = landmarks[FOREHEAD].y
        by = landmarks[CHIN].y
        cy = (fy + by) / 2
        dx = nx - cx
        dy = ny - cy
        thresh = 0.028
        if abs(dx) > abs(dy) and abs(dx) > thresh:
            return "LEFT" if dx > 0 else "RIGHT"
        if abs(dy) > thresh:
            return "DOWN" if dy > 0 else "UP"
    except Exception:
        pass
    return "CENTER"


class CameraThread(threading.Thread):
    """Captures webcam and pushes preview frames + directions into queues."""

    def __init__(self, frame_queue, dir_queue):
        super().__init__(daemon=True)
        self.fq = frame_queue
        self.dq = dir_queue
        self._stop = threading.Event()
        self._release = threading.Event()
        self.cap = None
        self.ready = False
        self.error_message = None

    def run(self):
        if not CV_OK:
            return

        with face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=False,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        ) as fm:
            self.cap = cv2.VideoCapture(0)
            if not self.cap.isOpened():
                self.error_message = "Camera could not be opened."
                print("[Camera] Cannot open webcam.")
                return
            self.ready = True

            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 224)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 168)
            self.cap.set(cv2.CAP_PROP_FPS, 15)

            while not self._stop.is_set():
                if self._release.is_set():
                    time.sleep(0.05)
                    continue

                ret, frame = self.cap.read()
                if not ret:
                    time.sleep(0.02)
                    continue

                frame = cv2.flip(frame, 1)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                result = fm.process(rgb)
                direction = "CENTER"

                if result.multi_face_landmarks:
                    landmarks = result.multi_face_landmarks[0].landmark
                    direction = head_direction_simple(landmarks)
                    h_, w_ = frame.shape[:2]
                    px = int(landmarks[NOSE_IDX].x * w_)
                    py = int(landmarks[NOSE_IDX].y * h_)
                    cv2.circle(rgb, (px, py), 5, (0, 220, 120), -1)

                image = Image.fromarray(rgb)
                if not self.fq.full():
                    self.fq.put(image)
                if not self.dq.full():
                    self.dq.put(direction)

                time.sleep(0.04)

            if self.cap:
                self.cap.release()

    def release_camera(self):
        self._release.set()
        if self.cap and self.cap.isOpened():
            self.cap.release()
            self.cap = None
        print("[Camera] Released for main.py.")

    def stop(self):
        self._stop.set()


class VoiceThread(threading.Thread):
    """Listens for game-name voice commands and pushes them to the queue."""

    COMMANDS = {}
    for game in GAME_INFO:
        for phrase in game["voice"]:
            COMMANDS[phrase] = game["id"]
    SORTED_COMMANDS = sorted(COMMANDS.items(), key=lambda item: len(item[0]), reverse=True)
    GENERIC_COMMANDS = {
        "continue": ("action", "continue"),
        "start": ("action", "continue"),
        "play solo": ("action", "solo"),
        "solo": ("action", "solo"),
        "play with friends": ("action", "friends_menu"),
        "friends": ("action", "friends_menu"),
        "leaderboard": ("action", "leaderboard"),
        "settings": ("action", "settings"),
        "create room": ("action", "create_room"),
        "join room": ("action", "join_room"),
        "back": ("action", "back"),
    }

    def __init__(self, cmd_queue):
        super().__init__(daemon=True)
        self.cq = cmd_queue
        self._stop = threading.Event()

    def run(self):
        if not SR_OK:
            return

        recognizer = sr.Recognizer()
        try:
            mic = sr.Microphone()
        except Exception as exc:
            print(f"[Voice] No microphone: {exc}")
            return

        recognizer.energy_threshold = 300
        recognizer.dynamic_energy_threshold = True
        try:
            with mic as source:
                recognizer.adjust_for_ambient_noise(source, duration=1)
        except Exception:
            pass

        print("[Voice] Listening for game names...")
        while not self._stop.is_set():
            try:
                with mic as source:
                    audio = recognizer.listen(source, timeout=3, phrase_time_limit=3)
                text = recognizer.recognize_google(audio).lower().strip()
                for phrase, game_id in self.SORTED_COMMANDS:
                    if phrase in text:
                        self.cq.put(("select", game_id))
                        break
                for phrase, payload in self.GENERIC_COMMANDS.items():
                    if phrase in text:
                        self.cq.put(payload)
                        break
                if "select" in text or "go" in text:
                    self.cq.put(("confirm", None))
            except sr.WaitTimeoutError:
                pass
            except sr.UnknownValueError:
                pass
            except Exception as exc:
                print(f"[Voice] Error: {exc}")
                time.sleep(2)

    def stop(self):
        self._stop.set()


class MonitorThread(threading.Thread):
    """Watches the launched game and restores the launcher when it exits."""

    def __init__(self, proc, callback):
        super().__init__(daemon=True)
        self.proc = proc
        self.callback = callback

    def run(self):
        if self.proc:
            self.proc.wait()
        self.callback()


class FacePlayLauncher:
    W = 1000
    H = 620
    PREVIEW_W = 280
    CARD_W = 160
    CARD_H = 200

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("FacePlay - Launcher")
        self.root.geometry(f"{self.W}x{self.H}")
        self.root.resizable(False, False)
        self.root.configure(bg="#0D1117")

        self.selected = 0
        self.running = False
        self.frame_q = queue.Queue(maxsize=2)
        self.dir_q = queue.Queue(maxsize=10)
        self.cmd_q = queue.Queue()

        self.current_screen = None
        self.screen_args = {}
        self.session_user = None
        self.session_room_code = None
        self.lobby_refresh_job = None
        self.pending_multiplayer_launch = None
        self.active_multiplayer_context = None
        self.camera_status = "Checking camera..."
        self.voice_status = "Checking microphone..."
        self.voice_ready = False

        self.status_lbl = None
        self.cam_lbl = None
        self.dir_lbl = None
        self.cards_frame = None
        self.card_widgets = []
        self.cam_preview_size = (220, 160)
        self.menu_actions = []
        self.menu_selected = 0
        self.menu_status_label = None

        self.cam_thread = CameraThread(self.frame_q, self.dir_q)
        self.voice_thread = None
        self.voice_enabled = True
        self.cam_thread.start()
        self._check_voice_input()
        self._ensure_voice_thread()

        self.last_dir_t = time.time()
        self.last_dir = "CENTER"

        self._goto_screen("startup")
        self.root.after(50, self._update_loop)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _stop_lobby_refresh(self):
        if self.lobby_refresh_job is not None:
            try:
                self.root.after_cancel(self.lobby_refresh_job)
            except Exception:
                pass
            self.lobby_refresh_job = None

    def _clear_screen(self):
        for widget in self.root.winfo_children():
            widget.destroy()
        self.status_lbl = None
        self.cam_lbl = None
        self.dir_lbl = None
        self.cards_frame = None
        self.menu_actions = []
        self.menu_selected = 0
        self.menu_status_label = None

    def _goto_screen(self, screen, **kwargs):
        if self.current_screen == "lobby" and screen != "lobby":
            self._stop_lobby_refresh()

        self._clear_screen()
        self.current_screen = screen
        self.screen_args = kwargs

        if screen == "startup":
            self._screen_startup()
        elif screen == "home":
            self._screen_home()
        elif screen == "solo":
            self.selected = 0
            self._screen_solo()
        elif screen == "friends_menu":
            self._screen_friends_menu()
        elif screen == "create_room":
            self._screen_create_room()
        elif screen == "join_room":
            self._screen_join_room()
        elif screen == "lobby":
            self._screen_lobby(**kwargs)
        elif screen == "leaderboard":
            self._screen_leaderboard()
        elif screen == "settings":
            self._screen_settings()

    def _check_voice_input(self):
        if not SR_OK:
            self.voice_ready = False
            self.voice_status = "Voice commands unavailable: SpeechRecognition is not installed."
            return
        try:
            sr.Microphone()
            self.voice_ready = True
            self.voice_status = "Microphone detected. Voice commands are ready."
        except Exception as exc:
            self.voice_ready = False
            self.voice_status = f"Microphone unavailable: {exc}"

    def _ensure_voice_thread(self):
        if not self.voice_enabled or not self.voice_ready:
            return
        if self.voice_thread is None:
            self.voice_thread = VoiceThread(self.cmd_q)
            self.voice_thread.start()

    def _build_menu_buttons(self, parent, items):
        self.menu_actions = items
        self.menu_selected = 0
        buttons = []
        for idx, item in enumerate(items):
            btn = tk.Button(
                parent,
                text=item["label"],
                bg=item.get("bg", "#21262D"),
                fg=item.get("fg", "#C9D1D9"),
                command=item["command"],
                width=item.get("width", 22),
                height=item.get("height", 2),
                font=item.get("font", ("Helvetica", 16, "bold")),
                bd=0,
                relief=tk.RAISED,
            )
            btn.pack(pady=item.get("pady", 16))
            buttons.append(btn)
        self._highlight_menu_selection(buttons)
        return buttons

    def _highlight_menu_selection(self, buttons=None):
        if buttons is None:
            buttons = [item.get("button") for item in self.menu_actions if item.get("button")]
        for idx, item in enumerate(self.menu_actions):
            btn = item.get("button") if item.get("button") else (buttons[idx] if idx < len(buttons) else None)
            if btn is None:
                continue
            if idx == self.menu_selected:
                btn.config(highlightthickness=2, highlightbackground="#58D68D", highlightcolor="#58D68D")
            else:
                btn.config(highlightthickness=0)

    def _move_menu_selection(self, delta):
        if not self.menu_actions:
            return
        self.menu_selected = (self.menu_selected + delta) % len(self.menu_actions)
        self._highlight_menu_selection()
        if self.menu_status_label is not None:
            self.menu_status_label.config(text=f'Selected: {self.menu_actions[self.menu_selected]["label"]}')

    def _activate_menu_selection(self):
        if not self.menu_actions:
            return
        self.menu_actions[self.menu_selected]["command"]()

    def _run_supabase_action(self, action, on_success, status_label=None):
        try:
            result = action()
        except Exception as exc:
            if status_label is not None:
                status_label.config(text=str(exc), fg="#E8402A")
            else:
                print(f"[Launcher] Supabase action failed: {exc}")
                traceback.print_exc()
            return
        on_success(result)

    def _require_supabase(self):
        if is_supabase_configured():
            return True
        self._show_info_screen(
            "Supabase Required",
            "Set SUPABASE_URL and SUPABASE_KEY in .env before using Play With Friends or Leaderboard.",
            accent="#F9A825",
        )
        return False

    def _show_info_screen(self, title, body, accent="#8B949E", back_screen="home"):
        root = self.root
        hdr = tk.Frame(root, bg="#161B22", height=70)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text=title, bg="#161B22", fg=accent, font=("Helvetica", 22, "bold")).pack(side=tk.LEFT, padx=20)
        main = tk.Frame(root, bg="#0D1117")
        main.pack(expand=True)
        tk.Label(main, text=body, bg="#0D1117", fg="#C9D1D9", font=("Helvetica", 14), wraplength=700, justify=tk.CENTER).pack(pady=40)
        tk.Button(main, text="< Back", command=lambda: self._goto_screen(back_screen), font=("Helvetica", 12), bg="#21262D", fg="#C9D1D9").pack()

    def _get_game_by_id(self, game_id):
        for game in GAME_INFO:
            if game["id"] == game_id:
                return game
        return GAME_INFO[0]

    def _set_status(self, msg):
        if self.status_lbl is not None:
            self.status_lbl.configure(text=msg)

    def _focus_text_entry(self, entry):
        self.root.after(120, lambda: entry.focus_set())

    def _add_camera_panel(self, parent, title="Live Camera", width=220, height=160):
        panel = tk.Frame(parent, bg="#161B22", width=width + 20)
        panel.pack(side=tk.RIGHT, fill=tk.Y, padx=12, pady=10)
        panel.pack_propagate(False)
        tk.Label(panel, text=title, bg="#161B22", fg="#8B949E", font=("Helvetica", 10)).pack(pady=(8, 6))
        self.cam_lbl = tk.Label(panel, bg="#0D1117")
        self.cam_lbl.pack(padx=10, pady=6)
        self.cam_preview_size = (width, height)
        return panel

    def _screen_home(self):
        root = self.root
        hdr = tk.Frame(root, bg="#161B22", height=70)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="FacePlay", bg="#161B22", fg="#58D68D", font=("Helvetica", 28, "bold")).pack(side=tk.LEFT, padx=20)
        tk.Label(hdr, text="Hands-free gaming for hospitalized users and people with limited hand mobility.", bg="#161B22", fg="#8B949E", font=("Helvetica", 13)).pack(side=tk.LEFT, padx=20)

        main = tk.Frame(root, bg="#0D1117")
        main.pack(expand=True)
        buttons = self._build_menu_buttons(
            main,
            [
                {"label": "Play Solo", "bg": "#21262D", "fg": "#58D68D", "command": lambda: self._goto_screen("solo"), "font": ("Helvetica", 18, "bold"), "pady": 20},
                {"label": "Play With Friends", "bg": "#21262D", "fg": "#F9A825", "command": lambda: self._goto_screen("friends_menu"), "font": ("Helvetica", 18, "bold"), "pady": 20},
                {"label": "Leaderboard", "bg": "#21262D", "fg": "#E8402A", "command": lambda: self._goto_screen("leaderboard"), "font": ("Helvetica", 18, "bold"), "pady": 20},
                {"label": "Comfort Settings", "bg": "#21262D", "fg": "#8B949E", "command": lambda: self._goto_screen("settings"), "font": ("Helvetica", 18, "bold"), "pady": 20},
            ],
        )
        for item, button in zip(self.menu_actions, buttons):
            item["button"] = button
        self.menu_status_label = tk.Label(main, text='Say "solo", "friends", "leaderboard", or "settings", or use head moves then tilt up to open.', bg="#0D1117", fg="#8B949E", font=("Helvetica", 11))
        self.menu_status_label.pack(pady=8)
        self._highlight_menu_selection()

        inst = tk.Frame(root, bg="#161B22", height=44)
        inst.pack(fill=tk.X, side=tk.BOTTOM)
        inst.pack_propagate(False)
        tk.Label(inst, text="FacePlay is designed to be operated with head movement and voice commands.", bg="#161B22", fg="#8B949E", font=("Helvetica", 11)).pack(expand=True)

    def _screen_solo(self):
        self._build_ui()
        btn = tk.Button(self.root, text="< Back", command=lambda: self._goto_screen("home"), font=("Helvetica", 12), bg="#21262D", fg="#C9D1D9")
        btn.place(x=20, y=20)

    def _screen_startup(self):
        root = self.root
        hdr = tk.Frame(root, bg="#161B22", height=82)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="FacePlay Accessibility Check", bg="#161B22", fg="#58D68D", font=("Helvetica", 26, "bold")).pack(side=tk.LEFT, padx=20, pady=10)

        main = tk.Frame(root, bg="#0D1117")
        main.pack(fill=tk.BOTH, expand=True, padx=24, pady=20)

        left = tk.Frame(main, bg="#0D1117")
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._add_camera_panel(main, title="Live Camera Check", width=260, height=190)

        tk.Label(left, text="Built for hands-free play", bg="#0D1117", fg="#C9D1D9", font=("Helvetica", 22, "bold")).pack(anchor=tk.W, pady=(10, 10))
        tk.Label(
            left,
            text=(
                "FacePlay is intended for hospitalized players and people who cannot comfortably use their hands. "
                "The launcher checks camera and microphone readiness first so the experience can stay voice- and head-controlled."
            ),
            bg="#0D1117",
            fg="#8B949E",
            font=("Helvetica", 13),
            wraplength=520,
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 20))

        camera_lbl = tk.Label(left, text=self.camera_status, bg="#161B22", fg="#C9D1D9", font=("Helvetica", 13), padx=16, pady=14, justify=tk.LEFT, wraplength=500)
        camera_lbl.pack(fill=tk.X, pady=8)
        voice_lbl = tk.Label(left, text=self.voice_status, bg="#161B22", fg="#C9D1D9", font=("Helvetica", 13), padx=16, pady=14, justify=tk.LEFT, wraplength=500)
        voice_lbl.pack(fill=tk.X, pady=8)

        button_wrap = tk.Frame(left, bg="#0D1117")
        button_wrap.pack(anchor=tk.W, pady=16)
        buttons = self._build_menu_buttons(
            button_wrap,
            [
                {"label": "Continue to Home", "bg": "#21262D", "fg": "#58D68D", "command": lambda: self._goto_screen("home"), "width": 22, "height": 2, "font": ("Helvetica", 16, "bold"), "pady": 10},
                {"label": "Open Settings", "bg": "#21262D", "fg": "#8B949E", "command": lambda: self._goto_screen("settings"), "width": 22, "height": 2, "font": ("Helvetica", 16, "bold"), "pady": 10},
            ],
        )
        for item, button in zip(self.menu_actions, buttons):
            item["button"] = button
        self.menu_status_label = tk.Label(left, text='Say "continue" or tilt left/right then tilt up.', bg="#0D1117", fg="#8B949E", font=("Helvetica", 11))
        self.menu_status_label.pack(anchor=tk.W, pady=6)
        self._highlight_menu_selection()

        def refresh_checks():
            if self.current_screen != "startup":
                return
            if self.cam_thread.ready:
                self.camera_status = "Camera connected. Live preview is active and ready for head-movement controls."
            elif self.cam_thread.error_message:
                self.camera_status = f"Camera issue: {self.cam_thread.error_message}"
            else:
                self.camera_status = "Checking camera feed..."

            camera_lbl.config(text=self.camera_status, fg="#58D68D" if self.cam_thread.ready else "#E8402A" if self.cam_thread.error_message else "#C9D1D9")
            voice_lbl.config(text=self.voice_status, fg="#58D68D" if self.voice_ready else "#F9A825")
            self.root.after(500, refresh_checks)

        refresh_checks()

    def _screen_friends_menu(self):
        if not self._require_supabase():
            return

        root = self.root
        hdr = tk.Frame(root, bg="#161B22", height=70)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="Play With Friends", bg="#161B22", fg="#F9A825", font=("Helvetica", 24, "bold")).pack(side=tk.LEFT, padx=20)

        main = tk.Frame(root, bg="#0D1117")
        main.pack(expand=True)
        buttons = self._build_menu_buttons(
            main,
            [
                {"label": "Create Room", "bg": "#21262D", "fg": "#58D68D", "command": lambda: self._goto_screen("create_room"), "width": 18, "height": 2, "font": ("Helvetica", 16, "bold"), "pady": 30},
                {"label": "Join Room", "bg": "#21262D", "fg": "#F9A825", "command": lambda: self._goto_screen("join_room"), "width": 18, "height": 2, "font": ("Helvetica", 16, "bold"), "pady": 30},
                {"label": "Back", "bg": "#21262D", "fg": "#C9D1D9", "command": lambda: self._goto_screen("home"), "width": 18, "height": 2, "font": ("Helvetica", 16, "bold"), "pady": 30},
            ],
        )
        for item, button in zip(self.menu_actions, buttons):
            item["button"] = button
        self.menu_status_label = tk.Label(main, text='Say "create room", "join room", or "back".', bg="#0D1117", fg="#8B949E", font=("Helvetica", 11))
        self.menu_status_label.pack(pady=8)
        self._highlight_menu_selection()

    def _screen_create_room(self):
        if not self._require_supabase():
            return

        root = self.root
        hdr = tk.Frame(root, bg="#161B22", height=70)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="Create Room", bg="#161B22", fg="#58D68D", font=("Helvetica", 22, "bold")).pack(side=tk.LEFT, padx=20)

        main = tk.Frame(root, bg="#0D1117")
        main.pack(expand=True, fill=tk.BOTH)
        form = tk.Frame(main, bg="#0D1117")
        form.pack(side=tk.LEFT, expand=True)
        self._add_camera_panel(main, title="Camera Ready", width=220, height=160)

        tk.Label(form, text="Enter your name:", bg="#0D1117", fg="#8B949E", font=("Helvetica", 14)).pack(pady=10)
        name_entry = tk.Entry(form, font=("Helvetica", 14), width=24)
        if self.session_user:
            name_entry.insert(0, self.session_user.get("name", ""))
        name_entry.pack(pady=5)
        self._focus_text_entry(name_entry)

        status_lbl = tk.Label(form, text="Your name and room code will be saved in Supabase.", bg="#0D1117", fg="#8B949E", font=("Helvetica", 12))
        status_lbl.pack(pady=10)

        def do_create():
            name = name_entry.get().strip()
            if not name:
                status_lbl.config(text="Please enter your name.", fg="#E8402A")
                return

            def action():
                user = team.ensure_user(name)
                snapshot = team.create_room(user["id"])
                return user, snapshot

            def on_success(result):
                user, snapshot = result
                self.session_user = user
                self.session_room_code = snapshot["room"]["code"]
                self._goto_screen("lobby", room_code=snapshot["room"]["code"])

            self._run_supabase_action(action, on_success, status_lbl)

        tk.Button(form, text="Create Room", font=("Helvetica", 14, "bold"), bg="#4CAF8A", fg="white", command=do_create).pack(pady=20)
        tk.Button(form, text="< Back", command=lambda: self._goto_screen("friends_menu"), font=("Helvetica", 12), bg="#21262D", fg="#C9D1D9").pack(pady=10)
        name_entry.bind("<Return>", lambda e: do_create())

    def _screen_join_room(self):
        if not self._require_supabase():
            return

        root = self.root
        hdr = tk.Frame(root, bg="#161B22", height=70)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="Join Room", bg="#161B22", fg="#F9A825", font=("Helvetica", 22, "bold")).pack(side=tk.LEFT, padx=20)

        main = tk.Frame(root, bg="#0D1117")
        main.pack(expand=True, fill=tk.BOTH)
        form = tk.Frame(main, bg="#0D1117")
        form.pack(side=tk.LEFT, expand=True)
        self._add_camera_panel(main, title="Camera Ready", width=220, height=160)

        tk.Label(form, text="Enter your name:", bg="#0D1117", fg="#8B949E", font=("Helvetica", 14)).pack(pady=10)
        name_entry = tk.Entry(form, font=("Helvetica", 14), width=24)
        if self.session_user:
            name_entry.insert(0, self.session_user.get("name", ""))
        name_entry.pack(pady=5)
        self._focus_text_entry(name_entry)

        tk.Label(form, text="Enter room code:", bg="#0D1117", fg="#8B949E", font=("Helvetica", 14)).pack(pady=10)
        code_entry = tk.Entry(form, font=("Helvetica", 14), width=10)
        code_entry.pack(pady=5)

        status_lbl = tk.Label(form, text="Room codes are stored in Supabase so other players can join.", bg="#0D1117", fg="#8B949E", font=("Helvetica", 12), wraplength=520, justify=tk.CENTER)
        status_lbl.pack(pady=10)

        def do_join():
            name = name_entry.get().strip()
            code = code_entry.get().strip().upper()
            if not name or not code:
                status_lbl.config(text="Please enter your name and room code.", fg="#E8402A")
                return

            def action():
                user = team.ensure_user(name)
                snapshot = team.join_room(code, user["id"])
                team.set_player_ready(code, user["id"], False)
                return user, snapshot

            def on_success(result):
                user, snapshot = result
                self.session_user = user
                self.session_room_code = snapshot["room"]["code"]
                self._goto_screen("lobby", room_code=snapshot["room"]["code"])

            self._run_supabase_action(action, on_success, status_lbl)

        tk.Button(form, text="Join Room", font=("Helvetica", 14, "bold"), bg="#F9A825", fg="white", command=do_join).pack(pady=20)
        tk.Button(form, text="< Back", command=lambda: self._goto_screen("friends_menu"), font=("Helvetica", 12), bg="#21262D", fg="#C9D1D9").pack(pady=10)
        name_entry.bind("<Return>", lambda e: do_join())
        code_entry.bind("<Return>", lambda e: do_join())

    def _screen_lobby(self, **kwargs):
        if not self._require_supabase():
            return
        if not self.session_user:
            self._goto_screen("friends_menu")
            return

        room_code = kwargs.get("room_code") or self.session_room_code
        if not room_code:
            self._goto_screen("friends_menu")
            return

        self.session_room_code = room_code

        root = self.root
        hdr = tk.Frame(root, bg="#161B22", height=70)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="Lobby", bg="#161B22", fg="#58D68D", font=("Helvetica", 22, "bold")).pack(side=tk.LEFT, padx=20)
        tk.Label(hdr, text=f"Room {room_code}", bg="#161B22", fg="#8B949E", font=("Helvetica", 12)).pack(side=tk.LEFT, padx=10)

        main = tk.Frame(root, bg="#0D1117")
        main.pack(fill=tk.BOTH, expand=True, padx=24, pady=20)

        left = tk.Frame(main, bg="#161B22", width=330)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 16))
        left.pack_propagate(False)

        right = tk.Frame(main, bg="#0D1117")
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        room_meta = tk.Label(left, text="Loading room...", bg="#161B22", fg="#C9D1D9", font=("Helvetica", 12), justify=tk.LEFT, wraplength=280)
        room_meta.pack(anchor=tk.W, padx=18, pady=(18, 12))

        game_names = [game["name"] for game in GAME_INFO]
        selected_game_var = tk.StringVar(value=GAME_INFO[0]["name"])
        duration_var = tk.StringVar(value="120")

        tk.Label(left, text="Selected game", bg="#161B22", fg="#C9D1D9", font=("Helvetica", 12, "bold")).pack(anchor=tk.W, padx=18, pady=(8, 4))
        game_menu = tk.OptionMenu(left, selected_game_var, *game_names)
        game_menu.config(bg="#21262D", fg="#C9D1D9", font=("Helvetica", 12), highlightthickness=0, bd=0, width=16)
        game_menu["menu"].config(bg="#21262D", fg="#C9D1D9", font=("Helvetica", 11))
        game_menu.pack(anchor=tk.W, padx=18)

        tk.Label(left, text="Round duration (sec)", bg="#161B22", fg="#C9D1D9", font=("Helvetica", 12, "bold")).pack(anchor=tk.W, padx=18, pady=(14, 4))
        duration_spin = tk.Spinbox(left, from_=30, to=600, increment=30, textvariable=duration_var, width=8, font=("Helvetica", 12), bg="#21262D", fg="#C9D1D9", buttonbackground="#21262D")
        duration_spin.pack(anchor=tk.W, padx=18)

        lobby_status = tk.Label(left, text="", bg="#161B22", fg="#8B949E", font=("Helvetica", 11), wraplength=280, justify=tk.LEFT)
        lobby_status.pack(anchor=tk.W, padx=18, pady=16)

        buttons = tk.Frame(left, bg="#161B22")
        buttons.pack(anchor=tk.W, padx=12, pady=10)

        tk.Label(right, text="Players", bg="#0D1117", fg="#C9D1D9", font=("Helvetica", 18, "bold")).pack(anchor=tk.W, pady=(0, 12))
        players_frame = tk.Frame(right, bg="#0D1117")
        players_frame.pack(fill=tk.BOTH, expand=True)

        def game_name_to_id(name):
            for game in GAME_INFO:
                if game["name"] == name:
                    return game["id"]
            return GAME_INFO[0]["id"]

        def refresh_snapshot():
            try:
                snapshot = team.get_room_snapshot(room_code)
            except Exception:
                self.session_room_code = None
                self._goto_screen("friends_menu")
                return
            render_snapshot(snapshot)
            self.lobby_refresh_job = self.root.after(3000, refresh_snapshot)

        def save_settings():
            try:
                duration = int(duration_var.get())
            except ValueError:
                lobby_status.config(text="Duration must be a number.", fg="#E8402A")
                return

            def action():
                return team.update_room_settings(
                    room_code,
                    self.session_user["id"],
                    game=game_name_to_id(selected_game_var.get()),
                    duration=duration,
                )

            self._run_supabase_action(action, render_snapshot, lobby_status)

        def toggle_ready():
            def action():
                snapshot = team.get_room_snapshot(room_code)
                current = next(
                    (player for player in snapshot["players"] if player["user_id"] == self.session_user["id"]),
                    None,
                )
                if current is None:
                    raise ValueError("You are no longer in this room.")
                team.set_player_ready(room_code, self.session_user["id"], not current["is_ready"])
                return team.get_room_snapshot(room_code)

            self._run_supabase_action(action, render_snapshot, lobby_status)

        def start_match():
            def action():
                return team.start_room(room_code, self.session_user["id"])

            self._run_supabase_action(action, render_snapshot, lobby_status)

        def leave_room():
            def action():
                team.leave_room(room_code, self.session_user["id"])
                return None

            def on_success(_):
                self.session_room_code = None
                self._goto_screen("friends_menu")

            self._run_supabase_action(action, on_success, lobby_status)

        refresh_btn = tk.Button(
            buttons,
            text="Refresh",
            command=lambda: self._run_supabase_action(lambda: team.get_room_snapshot(room_code), render_snapshot, lobby_status),
            font=("Helvetica", 11),
            bg="#21262D",
            fg="#C9D1D9",
            width=12,
        )
        refresh_btn.grid(row=0, column=0, padx=6, pady=6)

        ready_btn = tk.Button(
            buttons,
            text="Ready / Not Ready",
            command=toggle_ready,
            font=("Helvetica", 11),
            bg="#58D68D",
            fg="#0D1117",
            width=16,
        )
        ready_btn.grid(row=0, column=1, padx=6, pady=6)

        leave_btn = tk.Button(
            buttons,
            text="Leave Room",
            command=leave_room,
            font=("Helvetica", 11),
            bg="#E8402A",
            fg="white",
            width=12,
        )
        leave_btn.grid(row=1, column=0, padx=6, pady=6)

        start_btn = tk.Button(
            buttons,
            text="Start Match",
            command=start_match,
            font=("Helvetica", 11, "bold"),
            bg="#F9A825",
            fg="#0D1117",
            width=16,
        )
        start_btn.grid(row=1, column=1, padx=6, pady=6)

        save_btn = tk.Button(
            left,
            text="Save Room Settings",
            command=save_settings,
            font=("Helvetica", 11),
            bg="#21262D",
            fg="#C9D1D9",
            width=22,
        )
        save_btn.pack(anchor=tk.W, padx=18, pady=(0, 6))
        self._add_camera_panel(left, title="Live Camera", width=220, height=160)

        def render_snapshot(snapshot):
            room = snapshot["room"]
            players = snapshot["players"]
            host_id = room.get("host_id")
            is_host = host_id == self.session_user["id"]
            selected_game = self._get_game_by_id(room.get("game") or GAME_INFO[0]["id"])

            host_name = next((player["name"] for player in players if player["user_id"] == host_id), "Unknown")
            room_meta.config(
                text=(
                    f"Host: {host_name}\n"
                    f"Status: {room['status'].replace('_', ' ').title()}\n"
                    f"Game: {selected_game['name']}\n"
                    f"Duration: {room['duration']} seconds\n"
                    f"Share code: {room['code']}"
                )
            )
            selected_game_var.set(selected_game["name"])
            duration_var.set(str(room["duration"]))

            waiting_state = tk.NORMAL if is_host and room["status"] == "waiting" else tk.DISABLED
            readonly_state = tk.NORMAL if is_host and room["status"] == "waiting" else "readonly"
            game_menu.config(state=waiting_state)
            duration_spin.config(state=readonly_state)
            save_btn.config(state=waiting_state)
            start_btn.config(state=waiting_state)

            for widget in players_frame.winfo_children():
                widget.destroy()

            for idx, player in enumerate(players):
                border = "#58D68D" if player["user_id"] == self.session_user["id"] else "#21262D"
                wrap = tk.Frame(players_frame, bg=border, padx=1, pady=1)
                wrap.pack(fill=tk.X, pady=6)
                card = tk.Frame(wrap, bg="#161B22", padx=14, pady=12)
                card.pack(fill=tk.X)

                suffix = ""
                if player["user_id"] == host_id:
                    suffix += " (Host)"
                if player["user_id"] == self.session_user["id"]:
                    suffix += " (You)"

                tk.Label(
                    card,
                    text=f"{idx + 1}. {player['name']}{suffix}",
                    bg="#161B22",
                    fg="#C9D1D9",
                    font=("Helvetica", 13, "bold"),
                ).pack(anchor=tk.W)
                tk.Label(
                    card,
                    text="READY" if player["is_ready"] else "WAITING",
                    bg="#161B22",
                    fg="#58D68D" if player["is_ready"] else "#F9A825",
                    font=("Helvetica", 10, "bold"),
                ).pack(anchor=tk.W, pady=(4, 0))

            ready_count = sum(1 for player in players if player["is_ready"])
            if room["status"] == "in_progress":
                lobby_status.config(text=f"{selected_game['name']} is starting for everyone in this room.", fg="#58D68D")
                if self.pending_multiplayer_launch != room["code"] and not self.running:
                    self.pending_multiplayer_launch = room["code"]
                    for idx, game in enumerate(GAME_INFO):
                        if game["id"] == selected_game["id"]:
                            self.selected = idx
                            break
                    self.root.after(
                        250,
                        lambda: self._launch_selected(
                            multiplayer_context={"room_code": room["code"], "host_id": host_id}
                        ),
                    )
            else:
                self.pending_multiplayer_launch = None
                lobby_status.config(
                    text=f"{ready_count}/{len(players)} players ready. Host can start once everyone is ready.",
                    fg="#58D68D" if ready_count == len(players) and players else "#8B949E",
                )

        self._stop_lobby_refresh()
        self._run_supabase_action(lambda: team.get_room_snapshot(room_code), render_snapshot, lobby_status)
        self.lobby_refresh_job = self.root.after(3000, refresh_snapshot)

    def _screen_leaderboard(self):
        if not self._require_supabase():
            return

        root = self.root
        hdr = tk.Frame(root, bg="#161B22", height=70)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="Leaderboard", bg="#161B22", fg="#E8402A", font=("Helvetica", 24, "bold")).pack(side=tk.LEFT, padx=20)

        main = tk.Frame(root, bg="#0D1117")
        main.pack(fill=tk.BOTH, expand=True, padx=30, pady=20)

        table = tk.Frame(main, bg="#0D1117")
        table.pack(fill=tk.X, pady=(0, 12))
        headings = ("Player", "Game", "Wins", "Matches", "High Score")
        for col, heading in enumerate(headings):
            tk.Label(
                table,
                text=heading,
                bg="#161B22",
                fg="#C9D1D9",
                font=("Helvetica", 12, "bold"),
                width=16,
                padx=8,
                pady=8,
            ).grid(row=0, column=col, padx=1, pady=1)

        status = tk.Label(main, text="Loading leaderboard...", bg="#0D1117", fg="#8B949E", font=("Helvetica", 12))
        status.pack(pady=8)

        def render(rows):
            if not rows:
                status.config(text="No leaderboard rows yet. They will appear once Supabase has leaderboard data.", fg="#8B949E")
                return

            status.config(text="Top players loaded from Supabase.", fg="#58D68D")
            for idx, row in enumerate(rows, start=1):
                values = (
                    row["player_name"],
                    row["game"].title(),
                    row["wins"],
                    row["matches_played"],
                    row["highest_score"],
                )
                for col, value in enumerate(values):
                    tk.Label(
                        table,
                        text=value,
                        bg="#21262D",
                        fg="#C9D1D9",
                        font=("Helvetica", 11),
                        width=16,
                        padx=8,
                        pady=8,
                    ).grid(row=idx, column=col, padx=1, pady=1)

        self._run_supabase_action(lambda: team.get_leaderboard(limit=12), render, status)
        tk.Button(root, text="< Back", command=lambda: self._goto_screen("home"), font=("Helvetica", 12), bg="#21262D", fg="#C9D1D9").pack(pady=20)

    def _screen_settings(self):
        root = self.root
        hdr = tk.Frame(root, bg="#161B22", height=70)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="Comfort Settings", bg="#161B22", fg="#8B949E", font=("Helvetica", 22, "bold")).pack(side=tk.LEFT, padx=20)

        main = tk.Frame(root, bg="#0D1117")
        main.pack(expand=True, pady=40)

        def on_voice_toggle():
            self.voice_enabled = not self.voice_enabled
            if self.voice_enabled:
                if self.voice_thread is None:
                    self.voice_thread = VoiceThread(self.cmd_q)
                    self.voice_thread.start()
            else:
                if self.voice_thread is not None:
                    self.voice_thread.stop()
                    self.voice_thread = None
            voice_var.set(1 if self.voice_enabled else 0)

        voice_var = tk.IntVar(value=1 if self.voice_enabled else 0)
        tk.Checkbutton(
            main,
            text="Enable Voice Commands",
            variable=voice_var,
            command=on_voice_toggle,
            font=("Helvetica", 14),
            bg="#0D1117",
            fg="#8B949E",
            selectcolor="#21262D",
            activebackground="#161B22",
        ).pack(anchor=tk.W, pady=10, padx=30)

        tk.Button(root, text="< Back", command=lambda: self._goto_screen("home"), font=("Helvetica", 12), bg="#21262D", fg="#C9D1D9").pack(pady=20)

    def _build_ui(self):
        if self.current_screen != "solo":
            return

        root = self.root
        hdr = tk.Frame(root, bg="#161B22", height=70)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="FacePlay", bg="#161B22", fg="#58D68D", font=("Helvetica", 28, "bold")).pack(side=tk.LEFT, padx=20)
        self.status_lbl = tk.Label(hdr, text="Tilt head or say a game name", bg="#161B22", fg="#8B949E", font=("Helvetica", 13))
        self.status_lbl.pack(side=tk.LEFT, padx=20)

        main = tk.Frame(root, bg="#0D1117")
        main.pack(fill=tk.BOTH, expand=True)

        cam_panel = tk.Frame(main, bg="#161B22", width=self.PREVIEW_W)
        cam_panel.pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=10)
        cam_panel.pack_propagate(False)
        tk.Label(cam_panel, text="Camera Preview", bg="#161B22", fg="#8B949E", font=("Helvetica", 10)).pack(pady=5)
        self.cam_lbl = tk.Label(cam_panel, bg="#0D1117")
        self.cam_lbl.pack(pady=5)
        self.cam_preview_size = (self.PREVIEW_W - 20, 210)
        self.dir_lbl = tk.Label(cam_panel, text="Direction: -", bg="#161B22", fg="#58D68D", font=("Helvetica", 11, "bold"))
        self.dir_lbl.pack(pady=5)

        cards_outer = tk.Frame(main, bg="#0D1117")
        cards_outer.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=20)

        tk.Label(cards_outer, text="Select a Game", bg="#0D1117", fg="#C9D1D9", font=("Helvetica", 16, "bold")).pack(anchor=tk.W, pady=(0, 15))

        self.cards_frame = tk.Frame(cards_outer, bg="#0D1117")
        self.cards_frame.pack()

        self.card_widgets = []
        self._build_cards()

        inst = tk.Frame(root, bg="#161B22", height=44)
        inst.pack(fill=tk.X, side=tk.BOTTOM)
        inst.pack_propagate(False)
        hints = 'Say a game name, tilt head left/right to navigate, say "select" or press ENTER to launch'
        tk.Label(inst, text=hints, bg="#161B22", fg="#8B949E", font=("Helvetica", 11)).pack(expand=True)

        root.bind("<Left>", lambda e: self._move_selection(-1) if self.current_screen == "solo" else None)
        root.bind("<Right>", lambda e: self._move_selection(1) if self.current_screen == "solo" else None)
        root.bind("<Return>", lambda e: self._launch_selected() if self.current_screen == "solo" else None)
        root.bind("<KP_Enter>", lambda e: self._launch_selected() if self.current_screen == "solo" else None)

    def _build_cards(self):
        for widget in self.card_widgets:
            widget.destroy()
        self.card_widgets.clear()

        if self.cards_frame is None:
            return

        for idx, game in enumerate(GAME_INFO):
            is_selected = idx == self.selected
            border = game["color"] if is_selected else "#21262D"
            bg = "#161B22"

            outer = tk.Frame(self.cards_frame, bg=border, padx=2 if is_selected else 1, pady=2 if is_selected else 1)
            outer.grid(row=0, column=idx, padx=10, pady=6)

            inner = tk.Frame(outer, bg=bg, width=self.CARD_W, height=self.CARD_H)
            inner.pack()
            inner.pack_propagate(False)

            tk.Label(inner, text=game["emoji"], bg=bg, fg=game["color"], font=("Helvetica", 28, "bold")).pack(pady=(18, 4))
            name_color = game["color"] if is_selected else "#C9D1D9"
            tk.Label(inner, text=game["name"], bg=bg, fg=name_color, font=("Helvetica", 13, "bold"), wraplength=self.CARD_W - 10).pack()
            tk.Label(inner, text=game["desc"], bg=bg, fg="#8B949E", font=("Helvetica", 9), wraplength=self.CARD_W - 16, justify=tk.CENTER).pack(pady=6)

            if is_selected:
                tk.Label(inner, text="SELECTED", bg=bg, fg=game["color"], font=("Helvetica", 9, "bold")).pack(side=tk.BOTTOM, pady=8)

            inner.bind("<Button-1>", lambda e, i=idx: self._click_card(i))
            outer.bind("<Button-1>", lambda e, i=idx: self._click_card(i))
            for child in inner.winfo_children():
                child.bind("<Button-1>", lambda e, i=idx: self._click_card(i))

            self.card_widgets.append(outer)

    def _click_card(self, idx):
        if idx == self.selected:
            self._launch_selected()
        else:
            self.selected = idx
            self._build_cards()

    def _move_selection(self, delta):
        self.selected = (self.selected + delta) % len(GAME_INFO)
        self._build_cards()
        self._set_status(f"Selected: {GAME_INFO[self.selected]['name']}")

    def _select_by_id(self, game_id):
        for idx, game in enumerate(GAME_INFO):
            if game["id"] == game_id:
                self.selected = idx
                self._build_cards()
                self._set_status(f'"{game["name"]}" selected. Say "select" or tilt UP to launch.')
                return

    def _launch_selected(self, multiplayer_context=None):
        if self.running:
            return
        game = GAME_INFO[self.selected]
        self._set_status(f"Launching {game['name']}...")
        self.running = True
        self.active_multiplayer_context = multiplayer_context
        self.root.after(200, lambda: self._do_launch(game))

    def _do_launch(self, game):
        self.cam_thread.release_camera()
        time.sleep(0.4)

        python = sys.executable
        try:
            game_proc = subprocess.Popen([python, game["script"]], cwd=os.path.dirname(game["script"]))
        except Exception as exc:
            print(f"[Launcher] Failed to launch game: {exc}")
            self.running = False
            self.active_multiplayer_context = None
            return

        try:
            ctrl_proc = subprocess.Popen([python, MAIN_PY, "--skip-launcher", "--mode", game["id"]], cwd=BASE_DIR)
        except Exception as exc:
            print(f"[Launcher] Failed to launch controller: {exc}")
            game_proc.terminate()
            self.running = False
            self.active_multiplayer_context = None
            return

        self.root.withdraw()
        MonitorThread(game_proc, lambda: self._on_game_exit(game_proc, ctrl_proc)).start()

    def _on_game_exit(self, game_proc, ctrl_proc):
        try:
            ctrl_proc.terminate()
        except Exception:
            pass

        if self.active_multiplayer_context and self.session_user:
            try:
                host_id = self.active_multiplayer_context.get("host_id")
                room_code = self.active_multiplayer_context.get("room_code")
                if room_code and host_id == self.session_user["id"]:
                    team.reset_room_after_match(room_code, self.session_user["id"])
            except Exception as exc:
                print(f"[Launcher] Failed to reset room after match: {exc}")

        self.cam_thread = CameraThread(self.frame_q, self.dir_q)
        self.cam_thread.start()
        self.running = False

        room_code = None
        if self.active_multiplayer_context:
            room_code = self.active_multiplayer_context.get("room_code")
        self.active_multiplayer_context = None

        self.root.after(500, lambda: self._restore_launcher(room_code))

    def _restore_launcher(self, room_code=None):
        self.root.deiconify()
        if room_code and self.session_room_code == room_code:
            self._goto_screen("lobby", room_code=room_code)
        else:
            self._goto_screen("home")

    def _update_loop(self):
        if not self.running:
            self._process_frame()
            self._process_voice_commands()
        if not self.running and self.current_screen in {"solo", "startup", "home", "friends_menu"}:
            self._process_direction()
        self.root.after(50, self._update_loop)

    def _process_frame(self):
        if self.cam_lbl is None:
            return
        try:
            img = self.frame_q.get_nowait()
            img = img.resize(self.cam_preview_size)
            photo = ImageTk.PhotoImage(img)
            self.cam_lbl.configure(image=photo)
            self.cam_lbl._image = photo
        except queue.Empty:
            pass
        except Exception as e:
            print(f"[Launcher] Frame update failed: {e}")

    def _process_direction(self):
        if self.dir_lbl is None:
            if self.current_screen not in {"startup", "home", "friends_menu"}:
                return

        directions = []
        while True:
            try:
                directions.append(self.dir_q.get_nowait())
            except queue.Empty:
                break

        if not directions:
            return

        from collections import Counter

        dominant = Counter(directions).most_common(1)[0][0]
        now = time.time()
        if dominant != "CENTER" and dominant != self.last_dir:
            if now - self.last_dir_t > 0.6:
                self.last_dir = dominant
                self.last_dir_t = now
                if self.dir_lbl is not None:
                    self.dir_lbl.configure(text=f"Direction: {dominant}")
                if self.current_screen == "solo":
                    if dominant == "LEFT":
                        self._move_selection(-1)
                    elif dominant == "RIGHT":
                        self._move_selection(1)
                    elif dominant == "UP":
                        self._launch_selected()
                elif self.current_screen in {"startup", "home", "friends_menu"}:
                    if dominant == "LEFT":
                        self._move_menu_selection(-1)
                    elif dominant in {"RIGHT", "DOWN"}:
                        self._move_menu_selection(1)
                    elif dominant == "UP":
                        self._activate_menu_selection()
        elif dominant == "CENTER":
            self.last_dir = "CENTER"

    def _process_voice_commands(self):
        while True:
            try:
                cmd, data = self.cmd_q.get_nowait()
                if cmd == "select" and data:
                    self._select_by_id(data)
                elif cmd == "action":
                    if data == "continue" and self.current_screen == "startup":
                        self._goto_screen("home")
                    elif data == "solo":
                        self._goto_screen("solo")
                    elif data == "friends_menu":
                        self._goto_screen("friends_menu")
                    elif data == "leaderboard":
                        self._goto_screen("leaderboard")
                    elif data == "settings":
                        self._goto_screen("settings")
                    elif data == "create_room" and self.current_screen == "friends_menu":
                        self._goto_screen("create_room")
                    elif data == "join_room" and self.current_screen == "friends_menu":
                        self._goto_screen("join_room")
                    elif data == "back":
                        if self.current_screen == "friends_menu":
                            self._goto_screen("home")
                        elif self.current_screen in {"create_room", "join_room"}:
                            self._goto_screen("friends_menu")
                elif cmd == "confirm":
                    if self.current_screen == "solo":
                        self._launch_selected()
                    elif self.current_screen in {"startup", "home", "friends_menu"}:
                        self._activate_menu_selection()
            except queue.Empty:
                break

    def _on_close(self):
        self._stop_lobby_refresh()
        self.cam_thread.stop()
        if self.voice_thread is not None:
            self.voice_thread.stop()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = FacePlayLauncher()
    app.run()
