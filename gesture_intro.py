import cv2
import numpy as np
import time
import platform
import os, hashlib, threading
from dataclasses import dataclass
from collections import deque

# ===================== TTS (gTTS Indonesia) =====================
USE_TTS = True
TTS_LANG = "id"
GTTS_CACHE_DIR = "gtts_cache"
_tts_lock = threading.Lock()
_tts_thread = None
_last_speak_ts = 0.0
SPEAK_COOLDOWN_SEC = 0.6


def _safe_filename(text: str) -> str:
    os.makedirs(GTTS_CACHE_DIR, exist_ok=True)
    h = hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]
    return os.path.join(GTTS_CACHE_DIR, f"id_{h}.mp3")

def _play_mp3(path: str):
    try:
        from playsound import playsound
        playsound(path)
    except Exception:
        try:
            os.startfile(os.path.abspath(path))
        except Exception as e:
            print("[TTS] Gagal memutar audio:", e)

def tts_cache(text: str):
    if not text:
        return
    path = _safe_filename(text)
    if not os.path.isfile(path):
        try:
            from gtts import gTTS
            gTTS(text, lang=TTS_LANG).save(path)
        except Exception as e:
            print("[TTS] gTTS cache gagal:", e)

def speak(text: str):
    global _tts_thread, _last_speak_ts
    if not USE_TTS:
        return
    text = (text or "").strip()
    if not text:
        return
    now = time.time()
    if now - _last_speak_ts < SPEAK_COOLDOWN_SEC:
        return
    with _tts_lock:
        if _tts_thread is not None and _tts_thread.is_alive():
            return
    mp3_path = _safe_filename(text)
    if not os.path.isfile(mp3_path):
        try:
            from gtts import gTTS
            gTTS(text, lang=TTS_LANG).save(mp3_path)
        except Exception as e:
            print("[TTS] gTTS gagal:", e)
            return
    th = threading.Thread(target=_play_mp3, args=(mp3_path,), daemon=True)
    th.start()
    with _tts_lock:
        _tts_thread = th
    _last_speak_ts = now

# ===================== VISUAL / GESTURE =====================
TARGET_W, TARGET_H = 960, 540
PROCESS_EVERY_N = 2
DRAW_LANDMARKS = True
RELEASE_N = 4
ZONE_STABLE_N = 5
MIN_HAND_SIZE = 0.10


# ===== MediaPipe Hands Setup =====
try:
    import mediapipe as mp
except ImportError as e:
    raise SystemExit("Module 'mediapipe' not found. Install with: pip install mediapipe") from e

mp_hands = mp.solutions.hands
mp_drawing = mp.solutions.drawing_utils
mp_drawing_styles = mp.solutions.drawing_styles

WRIST = 0
THUMB_CMC, THUMB_MCP, THUMB_IP, THUMB_TIP = 1, 2, 3, 4
INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP = 5, 6, 7, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP = 9, 10, 11, 12
RING_MCP, RING_PIP, RING_DIP, RING_TIP = 13, 14, 15, 16
PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP = 17, 18, 19, 20

# ---------- helpers ----------
def _to_np(landmark):
    return np.array([landmark.x, landmark.y, landmark.z], dtype=np.float32)

def _to_xy(lm):
    return np.array([lm.x, lm.y], dtype=np.float32)

def angle_abc(a, b, c, eps=1e-6):
    ba = a - b; bc = c - b
    nba = ba / (np.linalg.norm(ba) + eps)
    nbc = bc / (np.linalg.norm(bc) + eps)
    dot = np.clip(np.dot(nba, nbc), -1.0, 1.0)
    return float(np.degrees(np.arccos(dot)))

def hand_bbox_and_size(lmks):
    xs = [lm.x for lm in lmks.landmark]
    ys = [lm.y for lm in lmks.landmark]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    diag = np.hypot(max_x - min_x, max_y - min_y)
    return (min_x, min_y, max_x, max_y), max(diag, 1e-3)

def tip_dist_ratio(lmks, idx1, idx2, hand_size):
    p1 = _to_xy(lmks.landmark[idx1]); p2 = _to_xy(lmks.landmark[idx2])
    return np.linalg.norm(p1 - p2) / (hand_size + 1e-6)

def ext_ratio(lmks, tip_idx, mcp_idx, hand_size):
    tip = _to_xy(lmks.landmark[tip_idx]); mcp = _to_xy(lmks.landmark[mcp_idx])
    return float(np.linalg.norm(tip - mcp) / (hand_size + 1e-6))

def thumb_dir_up(lmks, up_thresh=-0.35):
    wrist = _to_xy(lmks.landmark[WRIST]); ttip = _to_xy(lmks.landmark[THUMB_TIP])
    vy = ( (ttip - wrist) / (np.linalg.norm(ttip - wrist) + 1e-6) )[1]
    return vy < up_thresh

def thumb_dir_down(lmks, down_thresh=0.35):
    wrist = _to_xy(lmks.landmark[WRIST]); ttip = _to_xy(lmks.landmark[THUMB_TIP])
    vy = ( (ttip - wrist) / (np.linalg.norm(ttip - wrist) + 1e-6) )[1]
    return vy > down_thresh

def in_chest_zone(lmks, cx=0.50, cy=0.60, tol_x=0.15, tol_y=0.17):
    tip = _to_xy(lmks.landmark[INDEX_TIP])
    return (abs(float(tip[0]) - cx) <= tol_x) and (abs(float(tip[1]) - cy) <= tol_y)

@dataclass
class FingerState:
    thumb: bool
    index: bool
    middle: bool
    ring: bool
    pinky: bool

def get_finger_states(lmks):  # tidak dipakai di rule inti, tetap disediakan
    def finger_open(mcp,pip,dip,tip):
        a=_to_np(lmks.landmark[mcp]); b=_to_np(lmks.landmark[pip])
        c=_to_np(lmks.landmark[dip]); d=_to_np(lmks.landmark[tip])
        return (angle_abc(a,b,c)>=170.0 and angle_abc(b,c,d)>=170.0)
    return FingerState(
        thumb = (angle_abc(_to_np(lmks.landmark[THUMB_CMC]),
                           _to_np(lmks.landmark[THUMB_MCP]),
                           _to_np(lmks.landmark[THUMB_IP]))>=168.0 and
                 angle_abc(_to_np(lmks.landmark[THUMB_MCP]),
                           _to_np(lmks.landmark[THUMB_IP]),
                           _to_np(lmks.landmark[THUMB_TIP]))>=168.0),
        index = finger_open(INDEX_MCP,INDEX_PIP,INDEX_DIP,INDEX_TIP),
        middle= finger_open(MIDDLE_MCP,MIDDLE_PIP,MIDDLE_DIP,MIDDLE_TIP),
        ring  = finger_open(RING_MCP,RING_PIP,RING_DIP,RING_TIP),
        pinky = finger_open(PINKY_MCP,PINKY_PIP,PINKY_DIP,PINKY_TIP),
    )

# ======= Open/Closed robust (gabung ekstensi + sudut) =======
OPEN_EXT = 0.48
OPEN_ANG = 165.0
CLOSED_EXT = 0.40
CLOSED_ANG = 160.0

# --- Thumb (ibu jari) khusus ---
THUMB_OPEN_EXT   = 0.50
THUMB_OPEN_ANG   = 160.0
THUMB_CLOSED_EXT = 0.46
THUMB_CLOSED_ANG = 155.0

# Ambang longgar untuk FIVE (ring & pinky biasanya kurang lurus)
OPEN_EXT_LOOSE = 0.44
OPEN_ANG_LOOSE = 158.0

# Ibu jari untuk FIVE boleh sedikit lebih pendek
THUMB_OPEN_EXT_FIVE = 0.44

def is_open_finger_loose(lmks, mcp,pip,dip,tip, hand_size):
    ext = ext_ratio(lmks, tip, mcp, hand_size)
    a1 = angle_abc(_to_np(lmks.landmark[mcp]), _to_np(lmks.landmark[pip]), _to_np(lmks.landmark[dip]))
    a2 = angle_abc(_to_np(lmks.landmark[pip]), _to_np(lmks.landmark[dip]), _to_np(lmks.landmark[tip]))
    return (ext >= OPEN_EXT_LOOSE) or (a1 >= OPEN_ANG_LOOSE and a2 >= OPEN_ANG_LOOSE)


def is_thumb_open(lmks, hand_size):
    ext = ext_ratio(lmks, THUMB_TIP, THUMB_MCP, hand_size)
    a1 = angle_abc(_to_np(lmks.landmark[THUMB_CMC]), _to_np(lmks.landmark[THUMB_MCP]), _to_np(lmks.landmark[THUMB_IP]))
    a2 = angle_abc(_to_np(lmks.landmark[THUMB_MCP]), _to_np(lmks.landmark[THUMB_IP]), _to_np(lmks.landmark[THUMB_TIP]))
    return (ext >= THUMB_OPEN_EXT) or (a1 >= THUMB_OPEN_ANG and a2 >= THUMB_OPEN_ANG)

def is_thumb_closed(lmks, hand_size):
    ext = ext_ratio(lmks, THUMB_TIP, THUMB_MCP, hand_size)
    a1 = angle_abc(_to_np(lmks.landmark[THUMB_CMC]), _to_np(lmks.landmark[THUMB_MCP]), _to_np(lmks.landmark[THUMB_IP]))
    a2 = angle_abc(_to_np(lmks.landmark[THUMB_MCP]), _to_np(lmks.landmark[THUMB_IP]), _to_np(lmks.landmark[THUMB_TIP]))
    return (ext <= THUMB_CLOSED_EXT) and (a1 <= THUMB_CLOSED_ANG or a2 <= THUMB_CLOSED_ANG)


def is_open_finger(lmks, mcp,pip,dip,tip, hand_size):
    ext = ext_ratio(lmks, tip, mcp, hand_size)
    a1 = angle_abc(_to_np(lmks.landmark[mcp]), _to_np(lmks.landmark[pip]), _to_np(lmks.landmark[dip]))
    a2 = angle_abc(_to_np(lmks.landmark[pip]), _to_np(lmks.landmark[dip]), _to_np(lmks.landmark[tip]))
    return (ext >= OPEN_EXT) or (a1 >= OPEN_ANG and a2 >= OPEN_ANG)

def is_closed_finger(lmks, mcp,pip,dip,tip, hand_size):
    ext = ext_ratio(lmks, tip, mcp, hand_size)
    a1 = angle_abc(_to_np(lmks.landmark[mcp]), _to_np(lmks.landmark[pip]), _to_np(lmks.landmark[dip]))
    a2 = angle_abc(_to_np(lmks.landmark[pip]), _to_np(lmks.landmark[dip]), _to_np(lmks.landmark[tip]))
    return (ext <= CLOSED_EXT) and (a1 <= CLOSED_ANG or a2 <= CLOSED_ANG)

# ===================== KLASIFIKASI (SELURUH GESTURE + 3 JARI DI DADA) =====================
def classify_gesture(lmks, fs: FingerState):
    (_, _, _, _), hand_size = hand_bbox_and_size(lmks)
    if hand_size < MIN_HAND_SIZE:
        return "UNKNOWN"

    # status jari robust (gabungan ekstensi + sudut)
    idx_open   = is_open_finger(lmks, INDEX_MCP,  INDEX_PIP,  INDEX_DIP,  INDEX_TIP,  hand_size)
    mid_open   = is_open_finger(lmks, MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP, hand_size)
    ring_open  = is_open_finger(lmks, RING_MCP,   RING_PIP,   RING_DIP,   RING_TIP,   hand_size)
    pinky_open = is_open_finger(lmks, PINKY_MCP,  PINKY_PIP,  PINKY_DIP,  PINKY_TIP,  hand_size)

    idx_closed   = is_closed_finger(lmks, INDEX_MCP,  INDEX_PIP,  INDEX_DIP,  INDEX_TIP,  hand_size)
    mid_closed   = is_closed_finger(lmks, MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP, hand_size)
    ring_closed  = is_closed_finger(lmks, RING_MCP,   RING_PIP,   RING_DIP,   RING_TIP,   hand_size)
    pinky_closed = is_closed_finger(lmks, PINKY_MCP,  PINKY_PIP,  PINKY_DIP,  PINKY_TIP,  hand_size)
    
    thumb_open   = is_thumb_open(lmks, hand_size)
    thumb_closed = is_thumb_closed(lmks, hand_size)


    e_t = ext_ratio(lmks, THUMB_TIP, THUMB_MCP, hand_size)
    ok_ratio = tip_dist_ratio(lmks, THUMB_TIP, INDEX_TIP, hand_size)
    sep_im   = tip_dist_ratio(lmks, INDEX_TIP, MIDDLE_TIP, hand_size)
    sep_pr   = tip_dist_ratio(lmks, PINKY_TIP, RING_TIP,   hand_size)

    # ---------- CHEST — 3 jari di dada ----------
    # Telunjuk+Tengah+Manis terbuka, Kelingking tertutup, posisi di zona dada.
    if in_chest_zone(lmks) and idx_open and mid_open and ring_open and pinky_closed:
        return "CHEST"

    # (Opsional: kalau mau tetap dukung versi lama "telunjuk-saja di dada", buka komentar ini)
    # if in_chest_zone(lmks) and idx_open and mid_closed and ring_closed:
    #     return "CHEST"

    # ========== 1) “Nama saya” — INDEX_ONLY ==========
    # Telunjuk sangat terbuka; yang lain tertutup; ibu jari tidak lurus kuat.
    if idx_open and mid_closed and ring_closed and pinky_closed and e_t <= 0.58:
        return "INDEX_ONLY"

    # ========== 2) “Okta” — PEACE ==========
    # Telunjuk + Tengah terbuka, Manis + Kelingking tertutup, ada jarak antar I-M.
    if idx_open and mid_open and ring_closed and pinky_closed and sep_im >= 0.12:
        return "PEACE"

    # ========== 3) “Salam” — THREE ==========
    # Tiga jari terbuka (I+M+R) dan kelingking tertutup (di luar zona dada).
    if idx_open and mid_open and ring_open and pinky_closed:
        return "THREE"

    # ---------- OK ----------
    if (ok_ratio <= 0.19) and idx_closed and mid_open and ring_open and pinky_open:
        return "OK"

    # ---------- SHAKA (🤙) ----------
    if (e_t >= 0.60) and pinky_open and idx_closed and mid_closed and ring_closed:
        return "SHAKA"

    # ---------- THUMBS (Up/Down): jempol saja, 4 jari lain tutup ----------
    if thumb_open and idx_closed and mid_closed and ring_closed and pinky_closed:
        if thumb_dir_up(lmks):      # jempol mengarah ke atas
            return "THUMBS_UP"
        if thumb_dir_down(lmks):    # jempol mengarah ke bawah
            return "THUMBS_DOWN"
        return "UNKNOWN"            

    # ---------- ROCK (🤘) ----------
    if idx_open and pinky_open and mid_closed and ring_closed and e_t <= 0.45 and sep_pr >= 0.15:
        return "ROCK"

    # ---------- FIST ----------
    if thumb_closed and idx_closed and mid_closed and ring_closed and pinky_closed:
        return "FIST"

    # ---------- FIVE (Terima kasih) ----------
    # Index & Middle tetap pakai rule ketat; Ring & Pinky boleh pakai "loose"
    ring_open_loose  = ring_open  or is_open_finger_loose(lmks, RING_MCP,  RING_PIP,  RING_DIP,  RING_TIP,  hand_size)
    pinky_open_loose = pinky_open or is_open_finger_loose(lmks, PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP, hand_size)
    thumb_ok = thumb_open or (e_t >= THUMB_OPEN_EXT_FIVE)

    if idx_open and mid_open and ring_open_loose and pinky_open_loose and thumb_ok:
        return "FIVE"


    return "UNKNOWN"

# ===================== UI =====================
def draw_panel(frame, text):
    if not text: return frame
    h, w = frame.shape[:2]
    pad = 22
    panel_w = int(min(w*0.92, 1000))
    panel_h = 200
    x = (w - panel_w) // 2
    y = h - panel_h - 20
    overlay = frame.copy()
    cv2.rectangle(overlay, (x, y), (x+panel_w, y+panel_h), (30,30,30), -1)
    cv2.addWeighted(overlay, 0.65, frame, 0.35, 0, frame)
    y_text = y + 56
    for i, line in enumerate(wrap_text(text, max_chars=52)[:5]):
        cv2.putText(frame, line, (x+pad, y_text + i*34),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.95, (220,220,220), 2, cv2.LINE_AA)
    return frame

def wrap_text(text, max_chars=52):
    words = text.split()
    lines, cur, length = [], [], 0
    for w in words:
        add = (1 if cur else 0) + len(w)
        if length + add > max_chars:
            lines.append(" ".join(cur)); cur, length = [w], len(w)
        else:
            cur.append(w); length += add
    if cur: lines.append(" ".join(cur))
    return lines

def letterbox(frame, target_w, target_h, color=(17,17,17)):
    h, w = frame.shape[:2]
    scale = min(target_w / w, target_h / h)
    nw, nh = int(w * scale), int(h * scale)
    resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
    canvas = np.full((target_h, target_w, 3), color, dtype=np.uint8)
    x = (target_w - nw) // 2
    y = (target_h - nh) // 2
    canvas[y:y+nh, x:x+nw] = resized
    return canvas

# ===================== MAIN =====================
def main():
    global USE_TTS
    win_name = "Gesture - Press Q to quit | T to toggle TTS"
    try:
        cv2.namedWindow(win_name, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
    except Exception:
        cv2.namedWindow(win_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(win_name, TARGET_W, TARGET_H)

    backend = cv2.CAP_DSHOW if platform.system().lower().startswith("win") else cv2.CAP_ANY
    cap = cv2.VideoCapture(0, backend)
    if not cap.isOpened():
        cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise SystemExit("Cannot open webcam.")

    hands = mp_hands.Hands(
        model_complexity=0,
        min_detection_confidence=0.65,
        min_tracking_confidence=0.65,
        max_num_hands=1
    )

    last_gesture = "UNKNOWN"
    same_count = 0
    STABLE_N = 2             
    RAPID_SWITCH_N = 2       
    latched_gesture = None
    release_count = 0
    display_text = ""

    for line in ["Perkenalkan.","Nama saya.","Okta.","Terima kasih.","Salam.","Kenal.","Senang bertemu dengan Anda.","Sampai jumpa.","Anjay.","Santai.","Mantap.","Ok","Jelek"]:
        tts_cache(line)

    SAY_MAP = {
    "FIST": "Perkenalkan.",       # semua jari tutup
    "INDEX_ONLY": "Nama saya.",   # telunjuk saja
    "PEACE": "Ramzy.",            # telunjuk + tengah
    "FIVE": "Terima kasih.",      # semua jari buka
    "THREE": "Salam.",            # telunjuk + tengah + manis
    "ROCK": "Anjay.",
    "SHAKA": "Santai.",
    "THUMBS_UP": "Mantap.",       # jempol saja -> Mantap
    "THUMBS_DOWN": "Jelek",       # jaga-jaga kalau ada return lain
    "OK": "Ok",                   # ok gesture -> "Ok"
    "CHEST": "Kenal."
    }

    try:
        frame_idx = 0
        while True:
            ok, frame = cap.read()
            if not ok: break
            frame = cv2.flip(frame, 1)

            gesture = "UNKNOWN"
            if frame_idx % PROCESS_EVERY_N == 0:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                rgb.flags.writeable = False
                results = hands.process(rgb)
                rgb.flags.writeable = True

                if results.multi_hand_landmarks:
                    lmks = results.multi_hand_landmarks[0]
                    if DRAW_LANDMARKS:
                        mp_drawing.draw_landmarks(
                            frame, lmks, mp_hands.HAND_CONNECTIONS,
                            mp_drawing_styles.get_default_hand_landmarks_style(),
                            mp_drawing_styles.get_default_hand_connections_style()
                        )
                    gesture = classify_gesture(lmks, get_finger_states(lmks))
                else:
                    gesture = "UNKNOWN"
            else:
                gesture = last_gesture

            # stabil check (tanpa voting yang berat)
            if gesture == last_gesture and gesture != "UNKNOWN":
                same_count += 1
            else:
                same_count = 0
            last_gesture = gesture

            # CHEST perlu durasi
            stable = (same_count >= STABLE_N) and (gesture != "UNKNOWN")
            if gesture == "CHEST":
                stable = stable and (same_count >= ZONE_STABLE_N)

            acted = False
            if stable:
                if (latched_gesture is None) or (latched_gesture != gesture):
                    if gesture in SAY_MAP:
                        display_text = SAY_MAP[gesture]
                        speak(display_text)
                        acted = True
                    if acted:
                        latched_gesture = gesture
                        release_count = 0
                        same_count = 0

            if latched_gesture is not None:
                if gesture != latched_gesture:
                    # kalau gesture baru sudah konsisten RAPID_SWITCH_N kali, lepas latch seketika
                    if same_count >= RAPID_SWITCH_N:
                        latched_gesture = None
                        release_count = 0
                    else:
                        release_count += 1
                        if release_count >= RELEASE_N:
                            latched_gesture = None
                            release_count = 0
                else:
                    release_count = 0
            else:
                release_count = 0


            out = draw_panel(frame, display_text)
            out = letterbox(out, TARGET_W, TARGET_H)
            cv2.imshow(win_name, out)
            frame_idx += 1

            key = cv2.waitKeyEx(1)
            if key != -1:
                k = key & 0xFF
                if k in (ord('q'), ord('Q'), 27):
                    break
                if k in (ord('t'), ord('T')):
                    USE_TTS = not USE_TTS
            if cv2.getWindowProperty(win_name, cv2.WND_PROP_VISIBLE) < 1:
                break

    finally:
        hands.close()
        cap.release()
        cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
