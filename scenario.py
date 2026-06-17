import os
import json
from openai import OpenAI
from dotenv import load_dotenv
import sys

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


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
welcome to celebry news channel
- the script will be passed to a text-to-speech engine
"""

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,
    )

    return response.choices[0].message.content.strip()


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

    for path in selection_files:

        folder = os.path.dirname(path)

        data = load_selection(path)

        person = data.get("person", "").strip()
        idea = data.get("idea", "").strip()
        link = data.get("link", "").strip()

        print(f"Generating scenario for: {person}")

        script = generate_scenario(person, idea, link)

        save_scenario(folder, script)

    print("All scenarios generated.")