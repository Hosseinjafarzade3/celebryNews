import os
import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("GNEWS_API_KEY")


# ---------------- FETCH NEWS ----------------
def get_latest_celebrity_news():
    url = "https://gnews.io/api/v4/top-headlines"

    params = {
        "category": "entertainment",
        "lang": "en",
        "country": "us",
        "max": 10,
        "sortby": "publishedAt",
        "apikey": API_KEY
    }

    response = requests.get(url, params=params, timeout=20)
    response.raise_for_status()

    data = response.json()
    return data.get("articles", [])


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
    save_to_file(articles, run_folder)