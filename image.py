import os
import io
import re
import sys
import requests
from PIL import Image
from dotenv import load_dotenv

load_dotenv()

MAX_IMAGES = 30
MIN_SIZE_KB = 20
MIN_ACCEPTABLE_IMAGES = 5

SERP_API_KEY = os.getenv("SERP_API_KEY")


# ---------------- LOAD KEYWORDS ----------------
def load_keywords(path):
    with open(path, "r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


# ---------------- SEARCH IMAGES ----------------
def search_images(query):
    url = "https://serpapi.com/search.json"

    params = {
        "engine": "google_images",
        "q": query,
        "api_key": SERP_API_KEY,
        "imgSize": "large",
        "safe": "active"
    }

    r = requests.get(url, params=params, timeout=30)
    r.raise_for_status()

    data = r.json()
    images = data.get("images_results", [])

    return [
        img.get("original")
        for img in images
        if img.get("original")
    ]


# ---------------- CLEAN FILE NAME ----------------
def sanitize_filename(name):
    name = re.sub(r"[^A-Za-z0-9_\-]+", "_", name)
    return name.strip("_") or "image"


# ---------------- DOWNLOAD IMAGE ----------------
def save_image(url, path):
    try:
        r = requests.get(url, timeout=20)
        r.raise_for_status()

        if len(r.content) < MIN_SIZE_KB * 1024:
            return False

        img = Image.open(io.BytesIO(r.content)).convert("RGB")

        w, h = img.size

        # only landscape (WARNING: may reduce results significantly)
        if w < h:
            return False

        img.save(path, "JPEG", quality=92, optimize=True)
        return True

    except Exception:
        return False


# ---------------- PROCESS ONE KEYWORDS FILE ----------------
def process_video(keywords_path):
    folder = os.path.dirname(keywords_path)

    keywords = load_keywords(keywords_path)

    img_folder = os.path.join(folder, "images")
    os.makedirs(img_folder, exist_ok=True)

    count = 0
    seen = set()

    print(f"\nProcessing: {os.path.basename(folder)}")

    for keyword in keywords:

        if count >= MAX_IMAGES:
            break

        print(f"Searching: {keyword}")

        try:
            urls = search_images(keyword)
        except Exception as e:
            print(f"Search failed: {e}")
            continue

        for url in urls:

            if count >= MAX_IMAGES:
                break

            if not url or url in seen:
                continue

            seen.add(url)

            filename = f"img_{count:02d}_{sanitize_filename(keyword)}.jpg"
            save_path = os.path.join(img_folder, filename)

            if save_image(url, save_path):
                count += 1
                print(f"Saved: {filename}")

    # ---- WARNING FOR LOW OUTPUT ----
    if count < MIN_ACCEPTABLE_IMAGES:
        print(f"WARNING: very few images saved ({count}) for {os.path.basename(folder)}")

    print(f"Finished -> {count} images")


# ---------------- MAIN ----------------
if __name__ == "__main__":

    if not SERP_API_KEY:
        raise EnvironmentError("SERP_API_KEY not found")

    run_folder = sys.argv[1]

    keyword_files = []

    for root, _, files in os.walk(run_folder):
        if "keywords.txt" in files:
            keyword_files.append(os.path.join(root, "keywords.txt"))

    if not keyword_files:
        raise FileNotFoundError("No keywords.txt found in batch")

    print(f"Found {len(keyword_files)} videos")

    for path in keyword_files:
        process_video(path)

    print("\nAll image downloads completed.")