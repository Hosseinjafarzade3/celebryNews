import os
import io
import re
import sys
import requests
from PIL import Image
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor, as_completed

load_dotenv()

MAX_IMAGES = 30
MIN_SIZE_KB = 20
MIN_ACCEPTABLE_IMAGES = 5

SERP_API_KEY = os.getenv("SERP_API_KEY")

session = requests.Session()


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
        "imgSize": "any",
        "safe": "active"
    }

    r = session.get(url, params=params, timeout=30)
    r.raise_for_status()

    data = r.json()
    images = data.get("images_results", [])

    return [img.get("original") for img in images if img.get("original")]


# ---------------- CLEAN FILE NAME ----------------
def sanitize_filename(name):
    name = re.sub(r"[^A-Za-z0-9_\-]+", "_", name)
    return name.strip("_") or "image"


# ---------------- FAST SAVE IMAGE ----------------
def save_image(url, path):
    try:
        r = session.get(url, stream=True, timeout=15)
        r.raise_for_status()

        cl = r.headers.get("Content-Length")
        if cl and int(cl) < MIN_SIZE_KB * 1024:
            return False

        buffer = io.BytesIO()
        size = 0

        for chunk in r.iter_content(chunk_size=8192):
            if not chunk:
                continue
            buffer.write(chunk)
            size += len(chunk)

            if size > 10 * 1024 * 1024:  # safety limit 10MB
                return False

        buffer.seek(0)

        img = Image.open(buffer).convert("RGB")

        w, h = img.size
        if w < h:
            return False

        img.save(path, "JPEG", quality=85, optimize=True)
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

    def download_one(url, keyword, index):
        filename = f"img_{index:02d}_{sanitize_filename(keyword)}.jpg"
        save_path = os.path.join(img_folder, filename)
        if save_image(url, save_path):
            return filename
        return None

    for keyword in keywords:

        if count >= MAX_IMAGES:
            break

        print(f"Searching: {keyword}")

        try:
            urls = search_images(keyword)
        except Exception as e:
            print(f"Search failed: {e}")
            continue

        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = []

            idx = count  # FIX: stable index

            for url in urls:
                if count >= MAX_IMAGES:
                    break
                if not url or url in seen:
                    continue

                seen.add(url)
                futures.append(executor.submit(download_one, url, keyword, idx))
                idx += 1

            for f in as_completed(futures):
                filename = f.result()
                if filename:
                    count += 1
                    print(f"Saved: {filename}")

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