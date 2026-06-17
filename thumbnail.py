import os
import json
import random
import sys
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageEnhance

# ================== SETTINGS ==================
THUMB_W = 1280
THUMB_H = 720
OUTPUT_NAME = "thumbnail.jpg"

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")

FONT_PATH = "assets/fonts/bold.ttf"

try:
    RESAMPLE = Image.Resampling.LANCZOS
except AttributeError:
    RESAMPLE = Image.LANCZOS


# ================== LOAD CONTEXT ==================
def load_context(folder):
    path = os.path.join(folder, "selection.json")
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass

    path = os.path.join(folder, "idea.txt")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return {"idea": f.readline().strip()}

    return {}


# ================== TEXT PICKER ==================
def pick_thumbnail_text(person="", idea=""):
    corpus = f"{person} {idea}".lower()

    rules = [
        (["arrest", "police", "charged", "jail"], ["CAUGHT!", "ARRESTED?!"]),
        (["scandal", "leak", "exposed"], ["EXPOSED!", "LEAKED!"]),
        (["death", "dies", "dead"], ["SHOCKING!", "TRAGIC!"]),
        (["fight", "beef", "clash"], ["DRAMA!", "BIG FIGHT!"]),
        (["breakup", "divorce"], ["IT'S OVER!", "BROKE UP!"]),
        (["fired", "quit"], ["FIRED!", "GONE!"]),
    ]

    for kws, options in rules:
        if any(k in corpus for k in kws):
            return random.choice(options)

    return random.choice([
        "WHAT HAPPENED?!",
        "YOU WON'T BELIEVE",
        "THIS IS CRAZY",
        "NO WAY!",
    ])


# ================== IMAGE ==================
def list_images(images_folder):
    return [
        os.path.join(images_folder, f)
        for f in os.listdir(images_folder)
        if f.lower().endswith(IMAGE_EXTS)
    ]


def pick_highest_resolution_image(images_folder):
    best_path = None
    best_area = -1

    for path in list_images(images_folder):
        try:
            with Image.open(path) as img:
                w, h = img.size
                area = w * h
                if area > best_area:
                    best_area = area
                    best_path = path
        except Exception:
            continue

    if not best_path:
        raise FileNotFoundError(f"No valid images in {images_folder}")

    return best_path


# ================== FONT ==================
@lru_cache(maxsize=8)
def get_font(size):
    if os.path.exists(FONT_PATH):
        return ImageFont.truetype(FONT_PATH, size)
    return ImageFont.load_default()


# ================== THUMBNAIL ==================
def create_thumbnail(image_path, out_path, text):
    with Image.open(image_path) as img:
        img = img.convert("RGB")

        img = ImageOps.fit(
            img,
            (THUMB_W, THUMB_H),
            method=RESAMPLE,
            centering=(0.5, 0.5),
        )

        img = ImageEnhance.Contrast(img).enhance(1.08)
        img = ImageEnhance.Sharpness(img).enhance(1.1)

        base = img.convert("RGBA")
        overlay = Image.new("RGBA", (THUMB_W, THUMB_H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        draw.rectangle((40, 60, 560, THUMB_H - 60), fill=(0, 0, 0, 150))

        font = get_font(80)

        draw.text(
            (70, 200),
            text.upper(),
            font=font,
            fill=(255, 0, 0, 255),
            stroke_width=6,
            stroke_fill=(0, 0, 0),
        )

        final = Image.alpha_composite(base, overlay).convert("RGB")
        final.save(out_path, quality=95)

    print(f"Saved -> {out_path}")


# ================== MAIN (BATCH-AWARE) ==================
def find_video_folders(run_folder):
    folders = []

    for root, dirs, files in os.walk(run_folder):
        if "images" in dirs:
            img_path = os.path.join(root, "images")
            if any(f.lower().endswith(IMAGE_EXTS) for f in os.listdir(img_path)):
                folders.append(root)

    return sorted(folders)


if __name__ == "__main__":
    run_folder = sys.argv[1]   # 👈 batch input from pipeline

    video_folders = find_video_folders(run_folder)

    print(f"Found {len(video_folders)} folders")

    for folder in video_folders:
        try:
            context = load_context(folder)
            person = context.get("person", "")
            idea = context.get("idea", "")

            images_folder = os.path.join(folder, "images")
            best_image = pick_highest_resolution_image(images_folder)

            text = pick_thumbnail_text(person, idea)
            out_path = os.path.join(folder, OUTPUT_NAME)

            print(f"\n{folder}")
            print(f"Image: {best_image}")
            print(f"Text: {text}")

            create_thumbnail(best_image, out_path, text)

        except Exception as e:
            print("Failed:", folder, e)

    print("\nDONE ALL THUMBNAILS")