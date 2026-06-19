import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.getenv("GNEWS_API_KEY")

MIN_ARTICLES = 3
MAX_RETRIES = 3
RETRY_SLEEP_SECONDS = 5


# ---------------- FETCH NEWS ----------------
def get_latest_celebrity_news():
    if not API_KEY:
        raise EnvironmentError("GNEWS_API_KEY not found in environment")

    url = "https://gnews.io/api/v4/top-headlines"
    params = {
        "category": "entertainment",
        "lang": "en",
        "country": "us",
        "max": 10,
        "sortby": "publishedAt",
        "apikey": API_KEY,
    }

    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = requests.get(url, params=params, timeout=20)
            response.raise_for_status()
            data = response.json()
            return data.get("articles", [])
        except requests.RequestException as e:
            last_error = e
            print(f"GNews request failed (attempt {attempt}/{MAX_RETRIES}): {e}")
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_SLEEP_SECONDS)

    raise RuntimeError(f"GNews request failed after {MAX_RETRIES} attempts: {last_error}")


# ---------------- SAVE IDEAS ----------------
def save_to_file(articles, run_folder):
    file_path = os.path.join(run_folder, "ideas.txt")
    with open(file_path, "w", encoding="utf-8") as f:
        for i, article in enumerate(articles):
            title = article.get("title", "").strip()
            desc = article.get("description", "").strip()
            url = article.get("url", "").strip()
            f.write(f"[{i}]\n")
            f.write(f"{title}\n")
            f.write(f"{desc}\n")
            f.write(f"{url}\n")
            f.write("-" * 50 + "\n")
    print(f"Saved {len(articles)} ideas -> {file_path}")


# ---------------- ENTRY (PIPELINE COMPATIBLE) ----------------
if __name__ == "__main__":
    import sys

    run_folder = sys.argv[1]
    articles = get_latest_celebrity_news()

    if len(articles) < MIN_ARTICLES:
        raise RuntimeError(
            f"Only {len(articles)} articles returned by GNews (minimum {MIN_ARTICLES} required) -- "
            "possible quota exhaustion, API issue, or no entertainment news available right now."
        )

    save_to_file(articles, run_folder)