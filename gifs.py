import os
import json
from openai import OpenAI
from dotenv import load_dotenv
import sys

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

GIF_FOLDER = "gifs"
GIF_LIST_FILE = os.path.join(GIF_FOLDER, "gifs.txt")


# ---------------- LOAD SRT ----------------
def load_srt(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


# ---------------- LOAD GIF LIST ----------------
def load_allowed_gifs():
    if not os.path.exists(GIF_LIST_FILE):
        raise FileNotFoundError("gifs/gifs.txt not found")

    with open(GIF_LIST_FILE, "r", encoding="utf-8") as f:
        gifs = [line.strip() for line in f if line.strip()]

    if len(gifs) == 0:
        raise ValueError("gifs.txt is empty")

    return gifs


# ---------------- SAFE GPT PARSE ----------------
def safe_parse_json(raw):
    try:
        return json.loads(raw)
    except Exception:
        return {}


# ---------------- AI PICKER ----------------
def choose_gif_moments(srt_text, allowed_gifs):
    gif_list = "\n".join(f"- {g}" for g in allowed_gifs)

    prompt = f"""
You are a professional video editor.

Return ONLY valid JSON.

IMPORTANT FORMAT:
{{
  "items": [
    {{
      "start": 1.0,
      "end": 3.0,
      "gif": "example.gif"
    }}
  ]
}}

Rules:
- MUST use key "items"
- 3 to 8 items
- duration 1.5 to 4 seconds
- no overlaps
- ONLY use these GIF names:
{gif_list}

SRT:
{srt_text}
"""

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        response_format={"type": "json_object"},
        temperature=0.4,
        messages=[{"role": "user", "content": prompt}]
    )

    raw = response.choices[0].message.content
    print("\n--- GPT RAW OUTPUT ---\n", raw, "\n")

    data = safe_parse_json(raw)

    items = data.get("items")

    # 🔥 HARD FALLBACK if model ignores format
    if not isinstance(items, list):
        print("WARNING: invalid or missing 'items', using fallback")

        items = [
            {
                "start": 1.0,
                "end": 3.0,
                "gif": allowed_gifs[0] if allowed_gifs else "default.gif"
            }
        ]

    cleaned = []
    allowed_set = set(allowed_gifs)

    for item in items:
        try:
            start = float(item.get("start", -1))
            end = float(item.get("end", -1))
            gif = str(item.get("gif", "")).strip()

            if end <= start:
                continue

            # clamp duration
            if (end - start) > 5:
                end = start + 4

            # fallback gif if invalid
            if gif not in allowed_set:
                gif = allowed_gifs[0] if allowed_gifs else gif

            cleaned.append({
                "start": round(start, 2),
                "end": round(end, 2),
                "gif": gif
            })

        except Exception:
            continue

    # 🔥 LAST SAFETY NET
    if len(cleaned) == 0:
        print("WARNING: all items filtered, forcing fallback")
        cleaned = [{
            "start": 1.0,
            "end": 3.0,
            "gif": allowed_gifs[0] if allowed_gifs else "default.gif"
        }]

    return cleaned


# ---------------- SAVE ----------------
def save_gif_plan(folder, plan):
    path = os.path.join(folder, "gif_plan.json")

    os.makedirs(folder, exist_ok=True)

    with open(path, "w", encoding="utf-8") as f:
        json.dump({"items": plan}, f, indent=2, ensure_ascii=False)

    print(f"\nSaved GIF plan -> {path}")
    print(f"Total items: {len(plan)}")


# ---------------- MAIN ----------------
if __name__ == "__main__":

    run_folder = sys.argv[1]

    srt_files = []

    for root, _, files in os.walk(run_folder):
        if "output.srt" in files:
            srt_files.append(os.path.join(root, "output.srt"))

    if not srt_files:
        raise FileNotFoundError("No output.srt found")

    allowed_gifs = load_allowed_gifs()

    print(f"Found {len(srt_files)} SRT files")

    for srt_path in srt_files:

        folder = os.path.dirname(srt_path)

        print("\n==============================")
        print("Processing:", folder)

        srt_text = load_srt(srt_path)

        plan = choose_gif_moments(srt_text, allowed_gifs)

        save_gif_plan(folder, plan)

    print("\nAll GIF plans generated.")