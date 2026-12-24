"""Animated Presenter + Indonesian Voiceover Promo Video Generator (AI-Content-Studio + Edge-TTS + Pillow + FFmpeg)."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent.parent
STUDIO_DIR = BASE_DIR / "ai-content-studio"
OUTPUTS_DIR = BASE_DIR / "outputs"
WIB_TZ = timezone(timedelta(hours=7))

if str(STUDIO_DIR) not in sys.path:
    sys.path.insert(0, str(STUDIO_DIR))

FFMPEG_CANDIDATES = [
    r"C:\Users\Administrator\AppData\Local\hermes\tools\ffmpeg-9.0.1-win32-x64\bin\ffmpeg.exe",
    "ffmpeg",
]


def _find_ffmpeg() -> str:
    for cand in FFMPEG_CANDIDATES:
        if Path(cand).exists():
            return cand
        found = shutil.which(cand)
        if found:
            return found
    raise FileNotFoundError("ffmpeg.exe tidak ditemukan.")


def _load_env_var(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if val:
        return val
    hermes_env = Path(r"C:\Users\Administrator\AppData\Local\hermes\.env")
    if hermes_env.exists():
        for line in hermes_env.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith(f"{name}="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _load_google_api_key() -> str:
    return _load_env_var("GOOGLE_API_KEY")


def _try_ltx2_fal(prompt_text: str, out_mp4: Path) -> bool:
    """Optional LTX-2 cloud generation via fal.ai when FAL_KEY is configured in .env."""
    fal_key = _load_env_var("FAL_KEY")
    if not fal_key:
        return False
    try:
        req = urllib.request.Request(
            "https://fal.run/fal-ai/ltx-2/text-to-video",
            data=json.dumps({
                "prompt": prompt_text,
                "aspect_ratio": "9:16",
                "generate_audio": True,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Key {fal_key}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        video_url = (data.get("video") or {}).get("url")
        if not video_url:
            return False
        with urllib.request.urlopen(video_url, timeout=120) as vresp:
            out_mp4.write_bytes(vresp.read())
        return out_mp4.exists() and out_mp4.stat().st_size > 10000
    except Exception:
        return False


def _generate_ai_script(topic: str, problem: str = "", benefit: str = "") -> dict[str, str]:
    """Use the UGC Master Prompt (15-20s, 45-55 words, casual Indonesian) for spoken dialog."""
    prob_txt = problem.strip() or f"masalah harian yang bikin ribet sebelum pakai {topic}"
    ben_txt = benefit.strip() or "praktis, awet, dan langsung kerasa bedanya"

    fallback_dialog = (
        f"Jujur nyesel baru tahu {topic} sekarang... "
        f"ternyata ngatasin {prob_txt} tuh nggak perlu ribet... "
        f"sumpah ini {ben_txt}, mending cobain deh sebelum stoknya habis... "
        f"cek aja di keranjang kuning ya."
    )

    api_key = _load_google_api_key()
    dialog = fallback_dialog
    engine = "AI-Content-Studio + EdgeTTS + FFmpeg"

    if api_key:
        master_prompt = (
            "Buatkan 1 skrip video TikTok/Shopee Affiliate bergaya UGC (User-Generated Content) "
            "berdurasi 15-20 detik (maksimal 45-55 kata) untuk produk berikut:\n"
            f"- Nama Produk: {topic}\n"
            f"- Masalah Utama yang Diselesaikan: {prob_txt}\n"
            f"- Keunggulan Utama: {ben_txt}\n\n"
            "Aturan wajib agar terdengar 100% seperti manusia nyata:\n"
            "1. Gunakan bahasa Indonesia percakapan sehari-hari yang santai (pakai kata \"jujur\", \"ternyata\", \"sumpah\", \"mending\", atau \"cobain deh\"), dilarang menggunakan bahasa baku atau gaya bahasa iklan TV.\n"
            "2. Mulai dengan Hook 3 detik pertama yang langsung menyentil masalah atau rasa penasaran tanpa basa-basi \"Halo guys\".\n"
            "3. Tambahkan tanda jeda napas alami seperti \"...\" atau \"[jeda singkat]\" di antara kalimat.\n"
            "4. Akhiri dengan ajakan klik keranjang kuning yang halus (soft-selling).\n"
            "5. Berikan output hanya teks dialognya saja agar siap dimasukkan ke generator suara AI."
        )
        url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent"
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps({"contents": [{"parts": [{"text": master_prompt}]}]}).encode("utf-8"),
                headers={"Content-Type": "application/json", "X-goog-api-key": api_key},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            raw = data["candidates"][0]["content"]["parts"][0]["text"].strip().strip('"')
            if len(raw.split()) >= 12:
                dialog = raw
                engine = "AI-Content-Studio (UGC Master Prompt + Gemini + EdgeTTS)"
        except Exception:
            pass

    # Clean spoken text for TTS (convert [jeda singkat] to natural pause '...')
    tts_text = dialog.replace("[jeda singkat]", "...").replace("[Jeda singkat]", "...")
    display_text = tts_text.replace("  ", " ").strip()
    words = display_text.split()
    n = len(words)
    c1 = max(1, int(n * 0.34))
    c2 = max(c1 + 1, int(n * 0.72))
    return {
        "full_dialog": dialog,
        "tts_text": tts_text,
        "hook": " ".join(words[:c1]),
        "solusi": " ".join(words[c1:c2]),
        "cta": " ".join(words[c2:]),
        "engine": engine,
    }


async def _tts_edge_async(text: str, out_mp3: Path, voice: str = "id-ID-GadisNeural") -> None:
    import edge_tts

    # Speed 1.08x (+8%) for energetic TikTok/Shopee creator pacing
    comm = edge_tts.Communicate(text, voice=voice, rate="+8%")
    await comm.save(str(out_mp3))


def build_master_prompts(
    topic: str,
    character: str = "24-year-old Indonesian woman",
    room: str = "cozy minimalist bedroom with soft window daylight",
    outfit: str = "oversized beige cotton t-shirt",
    product_desc: str = "",
) -> dict[str, Any]:
    """Build Master Prompt Visual (Img2Img) + Motion (Kling/Veo/Runway/Seedance) + Voice settings."""
    p_desc = product_desc.strip() or f"{topic} in authentic retail packaging"
    visual_prompt = (
        f"Candid front-facing smartphone selfie photo of a {character} in a casual {room}, "
        f"holding {p_desc} naturally in one hand near chest level. Wearing a relaxed {outfit}, "
        "light natural makeup, messy casual hair. Shot on iPhone 15 front camera, soft natural window daylight coming from the side, "
        "realistic skin texture with visible pores, slight natural imperfections, subtle motion blur, "
        "authentic UGC creator vibe, 9:16 vertical aspect ratio. "
        "--no studio lighting, plastic skin, airbrushed, overly symmetrical, watermark"
    )
    motion_prompt = (
        f"Handheld smartphone selfie video of the {character} talking naturally to the camera while slightly gesturing "
        f"with her free hand and showing the {topic} closer to the lens. Subtle natural head nods, expressive eyebrow movements, "
        "natural blinking, genuine warm smile. Slight organic handheld camera shake as if holding the phone in one hand. "
        "Natural indoor window lighting, authentic amateur TikTok review style, realistic fabric folds and skin movement, 9:16 vertical video."
    )
    return {
        "visual_reference_prompt": visual_prompt,
        "motion_video_prompt": motion_prompt,
        "voice_and_lipsync_settings": {
            "stability": "35% - 45%",
            "speed": "1.08x (range 1.05x - 1.10x)",
            "broll_cutaway_window": "00:05 - 00:10",
        },
    }


def _synthesize_voiceover(script: dict[str, str], work_dir: Path, ffmpeg: str) -> tuple[Path, float]:
    """Generate spoken Indonesian voiceover MP3 and return (path, duration_sec)."""
    full_text = script.get("tts_text") or f"{script['hook']} {script['solusi']} {script['cta']}"
    voice_mp3 = work_dir / "voiceover.mp3"
    try:
        asyncio.run(_tts_edge_async(full_text, voice_mp3))
        if voice_mp3.exists() and voice_mp3.stat().st_size > 1000:
            dur = _probe_duration(ffmpeg, voice_mp3)
            return voice_mp3, max(8.0, dur)
    except Exception:
        pass

    # Fallback silent track if TTS network fails
    silent_wav = work_dir / "silent.wav"
    subprocess.run(
        [ffmpeg, "-y", "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100:d=12", str(silent_wav)],
        capture_output=True,
        check=True,
    )
    return silent_wav, 12.0


def _probe_duration(ffmpeg: str, media_path: Path) -> float:
    proc = subprocess.run([ffmpeg, "-i", str(media_path)], capture_output=True, text=True, errors="replace")
    for line in proc.stderr.splitlines():
        if "Duration:" in line:
            part = line.split("Duration:", 1)[1].split(",", 1)[0].strip()
            h, m, s = part.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    return 12.0


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _render_presenter_frame(
    w: int,
    h: int,
    t: float,
    total_dur: float,
    topic: str,
    script: dict[str, str],
    fonts: dict[str, ImageFont.ImageFont],
) -> Image.Image:
    """Draw 1 frame of an animated creator/presenter promoting the product."""
    # Cutaway B-Roll Asli window at seconds 5.0 to 10.0 (avoid full 20s AI face)
    is_broll_window = 5.0 <= t < 10.0 and total_dur >= 11.0
    if is_broll_window:
        img = Image.new("RGB", (w, h), (22, 24, 29))
        draw = ImageDraw.Draw(img, "RGBA")
        # Natural indoor table / product close-up B-Roll zoom & pan
        zoom = (t - 5.0) * 10.0
        draw.rectangle((0, 0, w, h), fill=(36, 32, 28))
        draw.polygon([(0, 420), (w, 360), (w, h), (0, h)], fill=(214, 198, 176))
        draw.rounded_rectangle((36, 36, 285, 84), radius=18, fill=(16, 185, 129, 235))
        draw.text((54, 47), "B-ROLL • DEMO PRODUK", font=fonts["badge"], fill=(15, 23, 42))

        bx1, by1 = int(140 - zoom * 0.6), int(250 - zoom * 0.4)
        bx2, by2 = int(580 + zoom * 0.6), int(740 + zoom * 0.4)
        draw.rounded_rectangle((bx1, by1, bx2, by2), radius=34, fill=(15, 23, 42, 248), outline=(251, 191, 36, 255), width=5)
        draw.rounded_rectangle((bx1 + 28, by1 + 26, bx1 + 240, by1 + 66), radius=12, fill=(251, 191, 36, 255))
        draw.text((bx1 + 42, by1 + 34), "BUKTI FISIK / CLOSE-UP", font=fonts["small"], fill=(15, 23, 42))
        wrapped_broll = "\n".join(textwrap.wrap(topic.upper(), width=14)[:4])
        draw.multiline_text((bx1 + 36, by1 + 110), wrapped_broll, font=fonts["card"], fill=(255, 255, 255), spacing=10)
        draw.text((bx1 + 36, by2 - 58), "Detail Bahan & Pemakaian Nyata", font=fonts["small"], fill=(167, 243, 208))
    else:
        img = Image.new("RGB", (w, h), (28, 34, 42))
        draw = ImageDraw.Draw(img, "RGBA")

        # Natural daylight window & cozy bedroom backdrop (no sterile studio)
        draw.rectangle((0, 0, w, h), fill=(38, 42, 48))
        draw.rectangle((40, 80, 290, 560), fill=(226, 238, 248, 42), outline=(255, 255, 255, 55), width=3)

        # Organic handheld smartphone shake + natural creator motion
        shake_x = math.sin(t * 3.7) * 4.0 + math.cos(t * 7.1) * 2.0
        shake_y = math.cos(t * 4.3) * 4.0
        breath = math.sin(t * 2.5) * 4.5
        nod = math.sin(t * 3.2) * 4.0
        gesture = math.sin(t * 4.5) * 14.0
        blink = (t % 3.2) > 3.05
        mouth_open = abs(math.sin(t * 15.0)) * 12.0 + 3.0 if t < (total_dur - 0.5) else 2.0

        # Creator top-left tag
        draw.rounded_rectangle((36, 36, 250, 82), radius=18, fill=(225, 29, 72, 230))
        draw.ellipse((52, 51, 66, 65), fill=(255, 255, 255, 255))
        draw.text((78, 46), "UGC CREATOR REVIEW", font=fonts["badge"], fill=(255, 255, 255))

        cx = int(310 + shake_x)
        cy = int(385 + breath + shake_y)

        # Casual oversized beige t-shirt
        draw.rounded_rectangle((cx - 148, cy + 95, cx + 148, cy + 345), radius=68, fill=(214, 198, 176, 255))
        draw.arc((cx - 50, cy + 75, cx + 50, cy + 135), start=0, end=180, fill=(180, 160, 138), width=5)

        # Neck
        draw.rectangle((cx - 28, cy + 48, cx + 28, cy + 108), fill=(236, 186, 144, 255))

        # Hair back
        hy = int(cy - 30 + nod)
        draw.ellipse((cx - 102, hy - 108, cx + 102, hy + 88), fill=(32, 26, 22, 255))

        # Head / Face
        draw.ellipse((cx - 86, hy - 86, cx + 86, hy + 96), fill=(240, 194, 152, 255))
        draw.chord((cx - 90, hy - 96, cx + 90, hy + 10), start=180, end=360, fill=(32, 26, 22, 255))

        # Eyes
        for ex in (cx - 34, cx + 34):
            if blink:
                draw.line((ex - 14, hy - 8, ex + 14, hy - 8), fill=(30, 27, 24), width=4)
            else:
                draw.ellipse((ex - 13, hy - 18, ex + 13, hy + 4), fill=(255, 255, 255))
                draw.ellipse((ex - 6, hy - 14, ex + 6, hy - 2), fill=(15, 23, 42))
                draw.ellipse((ex - 2, hy - 12, ex + 2, hy - 8), fill=(255, 255, 255))

        # Eyebrows
        draw.arc((cx - 50, hy - 34, cx - 16, hy - 18), start=190, end=350, fill=(30, 27, 24), width=4)
        draw.arc((cx + 16, hy - 34, cx + 50, hy - 18), start=190, end=350, fill=(30, 27, 24), width=4)

        # Lip-synced expressive mouth
        my = hy + 42
        draw.rounded_rectangle(
            (cx - 24, int(my - mouth_open / 2), cx + 24, int(my + mouth_open / 2 + 6)),
            radius=10,
            fill=(159, 18, 57, 255),
            outline=(255, 255, 255, 160),
            width=2,
        )

        # Hand holding Product Showcase Card near chest/lens
        card_x = int(435 + shake_x * 0.7)
        card_y = int(425 + gesture + shake_y * 0.7)
        draw.rounded_rectangle(
            (card_x, card_y, card_x + 245, card_y + 240),
            radius=22,
            fill=(15, 23, 42, 242),
            outline=(52, 211, 153, 255),
            width=4,
        )
        draw.rounded_rectangle((card_x + 18, card_y + 16, card_x + 175, card_y + 48), radius=10, fill=(245, 158, 11, 255))
        draw.text((card_x + 28, card_y + 22), "REKOMENDASI", font=fonts["small"], fill=(15, 23, 42))
        wrapped_topic = "\n".join(textwrap.wrap(topic.upper(), width=14)[:4])
        draw.multiline_text((card_x + 20, card_y + 68), wrapped_topic, font=fonts["card"], fill=(255, 255, 255), spacing=6)

        draw.line((cx + 125, cy + 160, card_x + 10, card_y + 130), fill=(214, 198, 176, 255), width=36)
        draw.ellipse((card_x - 14, card_y + 108, card_x + 22, card_y + 144), fill=(240, 194, 152, 255))

    # Bottom Subtitle / Spoken Script Card
    frac = t / max(total_dur, 0.1)
    if frac < 0.34:
        phase_lbl, spoken = "HOOK", script["hook"]
        phase_col = (52, 211, 153)
    elif frac < 0.70:
        phase_lbl, spoken = "REVIEW", script["solusi"]
        phase_col = (251, 191, 36)
    else:
        phase_lbl, spoken = "CHECKOUT", script["cta"]
        phase_col = (244, 63, 94)

    draw.rounded_rectangle((32, 810, w - 32, 1175), radius=26, fill=(6, 15, 26, 238), outline=phase_col, width=3)
    draw.rounded_rectangle((56, 832, 188, 868), radius=10, fill=phase_col)
    draw.text((70, 838), phase_lbl, font=fonts["badge"], fill=(15, 23, 42))

    wrapped_sub = "\n".join(textwrap.wrap(spoken, width=28)[:4])
    draw.multiline_text((56, 888), wrapped_sub, font=fonts["sub"], fill=(248, 250, 252), spacing=10)

    # Progress bar at bottom of subtitle card
    bar_w = int((w - 112) * min(1.0, max(0.0, frac)))
    draw.rounded_rectangle((56, 1130, w - 56, 1144), radius=7, fill=(30, 41, 59, 255))
    if bar_w > 10:
        draw.rounded_rectangle((56, 1130, 56 + bar_w, 1144), radius=7, fill=phase_col)

    return img


def generate_video(topic: str, duration: int = 12, problem: str = "", benefit: str = "") -> dict:
    """Generate animated presenter + Indonesian voiceover MP4 video."""
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    ffmpeg = _find_ffmpeg()
    now_wib = datetime.now(WIB_TZ)
    slug = "".join(c if c.isalnum() else "_" for c in topic.lower()).strip("_")[:28] or "promo"
    out_mp4 = OUTPUTS_DIR / f"video_{slug}_{now_wib.strftime('%Y%m%d_%H%M%S')}.mp4"

    script = _generate_ai_script(topic, problem=problem, benefit=benefit)
    master_prompts = build_master_prompts(topic)
    ltx2_prompt = f"{master_prompts['motion_video_prompt']} Spoken Indonesian dialogue: \"{script['tts_text']}\""
    prompts_json = OUTPUTS_DIR / f"prompts_{slug}_{now_wib.strftime('%Y%m%d_%H%M%S')}.json"
    prompts_json.write_text(
        json.dumps({"topic": topic, "script": script, "ltx2_combined_prompt": ltx2_prompt, **master_prompts}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    if _try_ltx2_fal(ltx2_prompt, out_mp4):
        return {
            "ok": True,
            "topic": topic,
            "engine": "LTX-2 (fal.ai Audio+Video 9:16)",
            "script": script,
            "master_prompts_file": str(prompts_json),
            "duration_sec": round(_probe_duration(ffmpeg, out_mp4), 1),
            "generated_at_wib": now_wib.strftime("%d/%m/%Y %H:%M:%S WIB"),
            "video_path": str(out_mp4),
            "size_bytes": out_mp4.stat().st_size,
            "media_tag": f"MEDIA:{out_mp4}",
        }
    fonts = {
        "badge": _load_font(20, bold=True),
        "small": _load_font(18, bold=True),
        "card": _load_font(28, bold=True),
        "sub": _load_font(34, bold=True),
    }

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        audio_path, audio_dur = _synthesize_voiceover(script, tmp_dir, ffmpeg)
        total_dur = max(float(duration), audio_dur + 0.5)
        fps = 15
        total_frames = int(math.ceil(total_dur * fps))
        w, h = 720, 1280

        for idx in range(total_frames):
            frame = _render_presenter_frame(w, h, idx / fps, total_dur, topic, script, fonts)
            frame.save(tmp_dir / f"frame_{idx:04d}.jpg", quality=88)

        cmd = [
            ffmpeg,
            "-y",
            "-framerate", str(fps),
            "-i", str(tmp_dir / "frame_%04d.jpg"),
            "-i", str(audio_path),
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-preset", "veryfast",
            "-c:a", "aac",
            "-b:a", "128k",
            "-shortest",
            str(out_mp4),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        if proc.returncode != 0 or not out_mp4.exists():
            raise RuntimeError(proc.stderr[-500:] if proc.stderr else f"ffmpeg exit={proc.returncode}")

    return {
        "ok": True,
        "topic": topic,
        "engine": script["engine"],
        "script": script,
        "master_prompts_file": str(prompts_json),
        "duration_sec": round(total_dur, 1),
        "generated_at_wib": now_wib.strftime("%d/%m/%Y %H:%M:%S WIB"),
        "video_path": str(out_mp4),
        "size_bytes": out_mp4.stat().st_size,
        "media_tag": f"MEDIA:{out_mp4}",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate animated presenter MP4 promo video.")
    parser.add_argument("--topic", required=True, help="Video topic or product name")
    parser.add_argument("--problem", default="", help="Main user problem solved by the product")
    parser.add_argument("--benefit", default="", help="Main product benefit")
    parser.add_argument("--duration", type=int, default=10, help="Minimum duration in seconds")
    parser.add_argument("--whatsapp", action="store_true", help="Print WhatsApp-ready message with MEDIA:<path>")
    args = parser.parse_args()

    res = generate_video(args.topic, duration=args.duration, problem=args.problem, benefit=args.benefit)
    if args.whatsapp:
        print(
            f"🎬 *Video Presenter Promo Siap!* ({res['generated_at_wib']})\n"
            f"📌 *Topik:* {res['topic']}\n"
            f"🗣️ *Suara:* Presenter Indonesia ({res['engine']})\n"
            f"⏱️ *Durasi:* {res['duration_sec']} detik | *Ukuran:* {res['size_bytes']:,} bytes\n"
            f"{res['media_tag']}"
        )
    else:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
