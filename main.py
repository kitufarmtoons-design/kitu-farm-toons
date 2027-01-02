import time
import os
import json
import math
import wave
import asyncio
import random
import smtplib
import subprocess
from email.message import EmailMessage
from datetime import datetime
import numpy as np
import edge_tts
from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageEnhance
from google import genai
from google.genai import types
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()
GMAIL_APP_PASSWORD = os.environ["GMAIL_APP_PASSWORD"].strip()
YT_CLIENT_ID = os.environ["YT_CLIENT_ID"].strip()
YT_CLIENT_SECRET = os.environ["YT_CLIENT_SECRET"].strip()
YT_REFRESH_TOKEN = os.environ["YT_REFRESH_TOKEN"].strip()

SENDER_EMAIL = "dudi85529@gmail.com"
RECEIVER_EMAIL = "dudi85529@gmail.com"
HISTORY_FILE = "history.json"
FPS = 15

client = genai.Client(api_key=GEMINI_API_KEY)

VOICE_CAST = {
    "kitu_child": {"voice": "en-US-AnaNeural", "rate": "+8%", "pitch": "+12Hz"},
    "kitu_teen": {"voice": "en-US-AndrewNeural", "rate": "+4%", "pitch": "+4Hz"},
    "mitu": {"voice": "en-US-AvaNeural", "rate": "+6%", "pitch": "+8Hz"},
    "barnaby": {"voice": "en-US-BrianNeural", "rate": "-5%", "pitch": "-8Hz"},
    "pip": {"voice": "en-US-JennyNeural", "rate": "+12%", "pitch": "+16Hz"},
    "daisy": {"voice": "en-GB-SoniaNeural", "rate": "+2%", "pitch": "+5Hz"},
    "buster": {"voice": "en-US-ChristopherNeural", "rate": "+3%", "pitch": "-4Hz"},
    "ollie": {"voice": "en-GB-RyanNeural", "rate": "-8%", "pitch": "-10Hz"},
}

GUEST_NAMES = ["barnaby", "pip", "daisy", "buster", "ollie", "mitu"]
EXPRESSION_STATES = ["closed", "open", "happy", "surprised", "shocked", "smug", "sad"]

SCENE_CATALOG = [
    {"id": "farm", "name": "Red Barn Courtyard", "mode": "day", "kw": ["farm", "yard", "tractor", "fence"]},
    {"id": "barn_inside", "name": "Cozy Hay Barn", "mode": "indoor", "kw": ["barn", "hay", "loft", "shed", "inside"]},
    {"id": "meadow", "name": "Wildflower Meadow", "mode": "day", "kw": ["meadow", "field", "flower", "grass", "hill"]},
    {"id": "stream", "name": "Wooden Bridge Creek", "mode": "day", "kw": ["stream", "river", "creek", "bridge", "water", "pond"]},
    {"id": "orchard", "name": "Apple Treehouse", "mode": "day", "kw": ["tree", "apple", "orchard", "treehouse", "woods", "forest"]},
    {"id": "kitchen", "name": "Farmhouse Kitchen", "mode": "indoor", "kw": ["kitchen", "house", "pie", "cake", "cookie", "table", "room"]},
    {"id": "cave", "name": "Secret Crystal Cave", "mode": "night", "kw": ["cave", "tunnel", "secret", "underground", "crystal", "treasure"]},
    {"id": "beach", "name": "Sunny Sandy Beach", "mode": "day", "kw": ["beach", "sand", "ocean", "sea", "island", "boat"]},
    {"id": "snow", "name": "Snowy Winter Pines", "mode": "snow", "kw": ["snow", "winter", "ice", "cold", "freeze", "sled"]},
    {"id": "sunset", "name": "Golden Sunset Hill", "mode": "day", "kw": ["sunset", "evening", "dusk", "golden", "race"]},
    {"id": "night", "name": "Starlight Campfire", "mode": "night", "kw": ["night", "dark", "moon", "star", "camp", "firefly", "midnight"]},
    {"id": "rainbow", "name": "Rainbow Valley", "mode": "day", "kw": ["rainbow", "rain", "storm", "cloud", "party", "celebrat"]},
]

def pick_scene(theme_text, default_idx):
    low = (theme_text or "").lower()
    for idx, sc in enumerate(SCENE_CATALOG):
        if any(k in low for k in sc["kw"]):
            return idx
    return default_idx % len(SCENE_CATALOG)

def load_history():
    if not os.path.exists(HISTORY_FILE):
        return []
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8-sig") as f:
            txt = f.read().strip()
            return json.loads(txt) if txt else []
    except Exception:
        return []

def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)
def ask_gemini(prompt):
    models = ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
    for attempt in range(6):
        try:
            cfg = types.GenerateContentConfig(response_mime_type="application/json")
            res = client.models.generate_content(model=models[attempt % 2], contents=prompt, config=cfg)
            return json.loads(res.text)
        except Exception:
            time.sleep(10 * (attempt + 1))
    ep = f"We Found a Secret Crystal Cave Under the Barn! #{len(load_history()) + 1}"
    if "chapters" in prompt.lower():
        return {"title": ep, "thumb_hook": "SECRET CAVE?!", "summary": "Kitu and friends uncover a glowing secret tunnel!", "chapters": [f"Chapter {i}: Clues in the Tunnel" for i in range(1, 16)]}
    line = {"speaker": "kitu", "guest": "barnaby", "emotion": "surprised", "text": "Whoa Barnaby, look at those glowing crystals!"}
    return {"short_hook": "Wait Until You See Inside!", "lines": [line, line, line]}

def generate_episode_outline(past_titles):
    ep_num = len(past_titles) + 1
    is_teen = (ep_num % 4 == 0)
    age = "clever teen cat" if is_teen else "clever, lovable young farm cat"
    prompt = (
        f"Create a viral 15-chapter animated kids TV episode outline for 'Kitu Farm Toons' (Episode #{ep_num}) for US & UK audiences.\n"
        f"Hero: Kitu ({age}). Friends: Barnaby (sheep), Pip (chick), Daisy (British cow), Buster (dog), Ollie (British owl), Mitu (sister cat).\n"
        f"Use varied exciting settings (barn, meadow, crystal cave, creek bridge, treehouse, kitchen, beach, snow, sunset, campfire, rainbow valley) with cliffhanger chapters.\n"
        f"Avoid past titles: {past_titles[-15:]}.\n"
        'Return strict JSON: {"title": "Curiosity-Gap Title", "thumb_hook": "TWO WORDS?!", "summary": "2-sentence summary", "chapters": ["15 chapter themes"]}'
    )
    return ask_gemini(prompt), is_teen

def generate_chapter_lines(ep_title, ch_idx, ch_theme):
    guest = GUEST_NAMES[(ch_idx - 1) % len(GUEST_NAMES)]
    prompt = (
        f"Write Chapter {ch_idx} ('{ch_theme}') of Kitu Farm Toons episode '{ep_title}' for US/UK kids.\n"
        f"Characters: 'kitu' and '{guest}'. Fast-paced Doraemon-style comedy, max 14 words/line, 15 to 18 lines.\n"
        'Emotions: "neutral", "happy", "surprised", "shocked", "smug", "sad".\n'
        f'Return strict JSON: {{"short_hook": "Viral 4-word hook", "lines": [{{"speaker": "kitu", "guest": "{guest}", "emotion": "smug", "text": "Line"}}]}}'
    )
    return ask_gemini(prompt)

async def create_voice_line(text, cfg, out_path):
    comm = edge_tts.Communicate(text, cfg["voice"], rate=cfg["rate"], pitch=cfg["pitch"])
    await comm.save(out_path)

def get_audio_envelope(mp3_path):
    raw = subprocess.check_output(["ffmpeg", "-y", "-i", mp3_path, "-f", "s16le", "-ac", "1", "-ar", "22050", "-"], stderr=subprocess.DEVNULL)
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    return np.abs(samples), len(samples) / 22050.0

def generate_soundtrack(duration_sec, lines_meta, out_wav):
    sr = 22050
    total = max(sr, int(duration_sec * sr))
    t = np.arange(total, dtype=np.float32) / sr
    phrases = [
        [523.25, 659.25, 783.99, 659.25, 880.00, 783.99, 659.25, 587.33],
        [587.33, 783.99, 987.77, 783.99, 880.00, 659.25, 587.33, 523.25],
        [659.25, 783.99, 1046.50, 880.00, 783.99, 659.25, 587.33, 659.25],
        [523.25, 587.33, 659.25, 783.99, 659.25, 587.33, 523.25, 392.00],
    ]
    b_idx = (t / 0.30).astype(np.int32)
    b_pos = (t % 0.30) / 0.30
    p_idx = (b_idx // 8) % 4
    freqs = np.array([phrases[p][n] for p, n in zip(p_idx, b_idx % 8)], dtype=np.float32)
    env = np.exp(-b_pos * 6.5) * np.minimum(1.0, b_pos * 22.0)
    melody = (np.sin(2.0 * np.pi * freqs * t) + 0.25 * np.sin(4.0 * np.pi * freqs * t)) * env * 0.024
    bass_roots = [130.81, 196.00, 220.00, 174.61]
    b_freqs = np.array([bass_roots[p] for p in p_idx], dtype=np.float32)
    bass = np.sin(2.0 * np.pi * b_freqs * t) * np.exp(-((t % 0.60) / 0.60) * 3.5) * 0.022
    mix = melody + bass

    sfx_len = int(0.28 * sr)
    st = np.arange(sfx_len, dtype=np.float32) / sr
    for start_t, emo in lines_meta:
        s_idx = int(start_t * sr)
        if s_idx >= total - sfx_len:
            continue
        if emo in ("surprised", "shocked"):
            sfx = np.sin(2.0 * np.pi * (430.0 + 920.0 * (st / 0.28)) * st) * np.exp(-st * 11.0) * 0.12
        elif emo in ("happy", "smug"):
            sfx = (np.sin(2.0 * np.pi * 1046.5 * st) + np.sin(2.0 * np.pi * 1567.98 * st)) * np.exp(-st * 12.0) * 0.08
        else:
            sfx = np.sin(2.0 * np.pi * (330.0 + 260.0 * st) * st) * np.exp(-st * 18.0) * 0.05
        mix[s_idx:s_idx + sfx_len] += sfx

    pcm = np.clip(mix * 32767.0, -32767, 32767).astype(np.int16)
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())

def remove_bg_floodfill(im):
    im = im.convert("RGBA")
    w, h = im.size
    px = im.convert("RGB").load()
    vis = bytearray(w * h)
    stack = [(x, 0) for x in range(w)] + [(x, h - 1) for x in range(w)] + [(0, y) for y in range(h)] + [(w - 1, y) for y in range(h)]
    while stack:
        cx, cy = stack.pop()
        idx = cy * w + cx
        if vis[idx]:
            continue
        r, g, b = px[cx, cy]
        if r > 220 and g > 220 and b > 220 and max(r, g, b) - min(r, g, b) < 28:
            vis[idx] = 1
            if cx > 0: stack.append((cx - 1, cy))
            if cx < w - 1: stack.append((cx + 1, cy))
            if cy > 0: stack.append((cx, cy - 1))
            if cy < h - 1: stack.append((cx, cy + 1))
    mask = Image.frombytes("L", (w, h), bytes(bytearray(255 if not v else 0 for v in vis))).filter(ImageFilter.GaussianBlur(1.2))
    im.putalpha(mask)
    bbox = im.getbbox()
    return im.crop(bbox) if bbox else im

def load_character_expressions(prefix):
    c_path = f"assets/{prefix}_closed.jpeg"
    o_path = f"assets/{prefix}_open.jpeg"
    if not os.path.exists(c_path):
        fb = Image.new("RGBA", (300, 400), (255, 200, 80, 255))
        return {s: fb for s in EXPRESSION_STATES}
    c_img = remove_bg_floodfill(Image.open(c_path))
    o_img = remove_bg_floodfill(Image.open(o_path)) if os.path.exists(o_path) else c_img
    out = {"closed": c_img, "open": o_img}
    for s in ["happy", "surprised", "shocked", "smug", "sad"]:
        p = f"assets/{prefix}_{s}.jpeg"
        out[s] = remove_bg_floodfill(Image.open(p)) if os.path.exists(p) else (c_img if s == "sad" else o_img)
    return out
def draw_gradient_hills(w, h, top_c, bot_c, h1_c, h2_c, g_c):
    bg = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    d = ImageDraw.Draw(bg)
    for y in range(h):
        k = y / max(1, h - 1)
        r = int(top_c[0] * (1 - k) + bot_c[0] * k)
        g = int(top_c[1] * (1 - k) + bot_c[1] * k)
        b = int(top_c[2] * (1 - k) + bot_c[2] * k)
        d.line([(0, y), (w, y)], fill=(r, g, b, 255))
    d.ellipse((-int(w * 0.15), int(h * 0.44), int(w * 0.65), int(h * 0.92)), fill=h1_c)
    d.ellipse((int(w * 0.30), int(h * 0.42), int(w * 1.18), int(h * 0.94)), fill=h1_c)
    d.ellipse((-int(w * 0.10), int(h * 0.56), int(w * 0.75), int(h * 1.05)), fill=h2_c)
    d.ellipse((int(w * 0.35), int(h * 0.58), int(w * 1.15), int(h * 1.08)), fill=h2_c)
    d.rectangle((0, int(h * 0.74), w, h), fill=g_c)
    return bg

def build_scene_background(base_bg, w, h, scene_idx):
    sc = SCENE_CATALOG[scene_idx % len(SCENE_CATALOG)]
    sid = sc["id"]
    if sid == "farm":
        bg = ImageEnhance.Color(base_bg.convert("RGB").resize((w, h), Image.Resampling.LANCZOS)).enhance(1.22).convert("RGBA")
        d = ImageDraw.Draw(bg)
        d.ellipse((int(w * 0.16) - 60, int(h * 0.14) - 60, int(w * 0.16) + 60, int(h * 0.14) + 60), fill=(255, 245, 150, 125))
        d.ellipse((int(w * 0.16) - 34, int(h * 0.14) - 34, int(w * 0.16) + 34, int(h * 0.14) + 34), fill=(255, 250, 205, 225))
    elif sid == "barn_inside":
        bg = Image.new("RGBA", (w, h), (118, 68, 36, 255))
        d = ImageDraw.Draw(bg)
        pw = max(60, w // 18)
        for px in range(0, w, pw):
            sh = 108 + ((px // pw) % 3) * 10
            d.rectangle((px, 0, px + pw - 4, h), fill=(sh, int(sh * 0.58), int(sh * 0.32), 255))
        d.rectangle((0, 0, w, int(h * 0.20)), fill=(74, 40, 18, 255))
        wx = int(w * 0.42)
        d.rectangle((wx, int(h * 0.26), wx + int(w * 0.16), int(h * 0.48)), fill=(255, 238, 170, 255), outline=(64, 34, 16, 255), width=10)
        d.rectangle((0, int(h * 0.74), w, h), fill=(156, 102, 52, 255))
        for bx, by, bw, bh in [(int(w * 0.04), int(h * 0.62), 230, 140), (int(w * 0.76), int(h * 0.60), 250, 155)]:
            d.rounded_rectangle((bx, by, bx + bw, by + bh), radius=16, fill=(235, 192, 68, 255), outline=(175, 130, 32, 255), width=5)
    elif sid == "kitchen":
        bg = Image.new("RGBA", (w, h), (255, 242, 214, 255))
        d = ImageDraw.Draw(bg)
        d.rectangle((0, int(h * 0.48), w, int(h * 0.74)), fill=(215, 175, 130, 255))
        wx = int(w * 0.38)
        d.rectangle((wx, int(h * 0.14), wx + int(w * 0.24), int(h * 0.42)), fill=(165, 225, 255, 255), outline=(255, 255, 255, 255), width=12)
        for ty in range(int(h * 0.74), h, 75):
            for tx in range(0, w, 75):
                d.rectangle((tx, ty, tx + 75, ty + 75), fill=((225, 85, 75, 255) if ((tx // 75 + ty // 75) % 2 == 0) else (255, 250, 240, 255)))
    elif sid == "cave":
        bg = Image.new("RGBA", (w, h), (24, 20, 46, 255))
        d = ImageDraw.Draw(bg)
        d.ellipse((int(w * 0.06), int(h * 0.06), int(w * 0.94), int(h * 0.90)), fill=(44, 38, 76, 255))
        d.rectangle((0, int(h * 0.74), w, h), fill=(34, 30, 60, 255))
        for cx_p, col in [(int(w * 0.08), (75, 245, 255, 235)), (int(w * 0.48), (210, 110, 255, 235)), (int(w * 0.88), (95, 255, 185, 235))]:
            cy_p = int(h * 0.74)
            d.ellipse((cx_p - 65, cy_p - 80, cx_p + 65, cy_p + 30), fill=(col[0], col[1], col[2], 65))
            d.polygon([(cx_p - 22, cy_p), (cx_p, cy_p - 75), (cx_p + 22, cy_p)], fill=col)
    elif sid == "beach":
        bg = Image.new("RGBA", (w, h), (75, 195, 255, 255))
        d = ImageDraw.Draw(bg)
        d.rectangle((0, int(h * 0.48), w, int(h * 0.68)), fill=(32, 168, 235, 255))
        d.ellipse((-int(w * 0.1), int(h * 0.63), int(w * 1.1), int(h * 0.73)), fill=(225, 250, 255, 255))
        d.ellipse((-int(w * 0.1), int(h * 0.66), int(w * 1.1), int(h * 1.15)), fill=(248, 222, 148, 255))
    elif sid == "snow":
        bg = draw_gradient_hills(w, h, (135, 195, 242), (225, 242, 255), (218, 234, 248, 255), (236, 245, 255, 255), (245, 250, 255, 255))
        d = ImageDraw.Draw(bg)
        for tx in [int(w * 0.14), int(w * 0.48), int(w * 0.85)]:
            d.rectangle((tx - 16, int(h * 0.56), tx + 16, int(h * 0.74)), fill=(110, 68, 38, 255))
            d.polygon([(tx, int(h * 0.28)), (tx - 110, int(h * 0.58)), (tx + 110, int(h * 0.58))], fill=(42, 128, 78, 255))
    elif sid == "stream":
        bg = draw_gradient_hills(w, h, (78, 188, 255), (205, 245, 255), (95, 192, 112, 255), (75, 174, 92, 255), (84, 184, 94, 255))
        d = ImageDraw.Draw(bg)
        d.polygon([(int(w * 0.36), int(h * 0.62)), (int(w * 0.62), int(h * 0.62)), (int(w * 0.85), h), (int(w * 0.18), h)], fill=(56, 178, 245, 255))
        d.rounded_rectangle((int(w * 0.26), int(h * 0.67), int(w * 0.74), int(h * 0.71)), radius=12, fill=(168, 104, 52, 255), outline=(105, 60, 25, 255), width=4)
    elif sid == "orchard":
        bg = draw_gradient_hills(w, h, (82, 186, 252), (205, 245, 225), (96, 188, 92, 255), (76, 168, 72, 255), (88, 182, 76, 255))
        d = ImageDraw.Draw(bg)
        for tx in [int(w * 0.14), int(w * 0.84)]:
            d.rectangle((tx - 26, int(h * 0.42), tx + 26, int(h * 0.78)), fill=(128, 76, 38, 255))
            d.ellipse((tx - 150, int(h * 0.14), tx + 150, int(h * 0.52)), fill=(56, 158, 62, 255))
            for ax, ay in [(tx - 55, int(h * 0.28)), (tx + 50, int(h * 0.32)), (tx, int(h * 0.22))]:
                d.ellipse((ax - 13, ay - 13, ax + 13, ay + 13), fill=(238, 48, 48, 255))
    elif sid == "sunset":
        bg = draw_gradient_hills(w, h, (238, 92, 68), (255, 212, 118), (156, 98, 64, 255), (124, 78, 48, 255), (136, 86, 52, 255))
        d = ImageDraw.Draw(bg)
        d.ellipse((int(w * 0.50) - 85, int(h * 0.46) - 85, int(w * 0.50) + 85, int(h * 0.46) + 85), fill=(255, 242, 165, 230))
    elif sid == "night":
        bg = draw_gradient_hills(w, h, (14, 22, 58), (38, 58, 112), (28, 54, 48, 255), (22, 44, 38, 255), (26, 50, 42, 255))
        d = ImageDraw.Draw(bg)
        d.ellipse((int(w * 0.80) - 42, int(h * 0.15) - 42, int(w * 0.80) + 42, int(h * 0.15) + 42), fill=(255, 248, 200, 245))
        cx, cy = int(w * 0.48), int(h * 0.76)
        d.polygon([(cx - 24, cy + 12), (cx, cy - 38), (cx + 24, cy + 12)], fill=(255, 115, 35, 245))
        d.polygon([(cx - 13, cy + 12), (cx, cy - 22), (cx + 13, cy + 12)], fill=(255, 230, 80, 255))
    elif sid == "rainbow":
        bg = draw_gradient_hills(w, h, (72, 184, 252), (195, 242, 255), (84, 194, 92, 255), (66, 174, 74, 255), (76, 186, 82, 255))
        rb = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        rbd = ImageDraw.Draw(rb)
        for idx, col in enumerate([(255, 85, 85, 115), (255, 185, 65, 115), (255, 240, 85, 115), (95, 225, 115, 115), (85, 175, 255, 115)]):
            pad = idx * 18
            rbd.arc((int(w * 0.12) + pad, int(h * 0.10) + pad, int(w * 0.88) - pad, int(h * 0.95) - pad), start=180, end=360, fill=col, width=18)
        bg = Image.alpha_composite(bg, rb)
    else:
        bg = draw_gradient_hills(w, h, (68, 178, 252), (195, 242, 255), (102, 196, 98, 255), (78, 178, 76, 255), (86, 188, 78, 255))
    return bg.filter(ImageFilter.GaussianBlur(1.2)), sc
def rig_character_sprite(sp, target_h, flip=False):
    ratio = target_h / max(1, sp.height)
    nw, nh = max(20, int(sp.width * ratio)), max(40, target_h)
    base = ImageOps.mirror(sp.resize((nw, nh), Image.Resampling.LANCZOS)) if flip else sp.resize((nw, nh), Image.Resampling.LANCZOS)
    arm_top, arm_bot, leg_top, mid_x, arm_w = int(nh * 0.44), int(nh * 0.76), int(nh * 0.74), nw // 2, max(8, int(nw * 0.25))
    torso = base.crop((0, 0, nw, int(nh * 0.78)))
    l_arm = base.crop((0, arm_top, arm_w, arm_bot))
    r_arm = base.crop((nw - arm_w, arm_top, nw, arm_bot))
    l_leg = base.crop((int(nw * 0.14), leg_top, mid_x, nh))
    r_leg = base.crop((mid_x, leg_top, int(nw * 0.86), nh))
    t_px = torso.load()
    for y in range(arm_top, min(torso.height, arm_bot)):
        if (y - arm_top) > (arm_bot - arm_top) * 0.14:
            for x in range(0, int(arm_w * 0.78)):
                t_px[x, y] = (0, 0, 0, 0)
            for x in range(nw - int(arm_w * 0.78), nw):
                t_px[x, y] = (0, 0, 0, 0)
    return {"w": nw, "h": nh, "torso": torso, "l_arm": l_arm, "r_arm": r_arm, "l_leg": l_leg, "r_leg": r_leg, "arm_y": arm_top, "mid_x": mid_x}

def draw_character(canvas, rig, bx, fy, t, w_phase, walking, speaking, amp, emo="neutral", right=True):
    nw, nh = rig["w"], rig["h"]
    d = 1 if right else -1
    if walking:
        lsx, rsx = int(math.sin(w_phase) * nw * 0.11 * d), int(math.sin(w_phase + math.pi) * nw * 0.11 * d)
        lly, rly = int(max(0.0, math.cos(w_phase)) * nh * 0.055), int(max(0.0, math.cos(w_phase + math.pi)) * nh * 0.055)
        lla, rla = math.sin(w_phase) * 18.0 * d, math.sin(w_phase + math.pi) * 18.0 * d
        bob = int(abs(math.sin(w_phase)) * nh * 0.035)
        laa, raa = -math.sin(w_phase) * 26.0 * d, -math.sin(w_phase + math.pi) * 26.0 * d
    else:
        lsx = rsx = lly = rly = 0
        lla = rla = 0.0
        bob = (26 + int(abs(math.sin(t * 14.0)) * 12)) if (speaking and emo in ("surprised", "shocked")) else ((min(22, int(amp * 125)) + int(abs(math.sin(t * 9.0)) * 7)) if speaking else int(math.sin(t * 2.4) * 3))
        if speaking and emo in ("surprised", "shocked"):
            laa, raa = -38.0 + math.sin(t * 18.0) * 10.0, 38.0 - math.sin(t * 18.0) * 10.0
        elif speaking:
            g = min(38.0, 12.0 + amp * 165.0)
            laa, raa = -abs(math.sin(t * 10.5)) * g, abs(math.cos(t * 9.0)) * g * 0.85
        else:
            laa, raa = math.sin(t * 2.2) * 4.0, -math.sin(t * 2.2) * 4.0

    sy = 1.0 + (0.045 if (speaking and amp > 0.04) else 0.0)
    t_img = rig["torso"].resize((rig["torso"].width, max(1, int(rig["torso"].height * sy))), Image.Resampling.BILINEAR)
    if speaking and amp > 0.075:
        t_img = t_img.rotate(math.sin(t * 14.0) * 3.2, resample=Image.Resampling.BILINEAR, expand=True)

    ll_i = rig["l_leg"].rotate(lla, resample=Image.Resampling.BILINEAR, expand=True)
    rl_i = rig["r_leg"].rotate(rla, resample=Image.Resampling.BILINEAR, expand=True)
    la_i = rig["l_arm"].rotate(laa, resample=Image.Resampling.BILINEAR, expand=True)
    ra_i = rig["r_arm"].rotate(raa, resample=Image.Resampling.BILINEAR, expand=True)

    ty = fy - nh - bob
    b_arm = la_i if right else ra_i
    canvas.paste(b_arm, (bx + (0 if right else nw - b_arm.width), ty + rig["arm_y"]), b_arm)
    canvas.paste(ll_i, (bx + int(nw * 0.14) + lsx - (ll_i.width - rig["l_leg"].width) // 2, fy - rig["l_leg"].height - lly - int(bob * 0.35)), ll_i)
    canvas.paste(rl_i, (bx + rig["mid_x"] + rsx - (rl_i.width - rig["r_leg"].width) // 2, fy - rig["r_leg"].height - rly - int(bob * 0.35)), rl_i)
    canvas.paste(t_img, (bx - (t_img.width - nw) // 2, ty), t_img)
    f_arm = ra_i if right else la_i
    canvas.paste(f_arm, (bx + (nw - f_arm.width if right else 0), ty + rig["arm_y"]), f_arm)

    if speaking and emo != "neutral":
        fx = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        fd = ImageDraw.Draw(fx)
        cx = bx + nw // 2
        if emo in ("surprised", "shocked"):
            fd.rounded_rectangle((cx + 44, max(20, ty - 58), cx + 60, max(38, ty - 24)), radius=6, fill=(255, 55, 55, 245), outline=(255, 255, 255, 255), width=2)
            fd.ellipse((cx + 44, max(42, ty - 18), cx + 60, max(58, ty - 2)), fill=(255, 55, 55, 245))
        elif emo == "happy":
            fd.ellipse((cx - 56, ty + 115, cx - 24, ty + 133), fill=(255, 115, 145, 145))
            fd.ellipse((cx + 24, ty + 115, cx + 56, ty + 133), fill=(255, 115, 145, 145))
        elif emo == "smug":
            fd.ellipse((cx + 30, max(20, ty - 45), cx + 62, max(52, ty - 13)), fill=(255, 242, 95, 220))
        elif emo == "sad":
            dy = ty + 98 + int((t * 45) % 28)
            fd.ellipse((cx - 46, dy, cx - 34, dy + 16), fill=(100, 200, 255, 230))
        canvas.alpha_composite(fx)

def draw_subtitle(canvas, text, w, h, vert):
    if not text:
        return canvas
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    words, lines, cur = text.split(), [], []
    lim = 36 if vert else 58
    for wd in words:
        if sum(len(x) + 1 for x in cur) + len(wd) <= lim:
            cur.append(wd)
        else:
            lines.append(" ".join(cur))
            cur = [wd]
    if cur:
        lines.append(" ".join(cur))
    lines = lines[:2]
    bw = int(w * (0.90 if vert else 0.82))
    bh = 56 + (len(lines) - 1) * 36
    bx, by = (w - bw) // 2, int(h * (0.81 if vert else 0.88))
    d.rounded_rectangle((bx, by, bx + bw, by + bh), radius=22, fill=(18, 25, 42, 205), outline=(255, 215, 64, 240), width=4)
    for i, ln in enumerate(lines):
        try:
            d.text((bx + 28, by + 14 + i * 36), ln, fill=(255, 255, 255, 255), font_size=28)
        except TypeError:
            d.text((bx + 28, by + 14 + i * 36), ln, fill=(255, 255, 255, 255))
    return Image.alpha_composite(canvas, ov)

def create_thumbnail(bg_img, sprites, is_teen, hook, out_jpg):
    w, h = 1280, 720
    canvas = ImageEnhance.Color(bg_img.convert("RGB").resize((w, h), Image.Resampling.LANCZOS)).enhance(1.38).filter(ImageFilter.GaussianBlur(1.8)).convert("RGBA")
    k_sp = sprites["kitu_teen" if is_teen else "kitu_child"]["surprised"]
    g_sp = ImageOps.mirror(sprites["barnaby"]["shocked"])
    k_big = k_sp.resize((max(1, int(k_sp.width * (550 / max(1, k_sp.height)))), 550), Image.Resampling.LANCZOS).rotate(5, expand=True)
    g_big = g_sp.resize((max(1, int(g_sp.width * (480 / max(1, g_sp.height)))), 480), Image.Resampling.LANCZOS).rotate(-6, expand=True)
    canvas.paste(k_big, (40, h - k_big.height + 25), k_big)
    canvas.paste(g_big, (w - g_big.width - 40, h - g_big.height + 25), g_big)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    d.rounded_rectangle((350, 28, 1235, 188), radius=34, fill=(245, 38, 38, 242), outline=(255, 238, 65, 255), width=8)
    lbl = (hook or "SECRET CAVE?!").upper()[:20]
    try:
        d.text((388, 60), lbl, fill=(255, 242, 55, 255), font_size=76, stroke_width=6, stroke_fill=(32, 14, 4, 255))
    except TypeError:
        d.text((388, 72), lbl, fill=(255, 242, 55, 255))
    Image.alpha_composite(canvas, ov).convert("RGB").save(out_jpg, quality=94)
def render_segment(lines_data, is_teen, bg_img, sprites, out_mp4, vertical=False, scene_idx=0, ch_label=""):
    w, h = (1080, 1920) if vertical else (1920, 1080)
    bg_base, sc = build_scene_background(bg_img, int(w * 1.15), int(h * 1.15), scene_idx)
    v_wav, b_wav, c_wav, l_txt = out_mp4 + ".v.wav", out_mp4 + ".b.wav", out_mp4 + ".wav", out_mp4 + ".txt"
    meta, cur_t = [], 0.0
    for it in lines_data:
        it["_env"], it["_dur"] = get_audio_envelope(it["audio"])
        meta.append((cur_t, it.get("emotion", "neutral")))
        cur_t += it["_dur"]
    with open(l_txt, "w", encoding="utf-8") as f:
        for it in lines_data:
            f.write(f"file '{os.path.abspath(it['audio'])}'\n")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", l_txt, "-c:a", "pcm_s16le", "-ar", "22050", "-ac", "1", v_wav], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    generate_soundtrack(cur_t + 0.5, meta, b_wav)
    subprocess.run(["ffmpeg", "-y", "-i", v_wav, "-i", b_wav, "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first:weights=1 0.85[a]", "-map", "[a]", "-c:a", "pcm_s16le", "-ar", "22050", "-ac", "1", c_wav], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    proc = subprocess.Popen(["ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{w}x{h}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-", "-i", c_wav, "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-c:a", "aac", "-b:a", "160k", "-shortest", out_mp4], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    k_key = "kitu_teen" if is_teen else "kitu_child"
    ch_h = int(h * (0.37 if vertical else 0.54))
    chunk_sz = int(22050 / FPS)
    k_rigs = {s: rig_character_sprite(sprites[k_key][s], ch_h, False) for s in EXPRESSION_STATES}
    g_cache, sh_cache = {}, {}

    def get_shadow(sw):
        if sw not in sh_cache:
            sh = Image.new("RGBA", (sw, 46), (0, 0, 0, 0))
            ImageDraw.Draw(sh).ellipse((int(sw * 0.12), 6, int(sw * 0.88), 40), fill=(20, 30, 15, 110))
            sh_cache[sw] = sh.filter(ImageFilter.GaussianBlur(7))
        return sh_cache[sw]

    for l_idx, it in enumerate(lines_data):
        sp = it.get("speaker", "kitu")
        gu = it.get("guest", "barnaby")
        if gu not in sprites:
            gu = "barnaby"
        emo = it.get("emotion", "neutral")
        if emo not in EXPRESSION_STATES:
            emo = "neutral"
        if gu not in g_cache:
            g_cache[gu] = {s: rig_character_sprite(sprites[gu][s], ch_h, True) for s in EXPRESSION_STATES}
        g_rigs = g_cache[gu]

        env, dur = it["_env"], it["_dur"]
        n_frames = max(1, int(round(dur * FPS)))
        walk_on = (l_idx == 0) or (l_idx % 3 == 2)
        w_frames = int(FPS * (1.1 if l_idx == 0 else 0.75))

        for f_idx in range(n_frames):
            t = f_idx / float(FPS)
            prog = 0.5 - 0.5 * math.cos(math.pi * (f_idx / max(1.0, float(n_frames))))
            ck = env[f_idx * chunk_sz:(f_idx + 1) * chunk_sz]
            amp = float(ck.mean()) if len(ck) > 0 else 0.0
            is_open = amp > 0.035

            zoom = (1.20 if (l_idx % 3 == 1 or emo in ("surprised", "shocked")) and not vertical else 1.03) + 0.04 * prog
            bw, bh = int(w * zoom), int(h * zoom)
            bg_f = bg_base.resize((bw, bh), Image.Resampling.BILINEAR)
            p_rat = 0.22 if ((l_idx % 3 == 1 or emo in ("surprised", "shocked")) and sp == "kitu") else (0.78 if (l_idx % 3 == 1 or emo in ("surprised", "shocked")) else 0.25 + 0.50 * prog)
            px = max(0, min(bw - w, int((bw - w) * p_rat)))
            py = max(0, min(bh - h, int((bh - h) * 0.55)))
            canvas = bg_f.crop((px, py, px + w, py + h))

            fx = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            fd = ImageDraw.Draw(fx)
            if sc["mode"] == "snow":
                for i in range(16):
                    sx = int(w * ((i * 0.07 + math.sin(t + i) * 0.03) % 1.0))
                    sy = int(h * ((i * 0.09 + t * 0.14) % 1.0))
                    fd.ellipse((sx - 5, sy - 5, sx + 5, sy + 5), fill=(255, 255, 255, 225))
            elif sc["mode"] == "night":
                for i in range(12):
                    fx_x = int(w * ((i * 0.13 + math.sin(t + i) * 0.03) % 1.0))
                    fx_y = int(h * (0.45 + ((i * 0.07 + math.cos(t * 1.4 + i) * 0.04) % 0.42)))
                    fd.ellipse((fx_x - 6, fx_y - 6, fx_x + 6, fx_y + 6), fill=(220, 255, 110, 220))
            elif sc["mode"] == "day":
                for c in range(3):
                    cx = int(((l_idx * 310 + f_idx * (1.5 + c * 0.4) + c * 620) % (w + 320)) - 160)
                    cy = int(h * (0.08 + c * 0.05))
                    fd.ellipse((cx, cy, cx + 220, cy + 70), fill=(255, 255, 255, 145))
            canvas = Image.alpha_composite(canvas, fx)

            walking = walk_on and (f_idx < w_frames)
            ease = 1.0 - (1.0 - min(1.0, f_idx / max(1.0, float(w_frames)))) ** 2
            dist = (240 if l_idx == 0 else 95) if not vertical else 120
            kw = walking and (l_idx == 0 or sp == "kitu")
            gw = walking and (l_idx == 0 or sp == gu)
            kbx = int(w * (0.13 if not vertical else 0.07)) - (int((1.0 - ease) * dist) if kw else 0)
            gbx = int(w * (0.58 if not vertical else 0.51)) + (int((1.0 - ease) * dist) if gw else 0)
            fy = int(h * (0.87 if not vertical else 0.78))

            ks = ((emo if emo != "neutral" else "open") if is_open else ("sad" if emo == "sad" else "closed")) if sp == "kitu" else "closed"
            gs = ((emo if emo != "neutral" else "open") if is_open else ("sad" if emo == "sad" else "closed")) if sp == gu else "closed"
            kr, gr = k_rigs[ks], g_rigs[gs]

            canvas.paste(get_shadow(kr["w"]), (kbx, fy - 22), get_shadow(kr["w"]))
            canvas.paste(get_shadow(gr["w"]), (gbx, fy - 22), get_shadow(gr["w"]))
            draw_character(canvas, kr, kbx, fy, t, t * 11.5, kw, sp == "kitu", amp, emo if sp == "kitu" else "neutral", True)
            draw_character(canvas, gr, gbx, fy, t + 0.5, t * 11.5 + 0.8, gw, sp == gu, amp, emo if sp == gu else "neutral", False)

            if l_idx == 0 and f_idx < FPS * 2 and ch_label and not vertical:
                bd = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                bdd = ImageDraw.Draw(bd)
                bdd.rounded_rectangle((44, 38, 720, 102), radius=18, fill=(255, 215, 64, 230), outline=(45, 30, 10, 255), width=3)
                try:
                    bdd.text((66, 54), f"{ch_label} - {sc['name']}", fill=(30, 20, 10, 255), font_size=26)
                except TypeError:
                    bdd.text((66, 54), f"{ch_label} - {sc['name']}", fill=(30, 20, 10, 255))
                canvas = Image.alpha_composite(canvas, bd)

            canvas = draw_subtitle(canvas, it.get("text", ""), w, h, vertical)
            proc.stdin.write(canvas.convert("RGB").tobytes())

    proc.stdin.close()
    proc.wait()

def upload_to_youtube(video_path, title, description, tags, thumb_path=None):
    creds = Credentials(
        token=None,
        refresh_token=YT_REFRESH_TOKEN,
        token_uri="https:" + "//oauth2." + "googleapis.com" + "/token",
        client_id=YT_CLIENT_ID,
        client_secret=YT_CLIENT_SECRET,
        scopes=["https:" + "//www." + "googleapis.com" + "/auth/youtube.upload"]
    )
    creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds)
    body = {"snippet": {"title": title[:95], "description": description, "tags": tags, "categoryId": "1"}, "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": True}}
    req = yt.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(video_path, chunksize=-1, resumable=True, mimetype="video/mp4"))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    vid_id = resp["id"]
    if thumb_path and os.path.exists(thumb_path):
        try:
            yt.thumbnails().set(videoId=vid_id, media_body=MediaFileUpload(thumb_path, mimetype="image/jpeg")).execute()
        except Exception:
            pass
    return vid_id

def send_email_alert(ep_num, ep_title, main_id, shorts_info):
    msg = EmailMessage()
    msg["Subject"] = f"Kitu Farm Toons Ep #{ep_num} Ready: {ep_title}"
    msg["From"] = SENDER_EMAIL
    msg["To"] = RECEIVER_EMAIL
    m_url = "https:" + "//studio." + "youtube.com" + f"/video/{main_id}/edit"
    s_lines = "\n".join([f"  {i + 1}. {t}\n     https:" + "//studio." + "youtube.com" + f"/video/{sid}/edit" for i, (t, sid) in enumerate(shorts_info)])
    msg.set_content(f"Kitu Farm Toons Ep #{ep_num} uploaded as Private Drafts!\n\nMain Episode ({ep_title}):\n{m_url}\n\n5 Vertical Shorts:\n{s_lines}\n")
    with smtplib.SMTP_SSL("smtp." + "gmail.com", 465) as srv:
        srv.login(SENDER_EMAIL, GMAIL_APP_PASSWORD)
        srv.send_message(msg)

async def build_all_audio(all_ch, is_teen):
    os.makedirs("tmp_audio", exist_ok=True)
    tasks, idx = [], 0
    for ch in all_ch:
        for ln in ch["lines"]:
            sp = ln.get("speaker", "kitu")
            vk = ("kitu_teen" if is_teen else "kitu_child") if sp == "kitu" else ln.get("guest", "barnaby")
            if vk not in VOICE_CAST:
                vk = "barnaby"
            mp3 = f"tmp_audio/line_{idx:04d}.mp3"
            ln["audio"] = mp3
            tasks.append(create_voice_line(ln["text"], VOICE_CAST[vk], mp3))
            idx += 1
    await asyncio.gather(*tasks)

def main():
    os.makedirs("output", exist_ok=True)
    history = load_history()
    past_titles = [h.get("title", "") for h in history]
    ep_num = len(history) + 1

    outline, is_teen = generate_episode_outline(past_titles)
    ep_title = outline.get("title", f"Kitu Farm Toons Episode #{ep_num}")
    hook = outline.get("thumb_hook", "SECRET CAVE?!")
    summary = outline.get("summary", "Kitu and friends solve a fun barnyard mystery!")
    chapters = outline.get("chapters", [f"Chapter {i}" for i in range(1, 16)])[:15]

    all_ch = []
    for i, th in enumerate(chapters, start=1):
        cd = generate_chapter_lines(ep_title, i, th)
        if not cd.get("lines"):
            cd["lines"] = [{"speaker": "kitu", "guest": "barnaby", "emotion": "happy", "text": "What a sunny day on the farm!"}]
        cd["scene_idx"] = pick_scene(th, i - 1)
        all_ch.append(cd)

    asyncio.run(build_all_audio(all_ch, is_teen))

    bg_img = Image.open("assets/bg_farm.jpeg").convert("RGBA")
    sprites = {n: load_character_expressions(n) for n in ["kitu_child", "kitu_teen", "mitu", "barnaby", "pip", "daisy", "buster", "ollie"]}

    thumb_jpg = f"output/thumb_{ep_num}.jpg"
    create_thumbnail(bg_img, sprites, is_teen, hook, thumb_jpg)

    t_ch = all_ch[min(7, len(all_ch) - 1)]
    t_mp4 = "output/ch_00.mp4"
    render_segment(t_ch["lines"][:3], is_teen, bg_img, sprites, t_mp4, False, t_ch.get("scene_idx", 6), "COMING UP")
    mp4s = [t_mp4]

    for i, cd in enumerate(all_ch, start=1):
        c_mp4 = f"output/ch_{i:02d}.mp4"
        render_segment(cd["lines"], is_teen, bg_img, sprites, c_mp4, False, cd.get("scene_idx", i - 1), f"Chapter {i}")
        mp4s.append(c_mp4)

    with open("output/chapters.txt", "w", encoding="utf-8") as f:
        for m in mp4s:
            f.write(f"file '{os.path.abspath(m)}'\n")

    ep_mp4 = f"output/episode_{ep_num}.mp4"
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "output/chapters.txt", "-c", "copy", ep_mp4], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    main_id = upload_to_youtube(ep_mp4, f"{ep_title} | Kitu Farm Toons Ep #{ep_num} (Full Kids Cartoon)", f"{summary}\n#KituFarmToons #KidsCartoon #Animation #CartoonForKids", ["Kitu Farm Toons", "kids cartoon", "cartoon for kids", "funny animal cartoon"], thumb_jpg)

    shorts = []
    for s_i in range(min(5, len(all_ch))):
        pk = (s_i * 3) if (s_i * 3) < len(all_ch) else s_i
        cd = all_ch[pk]
        s_mp4 = f"output/short_{s_i + 1}.mp4"
        render_segment(cd["lines"][:6], is_teen, bg_img, sprites, s_mp4, True, cd.get("scene_idx", pk))
        s_title = f"{cd.get('short_hook', f'Kitu Funny Moment #{s_i + 1}')} #Shorts #KituFarmToons"
        s_id = upload_to_youtube(s_mp4, s_title, f"{s_title} - Ep #{ep_num}\n#Shorts #KidsCartoon #FunnyCartoon", ["Shorts", "Kitu Farm Toons", "cartoon for kids"])
        shorts.append((s_title, s_id))

    history.append({"episode": ep_num, "title": ep_title, "date": datetime.utcnow().isoformat()})
    save_history(history)
    send_email_alert(ep_num, ep_title, main_id, shorts)

if __name__ == "__main__":
    main()
