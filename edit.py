import os
import json
import math
import random
import numpy as np
from PIL import Image, ImageFilter, ImageEnhance, ImageDraw, ImageFont
from config import CHANNEL_NAME

from moviepy import (
    VideoClip,
    AudioFileClip,
    CompositeVideoClip,
    VideoFileClip,
    concatenate_videoclips,
)
from moviepy.video.fx.FadeIn import FadeIn
from moviepy.video.fx.FadeOut import FadeOut
from moviepy.video.fx.Resize import Resize
from moviepy.video.fx.Loop import Loop


TARGET_W = 1920
TARGET_H = 1080
FPS = 30
TRANSITION = 0.5

GIFS_DIR = "gifs"
GIF_PLAN_FILE = "gif_plan.json"
CHANNEL_NAME = CHANNEL_NAME


# ---------------- LOAD FONT ONCE ----------------
def get_channel_font():
    font_paths = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibrib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Arial.ttf",
    ]
    for fp in font_paths:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, 40)
            except Exception:
                continue
    return ImageFont.load_default()


CHANNEL_FONT = get_channel_font()


# ---------------- PRE-RENDER WATERMARK ----------------
def get_watermark_overlay():
    text = CHANNEL_NAME
    dummy = Image.new("RGBA", (TARGET_W, 100), (0, 0, 0, 0))
    draw = ImageDraw.Draw(dummy)

    try:
        bbox = draw.textbbox((0, 0), text, font=CHANNEL_FONT)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    except AttributeError:
        tw, th = draw.textsize(text, font=CHANNEL_FONT)

    pad_x, pad_y = 16, 8
    w, h = tw + pad_x * 2, th + pad_y * 2

    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    draw.text((pad_x + 2, pad_y + 2), text,
              font=CHANNEL_FONT, fill=(0, 0, 0, 180))
    draw.text((pad_x, pad_y), text,
              font=CHANNEL_FONT, fill=(255, 255, 255, 230))

    return np.array(img), (TARGET_W - w) // 2, 40


WATERMARK_ARRAY, WM_X, WM_Y = get_watermark_overlay()


# ---------------- EASING ----------------
def ease_in_out_cubic(t):
    return 4 * t**3 if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2


# ---------------- CINEMATIC FRAME ----------------
def make_cinematic_frame(frame, target_w, target_h, zoom, pan_x=0.5, pan_y=0.5, watermark_alpha=1.0):
    img = Image.fromarray(frame).convert("RGB")
    w, h = img.size
    img_aspect = w / h
    target_aspect = target_w / target_h

    if img_aspect < target_aspect * 0.75:
        scale_bg = max(target_w / w, target_h / h) * 1.4
        bg = img.resize((int(w * scale_bg), int(h * scale_bg)), Image.Resampling.LANCZOS)
        left = (bg.width - target_w) // 2
        top = (bg.height - target_h) // 2
        bg = bg.crop((left, top, left + target_w, top + target_h))
        bg = bg.filter(ImageFilter.GaussianBlur(radius=30))

        scale_fg = (target_h / h) * zoom * 0.78
        fg_w, fg_h = int(w * scale_fg), int(h * scale_fg)
        fg = img.resize((fg_w, fg_h), Image.Resampling.LANCZOS)

        x = (target_w - fg_w) // 2
        y = int((target_h - fg_h) * pan_y)
        bg.paste(fg, (x, y))
        img = bg
    else:
        scale = max(target_w / w, target_h / h) * zoom
        nw, nh = int(w * scale), int(h * scale)
        img = img.resize((nw, nh), Image.Resampling.LANCZOS)

        left = int((nw - target_w) * pan_x)
        top = int((nh - target_h) * pan_y)
        img = img.crop((left, top, left + target_w, top + target_h))

    arr = np.array(img).astype(np.float32)

    # watermark
    wm = WATERMARK_ARRAY.copy()
    wm_h, wm_w = wm.shape[:2]

    y1, y2 = WM_Y, WM_Y + wm_h
    x1, x2 = WM_X, WM_X + wm_w

    roi = arr[y1:y2, x1:x2]
    fg = wm[:, :, :3].astype(np.float32)
    a = (wm[:, :, 3:4].astype(np.float32) / 255.0) * watermark_alpha

    arr[y1:y2, x1:x2] = fg * a + roi * (1 - a)

    return np.clip(arr, 0, 255).astype(np.uint8)


# ---------------- KEN BURNS ----------------
def make_ken_burns_clip(img_path, duration, effect=None):
    try:
        img = Image.open(img_path).convert("RGB")
    except Exception:
        return None

    w, h = img.size
    frame = np.array(img)
    img_aspect = w / h
    target_aspect = TARGET_W / TARGET_H

    if effect is None:
        if img_aspect < target_aspect * 0.75:
            choices = ["pan_up", "pan_down"]
        elif img_aspect > target_aspect * 1.3:
            choices = ["pan_left", "pan_right"]
        else:
            choices = ["zoom_in", "zoom_out"]
        effect = random.choice(choices)

    profiles = {
        "zoom_in": ((1.0, 0.5, 0.5), (1.15, 0.5, 0.5)),
        "zoom_out": ((1.15, 0.5, 0.5), (1.0, 0.5, 0.5)),
        "pan_left": ((1.08, 0.85, 0.5), (1.08, 0.15, 0.5)),
        "pan_right": ((1.08, 0.15, 0.5), (1.08, 0.85, 0.5)),
        "pan_up": ((1.08, 0.5, 0.85), (1.08, 0.5, 0.15)),
        "pan_down": ((1.08, 0.5, 0.15), (1.08, 0.5, 0.85)),
    }

    (z1, px1, py1), (z2, px2, py2) = profiles[effect]

    def f(t):
        p = ease_in_out_cubic(min(max(t / duration, 0), 1))
        z = z1 + (z2 - z1) * p
        px = px1 + (px2 - px1) * p
        py = py1 + (py2 - py1) * p
        return make_cinematic_frame(frame, TARGET_W, TARGET_H, z, px, py)

    return VideoClip(f, duration=duration).with_effects(
        [FadeIn(TRANSITION), FadeOut(TRANSITION)]
    )


# ---------------- IMAGE LIST ----------------
def list_images(images_folder):
    exts = (".jpg", ".jpeg", ".png", ".webp")
    return [
        os.path.join(images_folder, f)
        for f in sorted(os.listdir(images_folder))
        if f.lower().endswith(exts)
    ]


# ---------------- GIF OVERLAY LOADING ----------------
def load_gif_plan(folder):
    """Load gif_plan.json if it exists. Returns list of items or empty list."""
    path = os.path.join(folder, GIF_PLAN_FILE)
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        items = data.get("items", [])
        if isinstance(items, list):
            return items
    except Exception:
        pass
    return []


def make_gif_overlay(gif_path, start, end, target_w, target_h):
    """
    Load a GIF file and return a VideoClip positioned at bottom-center.
    Handles both animated GIFs and static images.
    """
    try:
        clip = VideoFileClip(gif_path, has_mask=True)
    except Exception:
        return None

    # Resize to reasonable overlay size (max 35% of screen width, max 40% of height)
    max_w = int(target_w * 0.35)
    max_h = int(target_h * 0.40)

    clip_w, clip_h = clip.size
    scale = min(max_w / clip_w, max_h / clip_h, 1.0)
    new_w = int(clip_w * scale)
    new_h = int(clip_h * scale)

    clip = clip.resized(new_size=(new_w, new_h))

    # Position: bottom-center with padding
    pos_x = (target_w - new_w) // 2
    pos_y = target_h - new_h - 60  # 60px from bottom

    clip = clip.with_position((pos_x, pos_y))
    clip = clip.with_start(start)
    clip = clip.with_duration(end - start)

    return clip


def build_gif_overlays(folder, audio_dur):
    """
    Build overlay clips from gif_plan.json, clamped to audio duration.
    Returns list of VideoClip overlays.
    """
    items = load_gif_plan(folder)
    if not items:
        return []

    overlays = []
    allowed_exts = (".gif", ".mp4", ".mov", ".webm")

    for item in items:
        try:
            start = float(item.get("start", 0))
            end = float(item.get("end", start + 2))
            gif_name = str(item.get("gif", "")).strip()

            if not gif_name:
                continue

            # Clamp to audio duration
            start = max(0, start)
            end = min(end, audio_dur)
            if end <= start:
                continue

            # Resolve GIF path
            gif_path = os.path.join(GIFS_DIR, gif_name)
            if not os.path.exists(gif_path):
                # Try with extensions
                found = False
                for ext in allowed_exts:
                    alt = gif_path + ext if not gif_name.lower().endswith(ext) else gif_path
                    if os.path.exists(alt):
                        gif_path = alt
                        found = True
                        break
                if not found:
                    continue

            overlay = make_gif_overlay(gif_path, start, end, TARGET_W, TARGET_H)
            if overlay is not None:
                overlays.append(overlay)

        except Exception:
            continue

    return overlays


# ---------------- MAIN BUILD ----------------
def build_video(folder):
    audio_path = os.path.join(folder, "audio.wav")
    img_folder = os.path.join(folder, "images")
    out = os.path.join(folder, "final_video.mp4")

    images = list_images(img_folder)

    if not images:
        print("No images:", folder)
        return

    audio = AudioFileClip(audio_path)
    audio_dur = audio.duration

    per = audio_dur / len(images)

    clips = []
    for img in images:
        c = make_ken_burns_clip(img, per)
        if c:
            clips.append(c)

    base = concatenate_videoclips(clips, method="compose", padding=-TRANSITION)

    # Build layers: base video first, then GIF overlays, then watermark
    layers = [base]

    # ---- FIX: Load and overlay GIFs from gif_plan.json ----
    gif_overlays = build_gif_overlays(folder, audio_dur)
    if gif_overlays:
        print(f"Overlaying {len(gif_overlays)} GIF(s) from plan")
        layers.extend(gif_overlays)

    final = CompositeVideoClip(layers, size=(TARGET_W, TARGET_H))
    final = final.with_audio(audio)

    final.write_videofile(
        out,
        fps=FPS,
        codec="libx264",
        audio_codec="aac",
        bitrate="8000k"
    )

    audio.close()
    final.close()
    print("Saved:", out)


# ---------------- ENTRY (BATCH-AWARE) ----------------
if __name__ == "__main__":
    import sys

    run_folder = sys.argv[1]

    video_folders = []
    for root, _, files in os.walk(run_folder):
        if "audio.wav" in files and os.path.exists(os.path.join(root, "images")):
            video_folders.append(root)

    for f in video_folders:
        build_video(f)
