import os
import json
from openai import OpenAI
from dotenv import load_dotenv
import sys
from config import CHANNEL_NAME

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

MIN_WORDS = 40
MAX_RETRIES = 2


# ---------------- LOAD ALL SELECTIONS ----------------
def find_selection_files(run_folder):
    files = []
    for root, _, filenames in os.walk(run_folder):
        if "selection.json" in filenames:
            files.append(os.path.join(root, "selection.json"))
    return files


def load_selection(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# ---------------- AI SCRIPT ----------------
def generate_scenario(person, idea, link):
    prompt = f"""
You are a YouTube video script writer.

Write a "video" script based on:
Person: {person}
Idea: {idea}
News link: {link}

Structure:
1. Hook (very strong, 1-2 lines)
2. Story (simple, engaging narration)
3. Ending (open loop to keep viewers watching more videos)

Rules:
- no bullet points
- natural spoken language
- STRICT OUTPUT RULE:
Return ONLY the script.
Do NOT include any title.
Do NOT include labels.
Do NOT include metadata.
Start with this sentence:
welcome to {CHANNEL_NAME} channel
- the script will be passed to a text-to-speech engine
"""
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,
    )
    return response.choices[0].message.content.strip()


def generate_scenario_with_retry(person, idea, link):
    last_error = None
    for attempt in range(1, MAX_RETRIES + 2):
        try:
            script = generate_scenario(person, idea, link)
            word_count = len(script.split()) if script else 0
            if word_count < MIN_WORDS:
                raise ValueError(f"Generated script too short ({word_count} words)")
            return script
        except Exception as e:
            last_error = e
            print(f"Scenario generation failed (attempt {attempt}): {e}")
    raise RuntimeError(f"Failed to generate scenario for '{person}' after retries: {last_error}")


# ---------------- SAVE ----------------
def save_scenario(folder, text):
    path = os.path.join(folder, "scenario.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"Scenario saved -> {path}")


# ---------------- MAIN ----------------
if __name__ == "__main__":
    run_folder = sys.argv[1]
    selection_files = find_selection_files(run_folder)

    if not selection_files:
        raise FileNotFoundError("No selection.json files found.")

    print(f"Found {len(selection_files)} ideas")

    failed_folders = []

    for path in selection_files:
        folder = os.path.dirname(path)
        data = load_selection(path)

        person = data.get("person", "").strip()
        idea = data.get("idea", "").strip()
        link = data.get("link", "").strip()

        if not person and not idea:
            print(f"Skipping {folder}: selection.json has no person/idea content")
            failed_folders.append(folder)
            continue

        print(f"Generating scenario for: {person or idea}")

        try:
            script = generate_scenario_with_retry(person, idea, link)
            save_scenario(folder, script)
        except Exception as e:
            print(f"Failed: {folder} -> {e}")
            failed_folders.append(folder)

    if failed_folders and len(failed_folders) == len(selection_files):
        raise RuntimeError("Scenario generation failed for every idea in this batch")

    if failed_folders:
        print(f"Completed with {len(failed_folders)} failed ideas: {failed_folders}")

    print("All scenarios generated.")