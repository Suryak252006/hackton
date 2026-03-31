"""
main.py — FacePlay Face Controller
Runs alongside the game process. Reads webcam, detects facial gestures,
and injects keyboard events into the target game window.

Usage (from launcher):
    python main.py --skip-launcher --mode <flappy|mario|snake|pacman|snakeladders>
"""

import cv2
import mediapipe as mp
import numpy as np
import time
import sys
import argparse
import threading
import queue
import os
import platform

# ── platform-specific input ──────────────────────────────────────────────────
IS_WINDOWS = platform.system() == 'Windows'

if IS_WINDOWS:
    import ctypes
    import ctypes.wintypes
    import pyautogui
    pyautogui.FAILSAFE = False
    pyautogui.PAUSE = 0

    user32 = ctypes.windll.user32
    WM_KEYDOWN = 0x0100
    WM_KEYUP   = 0x0101
    VK = {
        'space': 0x20, 'left': 0x25, 'up': 0x26, 'right': 0x27, 'down': 0x28,
        'shift': 0xA0, 'p': 0x50, 'd': 0x44, 's': 0x53, 'g': 0x47, 'enter': 0x0D,
        'r': 0x52, 'q': 0x51, 'escape': 0x1B,
    }
else:
    print('[main] WARNING: Non-Windows platform — key injection disabled.')

from head_model import HeadDirectionModel

# ── MediaPipe ────────────────────────────────────────────────────────────────
mp_face_mesh = mp.solutions.face_mesh
mp_drawing   = mp.solutions.drawing_utils

# ── EAR landmark indices ─────────────────────────────────────────────────────
LEFT_EYE_IDX  = [362, 385, 387, 263, 373, 380]
RIGHT_EYE_IDX = [33,  160, 158,  133, 153, 144]
LEFT_BROW_IDX  = [336, 296, 334, 293, 300]
LEFT_BROW_BASE = [384, 398, 362]
RIGHT_BROW_IDX = [107, 66, 105, 63, 70]
RIGHT_BROW_BASE= [156, 124, 133]

# ── Per-game control config ───────────────────────────────────────────────────
#  Keys used by each game (must match the game's own key handlers)
GAME_KEYS = {
    'flappy': {
        'blink':         [('space', 'tap')],
        'eyebrow_tap':   [('space', 'tap')],
    },
    'mario': {
        'head_LEFT':     [('left',  'hold')],
        'head_RIGHT':    [('right', 'hold')],
        'head_UP':       [],
        'head_DOWN':     [],
        'eyebrow_hold':  [('up',    'hold')],
        'eyebrow_tap':   [('up',    'tap')],
        'blink':         [('shift', 'tap')],
        'wink_left':     [('p',     'tap')],
        'combined_UP_LEFT':  [('left',  'hold'), ('up', 'hold')],
        'combined_UP_RIGHT': [('right', 'hold'), ('up', 'hold')],
    },
    'snake': {
        'head_LEFT':     [('left',  'tap')],
        'head_RIGHT':    [('right', 'tap')],
        'head_UP':       [('up',    'tap')],
        'head_DOWN':     [('down',  'tap')],
        'blink':         [('d',     'tap')],
        'eyebrow_hold':  [('s',     'hold')],
    },
    'pacman': {
        'head_LEFT':     [('left',  'hold')],
        'head_RIGHT':    [('right', 'hold')],
        'head_UP':       [('up',    'hold')],
        'head_DOWN':     [('down',  'hold')],
        'eyebrow_hold':  [('g',     'hold')],
        'blink':         [('r',     'tap')],
        'blink_3s':      [('q',     'tap')],
    },
    'snakeladders': {
        'head_UP':       [('up',    'tap')],
        'blink':         [('space', 'tap')],
        'eyebrow_tap':   [('enter', 'tap')],
    },
}

VOICE_PAUSE_GAMES  = {'mario', 'snake', 'pacman', 'snakeladders'}
PAUSE_KEY          = 'p'
RESUME_KEY         = 'p'


# ══════════════════════════════════════════════════════════════════════════════
#  Helpers
# ══════════════════════════════════════════════════════════════════════════════

def ear(landmarks, eye_idx, w, h):
    """Eye Aspect Ratio for blink detection."""
    pts = [(int(landmarks[i].x * w), int(landmarks[i].y * h)) for i in eye_idx]
    A = np.linalg.norm(np.array(pts[1]) - np.array(pts[5]))
    B = np.linalg.norm(np.array(pts[2]) - np.array(pts[4]))
    C = np.linalg.norm(np.array(pts[0]) - np.array(pts[3]))
    return (A + B) / (2.0 * C + 1e-6)


def brow_height(landmarks, brow_idx, base_idx, w, h):
    """Average vertical distance from brow landmarks to eye-base landmarks."""
    brow_ys = [landmarks[i].y * h for i in brow_idx]
    base_ys = [landmarks[i].y * h for i in base_idx]
    return np.mean(base_ys) - np.mean(brow_ys)  # positive = brow is above base


def find_window_by_title(title_fragment):
    """Find a window handle containing the given string in its title (Windows)."""
    if not IS_WINDOWS:
        return None
    result = ctypes.c_ulong(0)

    def enum_cb(hwnd, lp):
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        if title_fragment.lower() in buf.value.lower():
            result.value = hwnd
        return True

    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_ulong, ctypes.c_ulong)
    user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
    return result.value if result.value else None


def post_key(hwnd, vk_code, down=True):
    """Send WM_KEYDOWN / WM_KEYUP to a window handle (Flappy Bird path)."""
    if not IS_WINDOWS or not hwnd:
        return
    msg = WM_KEYDOWN if down else WM_KEYUP
    user32.PostMessageW(hwnd, msg, vk_code, 0)


# ══════════════════════════════════════════════════════════════════════════════
#  Key Injector
# ══════════════════════════════════════════════════════════════════════════════

class KeyInjector:
    def __init__(self, mode):
        self.mode = mode
        self.use_post = (mode == 'flappy')
        self.hwnd     = None
        self._held    = set()

    def find_target_window(self):
        titles = {
            'flappy': 'Flappy', 'mario': 'Mario', 'snake': 'Snake', 'pacman': 'Pac', 'snakeladders': 'Snake & Ladders'
        }
        title = titles.get(self.mode, '')
        if title and IS_WINDOWS:
            self.hwnd = find_window_by_title(title)

    def _press(self, key):
        if not IS_WINDOWS:
            return
        if self.use_post and self.hwnd:
            post_key(self.hwnd, VK.get(key, 0), True)
        else:
            pyautogui.keyDown(key)
        self._held.add(key)

    def _release(self, key):
        if not IS_WINDOWS:
            return
        if self.use_post and self.hwnd:
            post_key(self.hwnd, VK.get(key, 0), False)
        else:
            pyautogui.keyUp(key)
        self._held.discard(key)

    def tap(self, key, duration=0.05):
        self._press(key)
        time.sleep(duration)
        self._release(key)

    def hold(self, key):
        if key not in self._held:
            self._press(key)

    def release(self, key):
        if key in self._held:
            self._release(key)

    def release_all(self):
        for k in list(self._held):
            self._release(k)


# ══════════════════════════════════════════════════════════════════════════════
#  Calibration
# ══════════════════════════════════════════════════════════════════════════════

CALIBRATION_STEPS = [
    ('NEUTRAL',   'Look straight at the camera. Hold still.',    3.0),
    ('BLINK',     'Blink both eyes FULLY. Do it twice.',         3.0),
    ('WINK LEFT', 'Wink your LEFT eye only.',                    2.5),
    ('WINK RIGHT','Wink your RIGHT eye only.',                   2.5),
    ('BROW UP',   'Raise BOTH eyebrows as high as you can.',     2.5),
]


def run_calibration(cap, face_mesh, w, h):
    """Five-step calibration. Returns threshold dict."""
    print('[Calibration] Starting...')

    readings = {
        'neutral_ear_left':  [],
        'neutral_ear_right': [],
        'blink_ear':         [],
        'wink_left_ear':     [],
        'wink_right_ear':    [],
        'brow_neutral':      [],
        'brow_up':           [],
    }

    OVERLAY_ALPHA = 0.55

    for step_idx, (name, instruction, duration) in enumerate(CALIBRATION_STEPS):
        start = time.time()
        print(f'  Step {step_idx + 1}/{len(CALIBRATION_STEPS)}: {name} — {instruction}')

        while time.time() - start < duration:
            ret, frame = cap.read()
            if not ret:
                continue
            frame = cv2.flip(frame, 1)
            rgb   = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = face_mesh.process(rgb)

            # HUD overlay
            overlay = frame.copy()
            cv2.rectangle(overlay, (0, 0), (w, h), (15, 15, 35), -1)
            cv2.addWeighted(overlay, OVERLAY_ALPHA, frame, 1 - OVERLAY_ALPHA, 0, frame)

            progress = (time.time() - start) / duration
            bar_w = int(w * progress)
            cv2.rectangle(frame, (20, h - 30), (20 + bar_w, h - 10), (50, 220, 120), -1)
            cv2.rectangle(frame, (20, h - 30), (w - 20, h - 10), (255, 255, 255), 1)

            step_text = f'Step {step_idx + 1} / {len(CALIBRATION_STEPS)}: {name}'
            cv2.putText(frame, step_text, (20, 40),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (100, 220, 255), 2)
            cv2.putText(frame, instruction, (20, 80),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)

            if results.multi_face_landmarks:
                lm = results.multi_face_landmarks[0].landmark
                el = ear(lm, LEFT_EYE_IDX, w, h)
                er = ear(lm, RIGHT_EYE_IDX, w, h)
                bl = brow_height(lm, LEFT_BROW_IDX,  LEFT_BROW_BASE,  w, h)
                br = brow_height(lm, RIGHT_BROW_IDX, RIGHT_BROW_BASE, w, h)

                cv2.putText(frame,
                            f'EAR L={el:.3f}  R={er:.3f}  Brow={bl:.1f}',
                            (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                            (200, 200, 200), 1)

                t = time.time() - start
                if t > 0.8:  # skip first 0.8 s settling time
                    if step_idx == 0:   # NEUTRAL
                        readings['neutral_ear_left'].append(el)
                        readings['neutral_ear_right'].append(er)
                        readings['brow_neutral'].append((bl + br) / 2)
                    elif step_idx == 1: # BLINK
                        readings['blink_ear'].append(min(el, er))
                    elif step_idx == 2: # WINK LEFT
                        readings['wink_left_ear'].append(el)
                    elif step_idx == 3: # WINK RIGHT
                        readings['wink_right_ear'].append(er)
                    elif step_idx == 4: # BROW UP
                        readings['brow_up'].append((bl + br) / 2)

                cv2.circle(frame, (w - 30, 30), 10, (0, 220, 0), -1)
            else:
                cv2.circle(frame, (w - 30, 30), 10, (0, 60, 220), -1)

            cv2.imshow('FacePlay Calibration', frame)
            if cv2.waitKey(1) & 0xFF == 27:
                sys.exit(0)

        # Brief pause between steps
        cv2.putText(frame, 'Ready for next step...', (20, 160),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (100, 255, 100), 1)
        cv2.imshow('FacePlay Calibration', frame)
        cv2.waitKey(500)

    cv2.destroyAllWindows()

    def safe_mean(lst, default):
        return float(np.mean(lst)) if lst else default

    neutral_el = safe_mean(readings['neutral_ear_left'],  0.28)
    neutral_er = safe_mean(readings['neutral_ear_right'], 0.28)
    blink_ear  = safe_mean(readings['blink_ear'],         0.15)
    wink_l     = safe_mean(readings['wink_left_ear'],     0.18)
    wink_r     = safe_mean(readings['wink_right_ear'],    0.18)
    brow_n     = safe_mean(readings['brow_neutral'],      20.0)
    brow_up    = safe_mean(readings['brow_up'],           35.0)

    thresholds = {
        'neutral_ear_left':  neutral_el,
        'neutral_ear_right': neutral_er,
        'blink_threshold':   blink_ear + (neutral_el - blink_ear) * 0.5,
        'wink_left_thresh':  wink_l    + (neutral_el - wink_l)    * 0.5,
        'wink_right_thresh': wink_r    + (neutral_er - wink_r)    * 0.5,
        'brow_neutral':      brow_n,
        'brow_raise_thresh': brow_n    + (brow_up - brow_n)       * 0.5,
    }
    print(f'[Calibration] Done: {thresholds}')
    return thresholds


# ══════════════════════════════════════════════════════════════════════════════
#  Voice Thread (in-game pause/resume)
# ══════════════════════════════════════════════════════════════════════════════

class VoiceThread(threading.Thread):
    def __init__(self, mode, injector):
        super().__init__(daemon=True)
        self.mode     = mode
        self.injector = injector
        self._stop    = threading.Event()

    def run(self):
        if self.mode not in VOICE_PAUSE_GAMES:
            return
        try:
            import speech_recognition as sr
            r   = sr.Recognizer()
            mic = sr.Microphone()
            r.energy_threshold = 300
            r.dynamic_energy_threshold = True
            with mic as source:
                r.adjust_for_ambient_noise(source, duration=1)
            print('[Voice] Listening for pause/resume...')
            while not self._stop.is_set():
                try:
                    with mic as source:
                        audio = r.listen(source, timeout=3, phrase_time_limit=2)
                    text = r.recognize_google(audio).lower()
                    print(f'[Voice] Heard: {text}')
                    if 'pause' in text:
                        self.injector.tap(PAUSE_KEY)
                    elif 'resume' in text:
                        self.injector.tap(RESUME_KEY)
                except sr.WaitTimeoutError:
                    pass
                except sr.UnknownValueError:
                    pass
                except Exception as e:
                    print(f'[Voice] Error: {e}')
                    time.sleep(2)
        except Exception as e:
            print(f'[Voice] Thread failed to start: {e}')

    def stop(self):
        self._stop.set()


# ══════════════════════════════════════════════════════════════════════════════
#  Gesture Controller
# ══════════════════════════════════════════════════════════════════════════════

class GestureController:
    def __init__(self, mode, thresholds, injector, head_model):
        self.mode       = mode
        self.thr        = thresholds
        self.inj        = injector
        self.head_model = head_model
        self.keys       = GAME_KEYS.get(mode, {})

        # State
        self.blink_start      = None
        self.blink_active     = False
        self.eyebrow_active   = False
        self.wink_l_active    = False
        self.wink_r_active    = False
        self.last_head_dir    = 'CENTER'
        self.held_keys        = set()
        self.face_lost_time   = None
        self.paused_for_loss  = False

        # Debounce
        self.blink_cooldown   = 0.4
        self.last_blink_t     = 0

    def update(self, landmarks, w, h, face_present):
        now = time.time()
        keys = self.keys

        # ── Auto-pause on face loss ──────────────────────────────────────────
        if not face_present:
            if self.face_lost_time is None:
                self.face_lost_time = now
            elif now - self.face_lost_time > 3.0 and not self.paused_for_loss:
                if self.mode in VOICE_PAUSE_GAMES:
                    self.inj.tap(PAUSE_KEY)
                    self.paused_for_loss = True
                    print('[Gesture] Auto-paused (face lost)')
            self.inj.release_all()
            return

        if self.face_lost_time is not None:
            if self.paused_for_loss:
                self.inj.tap(RESUME_KEY)
                self.paused_for_loss = False
                print('[Gesture] Auto-resumed (face returned)')
            self.face_lost_time = None

        lm = landmarks

        # ── Compute signals ──────────────────────────────────────────────────
        el      = ear(lm, LEFT_EYE_IDX,  w, h)
        er      = ear(lm, RIGHT_EYE_IDX, w, h)
        bl_h    = brow_height(lm, LEFT_BROW_IDX,  LEFT_BROW_BASE,  w, h)
        br_h    = brow_height(lm, RIGHT_BROW_IDX, RIGHT_BROW_BASE, w, h)
        avg_brow = (bl_h + br_h) / 2

        blink_thresh = self.thr['blink_threshold']
        wink_l_t     = self.thr['wink_left_thresh']
        wink_r_t     = self.thr['wink_right_thresh']
        brow_raise_t = self.thr['brow_raise_thresh']

        both_closed  = el < blink_thresh and er < blink_thresh
        wink_left    = el < wink_l_t  and er > self.thr['neutral_ear_right'] * 0.75
        wink_right   = er < wink_r_t  and el > self.thr['neutral_ear_left']  * 0.75
        brow_raised  = avg_brow > brow_raise_t

        head_dir = self.head_model.predict(lm)

        # ── Eyebrow ──────────────────────────────────────────────────────────
        if brow_raised:
            if not self.eyebrow_active:
                self.eyebrow_active = True
                for key, ktype in keys.get('eyebrow_tap', []):
                    if ktype == 'tap':
                        self.inj.tap(key)
            for key, ktype in keys.get('eyebrow_hold', []):
                if ktype == 'hold':
                    self.inj.hold(key)
        else:
            if self.eyebrow_active:
                self.eyebrow_active = False
            for key, ktype in keys.get('eyebrow_hold', []):
                if ktype == 'hold':
                    self.inj.release(key)

        # ── Blink ─────────────────────────────────────────────────────────
        if both_closed and not wink_left and not wink_right:
            if self.blink_start is None:
                self.blink_start = now
            held_sec = now - self.blink_start

            # 3-second hold (Pac-Man quit)
            if held_sec >= 3.0 and not self.blink_active:
                for key, ktype in keys.get('blink_3s', []):
                    self.inj.tap(key)
                self.blink_active = True  # prevent repeat
                print('[Gesture] 3-second blink hold — quit')
        else:
            if self.blink_start is not None:
                held = now - self.blink_start
                if held < 3.0 and now - self.last_blink_t > self.blink_cooldown:
                    # Regular blink tap
                    for key, ktype in keys.get('blink', []):
                        if ktype == 'tap':
                            self.inj.tap(key)
                    self.last_blink_t = now
            self.blink_start  = None
            self.blink_active = False

        # ── Wink left ────────────────────────────────────────────────────────
        if wink_left and not self.wink_l_active:
            self.wink_l_active = True
            for key, ktype in keys.get('wink_left', []):
                if ktype == 'tap':
                    self.inj.tap(key)
        elif not wink_left:
            self.wink_l_active = False

        # ── Wink right ───────────────────────────────────────────────────────
        if wink_right and not self.wink_r_active:
            self.wink_r_active = True
            for key, ktype in keys.get('wink_right', []):
                if ktype == 'tap':
                    self.inj.tap(key)
        elif not wink_right:
            self.wink_r_active = False

        # ── Head direction ───────────────────────────────────────────────────
        prev_dir = self.last_head_dir
        self.last_head_dir = head_dir

        # Release old held direction keys
        if prev_dir != head_dir and prev_dir != 'CENTER':
            prev_key = f'head_{prev_dir}'
            for key, ktype in keys.get(prev_key, []):
                if ktype == 'hold':
                    self.inj.release(key)
            # combined direction releases
            for combo in ['combined_UP_LEFT', 'combined_UP_RIGHT']:
                for key, ktype in keys.get(combo, []):
                    if ktype == 'hold':
                        self.inj.release(key)

        # Apply new direction
        if head_dir != 'CENTER':
            dir_key = f'head_{head_dir}'
            # Check for combined UP + horizontal
            if head_dir in ('LEFT', 'RIGHT') and brow_raised:
                combo = f'combined_UP_{head_dir}'
                if combo in keys:
                    for key, ktype in keys[combo]:
                        if ktype == 'hold':
                            self.inj.hold(key)
                    dir_key = None  # handled by combo

            if dir_key and dir_key in keys:
                for key, ktype in keys[dir_key]:
                    if ktype == 'tap' and head_dir != prev_dir:
                        self.inj.tap(key)
                    elif ktype == 'hold':
                        self.inj.hold(key)
        else:
            # Release all directional holds
            for d in ('LEFT', 'RIGHT', 'UP', 'DOWN'):
                for key, ktype in keys.get(f'head_{d}', []):
                    if ktype == 'hold':
                        self.inj.release(key)


# ══════════════════════════════════════════════════════════════════════════════
#  Main
# ══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description='FacePlay Face Controller')
    parser.add_argument('--skip-launcher', action='store_true')
    parser.add_argument('--mode', default='snake',
                        choices=['flappy', 'mario', 'snake', 'pacman', 'snakeladders'])
    args = parser.parse_args()

    mode = args.mode
    print(f'[main] Starting in mode: {mode}')

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print('[main] ERROR: Cannot open webcam.')
        sys.exit(1)

    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  480)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
    cap.set(cv2.CAP_PROP_FPS, 20)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    head_model = HeadDirectionModel()
    injector   = KeyInjector(mode)

    with mp_face_mesh.FaceMesh(
        max_num_faces=1,
        refine_landmarks=True,
        min_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    ) as face_mesh:

        # ── Calibration ──────────────────────────────────────────────────────
        thresholds = run_calibration(cap, face_mesh, w, h)

        # ── Find game window (for PostMessageW) ──────────────────────────────
        time.sleep(1.0)
        injector.find_target_window()

        # ── Voice thread ─────────────────────────────────────────────────────
        voice = VoiceThread(mode, injector)
        voice.start()

        controller = GestureController(mode, thresholds, injector, head_model)

        print('[main] Gesture loop running. Press ESC in webcam window to quit.')

        # Minimal HUD window
        cv2.namedWindow('FacePlay Controller', cv2.WINDOW_NORMAL)
        cv2.resizeWindow('FacePlay Controller', 320, 240)

        try:
            while True:
                ret, frame = cap.read()
                if not ret:
                    time.sleep(0.01)
                    continue

                frame = cv2.flip(frame, 1)
                small = cv2.resize(frame, (320, 240))
                rgb   = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                res   = face_mesh.process(rgb)

                face_present = bool(res.multi_face_landmarks)

                if face_present:
                    lm = res.multi_face_landmarks[0].landmark
                    controller.update(lm, w, h, True)

                    # Draw minimal landmark dots on HUD
                    for idx in [4, 33, 263, 152, 10]:
                        px = int(lm[idx].x * 320)
                        py = int(lm[idx].y * 240)
                        cv2.circle(small, (px, py), 2, (0, 255, 120), -1)

                    dir_label = head_model.predict(lm)
                    el = ear(lm, LEFT_EYE_IDX, w, h)
                    er = ear(lm, RIGHT_EYE_IDX, w, h)
                    cv2.putText(small, f'{mode.upper()} | {dir_label}',
                                (5, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                                (50, 255, 150), 1)
                    cv2.putText(small, f'EAR L={el:.2f} R={er:.2f}',
                                (5, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.4,
                                (200, 200, 200), 1)
                else:
                    controller.update(None, w, h, False)
                    cv2.putText(small, 'NO FACE', (100, 120),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 60, 220), 2)

                cv2.imshow('FacePlay Controller', small)
                key = cv2.waitKey(1) & 0xFF
                if key == 27:  # ESC
                    break

        except KeyboardInterrupt:
            pass
        finally:
            voice.stop()
            injector.release_all()
            cap.release()
            cv2.destroyAllWindows()
            print('[main] Exited cleanly.')


if __name__ == '__main__':
    main()
