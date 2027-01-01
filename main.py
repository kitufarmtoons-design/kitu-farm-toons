import time
import os
import json
import asyncio
import subprocess
import smtplib
from email.message import EmailMessage
import numpy as np
from PIL import Image
import edge_tts
from google import genai
from google.genai import types
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()
GMAIL_APP_PASSWORD = os.environ["GMAIL_APP_PASSWORD"].strip()
YT_CLIENT_ID = os.environ["YT_CLIENT_ID"].strip()
YT_CLIENT_SECRET = os.environ["YT_CLIENT_SECRET"].strip()
YT_REFRESH_TOKEN = os.environ["YT_REFRESH_TOKEN"].strip()

NOTIFY_EMAIL = "dudi85529@gmail.com"
TARGET_MINUTES = 50
NUM_SHORTS = 5
FPS = 24

client = genai.Client(api_key=GEMINI_API_KEY)

VOICE_CONFIG = {
    "kitu": {"voice": "en-GB-SoniaNeural", "rate": "+4%", "pitch": "+8Hz"},
    "mitu": {"voice": "en-US-AnaNeural", "rate": "+6%", "pitch": "+12Hz"},
    "barnaby": {"voice": "en-US-GuyNeural", "rate": "+6%", "pitch": "-8Hz"},
    "pip": {"voice": "en-GB-MaisieNeural", "rate": "+10%", "pitch": "+15Hz"},
    "daisy": {"voice": "en-US-JennyNeural", "rate": "-2%", "pitch": "-4Hz"},
    "buster": {"voice": "en-US-ChristopherNeural", "rate": "+5%", "pitch": "+2Hz"},
    "ollie": {"voice": "en-GB-RyanNeural", "rate": "-6%", "pitch": "-12Hz"}
}

GUEST_POSITIONS = {
    "mitu": (1150, 470),
    "barnaby": (1100, 390),
    "pip": (1180, 510),
    "daisy": (1060, 350),
    "buster": (1120, 430),
    "ollie": (1090, 380)
}

def load_history():
    if not os.path.exists("history.json"):
        return []
    with open("history.json", "r" , encoding="utf-8-sig") as f:
        return json.load(f)

def save_history(history):
    with open("history.json", "w") as f:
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
    ep = f"Kitu's Big Farm Adventure #{len(load_history()) + 1}"
    if "chapters" in prompt.lower():
        return {"title": ep, "episode_title": ep, "chapters": [f"Chapter {i}" for i in range(1, 16)]}
    line = {"speaker": "kitu", "guest": "barnaby", "text": "Let's check the farm tracks before sunset!"}
    return {"short_hook": "Kitu Solves the Farm Mystery!", "lines": [line, line, line]}
def generate_episode_outline(past_titles, episode_num):
    is_teen_arc = episode_num >= 26
    era_context = (
        f"Episode #{episode_num} (TEENAGE ARC): Kitu is a sharp, resourceful teenage farmer cat "
        "who builds clever farm gadgets, drives the red tractor, and leads her crew with Mitu."
        if is_teen_arc else
        f"Episode #{episode_num} (CHILDHOOD ARC): Kitu is a decent, polite, curious young kitten "
        "learning farm life and solving everyday barnyard mysteries with innocent cleverness."
    )

    prompt = f"""
    Plan a 50-minute multi-chapter general-audience animated farm comedy special for 'Kitu Farm Toons'.
    {era_context}
    Avoid these past episode topics: {past_titles}

    Return ONLY valid JSON:
    {{
      "title": "Catchy 50-Minute Episode Title (General Audience, no 'for kids' words)",
      "description": "Engaging 3-sentence summary of this full 50-minute farm comedy adventure.",
      "chapters": [
        "Chapter 1 theme...",
        "Chapter 2 theme...",
        "Chapter 3 theme...",
        "Chapter 4 theme...",
        "Chapter 5 theme...",
        "Chapter 6 theme...",
        "Chapter 7 theme...",
        "Chapter 8 theme...",
        "Chapter 9 theme...",
        "Chapter 10 theme...",
        "Chapter 11 theme...",
        "Chapter 12 theme...",
        "Chapter 13 theme...",
        "Chapter 14 theme...",
        "Chapter 15 theme..."
      ]
    }}
    """
    return ask_gemini(prompt), is_teen_arc

def generate_chapter_lines(chapter_num, chapter_theme, episode_title, is_teen_arc):
    age_note = "teenage inventor cat" if is_teen_arc else "curious young kitten"
    prompt = f"""
    Write Chapter {chapter_num} (~3.5 minutes, 32 to 38 brisk dialogue exchanges) for '{episode_title}'.
    Chapter Theme: {chapter_theme}
    Kitu is a decent, polite, clever {age_note}.
    Available Cast: kitu, mitu (little sister), barnaby (chaotic goat), pip (fast-talking hen), daisy (gentle cow), buster (clumsy dog), ollie (wise Grandpa Ollie).
    Tone: Pixar / Shaun the Sheep / Bluey style—visual slapstick kids love + witty humor US/UK adults enjoy.

    Return ONLY valid JSON:
    {{
      "short_hook": "Catchy 6-word YouTube Short title for the funniest moment in this chapter",
      "lines": [
        {{"speaker": "kitu", "guest": "barnaby", "text": "Snappy line under 16 words"}},
        {{"speaker": "barnaby", "guest": "barnaby", "text": "Funny comeback under 16 words"}}
      ]
    }}
    """
    return ask_gemini(prompt)

async def create_voice_line(text, cfg, out_path):
    communicate = edge_tts.Communicate(text, cfg["voice"], rate=cfg["rate"], pitch=cfg["pitch"])
    await communicate.save(out_path)

def get_audio_envelope(mp3_path):
    cmd = [
        "ffmpeg", "-y", "-i", mp3_path,
        "-f", "s16le", "-ac", "1", "-ar", "22050", "-"
    ]
    raw = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    duration = len(samples) / 22050.0
    return np.abs(samples), duration

def load_character_pair(prefix):
    closed_path = f"assets/{prefix}_closed.jpeg"
    open_path = f"assets/{prefix}_open.jpeg"
    closed_img = Image.open(closed_path).convert("RGBA")
    open_img = Image.open(open_path).convert("RGBA") if os.path.exists(open_path) else closed_img
    return closed_img, open_img

def render_segment_ffmpeg(lines_data, is_teen_arc, bg_img, sprites, out_mp4, vertical=False):
    width, height = (1080, 1920) if vertical else (1920, 1080)
    bg_resized = bg_img.resize((width, height))

    concat_audio = out_mp4 + ".wav"
    list_txt = out_mp4 + ".txt"
    with open(list_txt, "w") as f:
        for item in lines_data:
            f.write(f"file '{os.path.abspath(item['audio'])}'\n")

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_txt,
        "-ar", "44100", "-ac", "2", concat_audio
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{width}x{height}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-i", concat_audio,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k", "-shortest", out_mp4
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)

    kitu_key = "kitu_teen" if is_teen_arc else "kitu_child"
    kitu_closed, kitu_open = sprites[kitu_key]
    chunk_size = int(22050 / FPS)

    for item in lines_data:
        speaker = item["speaker"]
        guest = item["guest"]
        env = item["env"]
        num_frames = max(1, int(round(item["duration"] * FPS)))

        guest_closed, guest_open = sprites.get(guest, sprites["barnaby"])
        if vertical:
            kitu_x, kitu_base_y = 80, 1080
            guest_x, guest_base_y = 540, 1050
        else:
            kitu_x, kitu_base_y = 330, (390 if is_teen_arc else 440)
            guest_x, guest_base_y = GUEST_POSITIONS.get(guest, (1100, 390))

        # Pre-render the 2 possible states for this line (mouth closed vs mouth open) for high speed
        frame_closed = bg_resized.copy()
        frame_closed.paste(kitu_closed, (kitu_x, kitu_base_y), kitu_closed)
        frame_closed.paste(guest_closed, (guest_x, guest_base_y), guest_closed)
        bytes_closed = frame_closed.convert("RGB").tobytes()

        frame_open = bg_resized.copy()
        k_img = kitu_open if speaker == "kitu" else kitu_closed
        g_img = guest_open if speaker == guest else guest_closed
        k_y = kitu_base_y - (8 if speaker == "kitu" else 0)
        g_y = guest_base_y - (8 if speaker == guest else 0)
        frame_open.paste(k_img, (kitu_x, k_y), k_img)
        frame_open.paste(g_img, (guest_x, g_y), g_img)
        bytes_open = frame_open.convert("RGB").tobytes()

        for f_idx in range(num_frames):
            start = f_idx * chunk_size
            chunk = env[start:start + chunk_size]
            is_open = (chunk.mean() > 0.025) if len(chunk) > 0 else False
            proc.stdin.write(bytes_open if is_open else bytes_closed)

    proc.stdin.close()
    proc.wait()

def upload_to_youtube(video_path, title, description, is_short=False):
    creds = Credentials(
        token=None,
        refresh_token=YT_REFRESH_TOKEN,
        token_uri="https:" + "//oauth2." + "googleapis.com" + "/token",
        client_id=YT_CLIENT_ID,
        client_secret=YT_CLIENT_SECRET
    )
    youtube = build("youtube", "v3", credentials=creds)

    tag_suffix = "\n\n#Shorts #KituFarmToons #CatAnimation #FunnyCartoons" if is_short else "\n\n#KituFarmToons #CatAnimation #AnimatedComedy #FarmToons"
    final_title = f"{title} #Shorts" if (is_short and "#Shorts" not in title) else title

    body = {
        "snippet": {
            "title": final_title[:100],
            "description": f"{description}{tag_suffix}",
            "tags": ["Kitu Farm Toons", "clever cat cartoon", "animated comedy", "farm animation"],
            "categoryId": "1"
        },
        "status": {
            "privacyStatus": "private",
            "selfDeclaredMadeForKids": False
        }
    }
    media = MediaFileUpload(video_path, chunksize=1024 * 1024 * 8, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = request.next_chunk()
    return response["id"]

def send_email_alert(episode_num, title, description, main_video_id, shorts_info):
    main_url = "https:" + "//studio." + "youtube.com" + f"/video/{main_video_id}/edit"
    arc_label = "Teenage Arc (Ep. 26+)" if episode_num >= 26 else "Childhood Arc (Ep. 1–25)"

    shorts_lines = "\n".join(
        [f"  {idx+1}. {s_title}\n     👉 https:" + "//studio." + "youtube.com" + f"/video/{s_id}/edit"
         for idx, (s_title, s_id) in enumerate(shorts_info)]
    )

    msg = EmailMessage()
    msg["Subject"] = f"🐱🎬 Kitu Farm Toons Ep. #{episode_num} (50-Min + 5 Shorts) Ready!"
    msg["From"] = NOTIFY_EMAIL
    msg["To"] = NOTIFY_EMAIL
    msg.set_content(
        f"Hello!\n\n"
        f"Episode #{episode_num} ({arc_label}) is ready and uploaded as Private Drafts.\n\n"
        f"📺 MAIN 50-MINUTE EPISODE:\n"
        f"Title: {title}\n"
        f"Summary: {description}\n"
        f"👉 Review & Publish: {main_url}\n\n"
        f"📱 5 VERTICAL YOUTUBE SHORTS:\n"
        f"{shorts_lines}\n\n"
        f"Review them in YouTube Studio and switch visibility from Private to Public when ready!"
    )

    with smtplib.SMTP_SSL("smtp." + "gmail.com", 465) as smtp:
        smtp.login(NOTIFY_EMAIL, GMAIL_APP_PASSWORD)
        smtp.send_message(msg)

async def main():
    os.makedirs("temp", exist_ok=True)
    history = load_history()
    episode_num = len(history) + 1

    outline, is_teen_arc = generate_episode_outline(history[-20:], episode_num)
    bg_img = Image.open("assets/bg_farm.jpeg").convert("RGBA")
    sprites = {
        "kitu_child": load_character_pair("kitu_child"),
        "kitu_teen": load_character_pair("kitu_teen"),
        "mitu": load_character_pair("mitu"),
        "barnaby": load_character_pair("barnaby"),
        "pip": load_character_pair("pip"),
        "daisy": load_character_pair("daisy"),
        "buster": load_character_pair("buster"),
        "ollie": load_character_pair("ollie")
    }

    chapter_mp4s = []
    short_candidates = []
    total_seconds = 0.0
    target_seconds = TARGET_MINUTES * 60

    for ch_idx, theme in enumerate(outline["chapters"], start=1):
        if total_seconds >= target_seconds:
            break

        ch_data = generate_chapter_lines(ch_idx, theme, outline["title"], is_teen_arc)
        lines_data = []

        for l_idx, line in enumerate(ch_data["lines"]):
            speaker = line.get("speaker", "kitu").lower()
            guest = line.get("guest", "barnaby").lower()
            if guest == "kitu" or guest not in GUEST_POSITIONS:
                guest = speaker if speaker in GUEST_POSITIONS else "barnaby"

            cfg = VOICE_CONFIG.get(speaker, VOICE_CONFIG["kitu"])
            mp3_path = f"temp/ch{ch_idx}_line{l_idx}.mp3"
            await create_voice_line(line["text"], cfg, mp3_path)
            env, dur = get_audio_envelope(mp3_path)
            total_seconds += dur

            lines_data.append({
                "speaker": speaker,
                "guest": guest,
                "audio": mp3_path,
                "env": env,
                "duration": dur
            })

        ch_mp4 = f"temp/chapter_{ch_idx}.mp4"
        render_segment_ffmpeg(lines_data, is_teen_arc, bg_img, sprites, ch_mp4, vertical=False)
        chapter_mp4s.append(ch_mp4)

        # Save the funniest ~45-second slice from this chapter as a Short candidate
        slice_lines = []
        slice_dur = 0.0
        for item in lines_data:
            if slice_dur + item["duration"] <= 48.0:
                slice_lines.append(item)
                slice_dur += item["duration"]
        if len(short_candidates) < NUM_SHORTS and slice_lines:
            short_candidates.append((ch_data.get("short_hook", f"{outline['title']} Part {ch_idx}"), slice_lines))

    # Concatenate all chapters into the 50-minute master episode
    master_list = "temp/master_list.txt"
    with open(master_list, "w") as f:
        for mp4 in chapter_mp4s:
            f.write(f"file '{os.path.abspath(mp4)}'\n")

    master_mp4 = "temp/episode_50min.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", master_list,
        "-c", "copy", master_mp4
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    main_video_id = upload_to_youtube(master_mp4, outline["title"], outline["description"], is_short=False)

    # Render & upload the 5 vertical Shorts (1080x1920)
    shorts_info = []
    for s_idx, (s_title, s_lines) in enumerate(short_candidates, start=1):
        short_mp4 = f"temp/short_{s_idx}.mp4"
        render_segment_ffmpeg(s_lines, is_teen_arc, bg_img, sprites, short_mp4, vertical=True)
        s_id = upload_to_youtube(short_mp4, s_title, f"Watch the full 50-minute episode on Kitu Farm Toons! {outline['description']}", is_short=True)
        shorts_info.append((s_title, s_id))

    send_email_alert(episode_num, outline["title"], outline["description"], main_video_id, shorts_info)

    history.append(outline["title"])
    save_history(history)

if __name__ == "__main__":
    asyncio.run(main())
