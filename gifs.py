import os
import json
from openai import OpenAI
from dotenv import load_dotenv
import sys

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


# ---------------- LOAD SRT ----------------
def load_srt(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


# ---------------- LOAD GIF LIST ----------------
def load_allowed_gifs():
    path = os.path.join("gifs", "gifs.txt")

    with open(path, "r", encoding="utf-8") as f:
        gifs = [line.strip() for line in f if line.strip()]

    if not gifs:
        raise FileNotFoundError("gifs.txt is empty")

    return gifs


# ---------------- AI PICKER ----------------
def choose_gif_moments(srt_text, allowed_gifs):
    gif_list = "\n".join(f"- {g}" for g in allowed_gifs)

    prompt = f"""
You are a professional video editor.

From this SRT, select 3 to 8 moments where GIFs should appear.

Return STRICT JSON in this EXACT format:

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
- return ONLY JSON (no text)
- MUST use key name "items"
- each item must contain:
  - start (seconds)
  - end (seconds)
  - gif
- duration 1.5 to 4 seconds
- no overlaps
- use ONLY these GIF names:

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

    data = json.loads(response.choices[0].message.content)
    items = data.get("items", [])

    allowed_set = set(allowed_gifs)
    cleaned = []

    for item in items:
        try:
            start = float(item.get("start", -1))
            end = float(item.get("end", -1))
            gif = str(item.get("gif", "")).strip()

            if start < 0 or end <= start:
                continue

            # validate gif exists in allowed list AND actually exists in folder
            if gif not in allowed_set:
                continue

            gif_path = os.path.join("gifs", gif)
            if not os.path.exists(gif_path):
                print(f"WARNING: missing gif file -> {gif}")
                continue

            cleaned.append({
                "start": round(start, 2),
                "end": round(end, 2),
                "gif": gif
            })

        except Exception:
            continue

    return cleaned


# ---------------- SAVE ----------------
def save_gif_plan(folder, plan):
    path = os.path.join(folder, "gif_plan.json")

    with open(path, "w", encoding="utf-8") as f:
        json.dump({"items": plan}, f, indent=2, ensure_ascii=False)

    print(f"Saved -> {path}")


# ---------------- MAIN ----------------
if __name__ == "__main__":

    run_folder = sys.argv[1]

    srt_files = []

    for root, _, files in os.walk(run_folder):
        if "output.srt" in files:
            srt_files.append(os.path.join(root, "output.srt"))

    if not srt_files:
        raise FileNotFoundError("No output.srt found in batch")

    allowed_gifs = load_allowed_gifs()

    print(f"Found {len(srt_files)} SRT files")

    for srt_path in srt_files:

        folder = os.path.dirname(srt_path)

        print(f"Creating GIF plan: {folder}")

        srt_text = load_srt(srt_path)
        plan = choose_gif_moments(srt_text, allowed_gifs)

        save_gif_plan(folder, plan)

    print("All GIF plans generated.")