from openai import OpenAI
import re
import json
import os
from dotenv import load_dotenv
import sys

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


# ---------------- JSON CLEAN ----------------
def extract_json(text):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", text)
        if not match:
            raise ValueError("No JSON found in model output")
        return json.loads(match.group())


# ---------------- LOAD IDEAS ----------------
def load_ideas(run_folder):
    file_path = os.path.join(run_folder, "ideas.txt")

    if not os.path.exists(file_path):
        raise FileNotFoundError(f"ideas.txt not found in {run_folder}")

    with open(file_path, "r", encoding="utf-8") as f:
        return f.read()


# ---------------- AI SELECTION ----------------
def choose_best_ideas(text):
    prompt = f"""
You are a viral video idea selector.

From the following news list, choose the TOP 3 best ideas for viral videos.

Rules:
- prefer famous people
- prefer scandals, accidents, arrests, shocking events
- choose EXACTLY 3 different items
- return STRICT JSON only

Also generate image search keywords for each idea.

Keywords rules:
- 2 to 5 keywords
- must be visual and searchable
- include person + event context

Format:
{{
  "ideas": [
    {{
      "selected_index": int,
      "person": string,
      "idea": string,
      "link": string,
      "keywords": ["keyword1", "keyword2"]
    }},
    {{
      "selected_index": int,
      "person": string,
      "idea": string,
      "link": string,
      "keywords": ["keyword1", "keyword2"]
    }},
    {{
      "selected_index": int,
      "person": string,
      "idea": string,
      "link": string,
      "keywords": ["keyword1", "keyword2"]
    }}
  ]
}}

NEWS:
{text}
"""

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        temperature=0.4,
    )

    return extract_json(response.choices[0].message.content)


# ---------------- SAFE FOLDER ----------------
def safe_folder_name(name):
    name = name.strip().replace(" ", "_")
    name = re.sub(r"[^A-Za-z0-9_\-]", "", name)
    return name or "unknown_person"


def create_person_folder(run_folder, person):
    base = safe_folder_name(person)
    folder_path = os.path.join(run_folder, base)

    if not os.path.exists(folder_path):
        os.makedirs(folder_path, exist_ok=True)
        return folder_path

    idx = 2
    while True:
        candidate = os.path.join(run_folder, f"{base}_{idx}")
        if not os.path.exists(candidate):
            os.makedirs(candidate, exist_ok=True)
            return candidate
        idx += 1


# ---------------- SAVE RESULTS ----------------
def save_results(result, run_folder):
    ideas = result.get("ideas", [])

    if not isinstance(ideas, list):
        raise ValueError("Invalid output format")

    for item in ideas:
        person = item.get("person", "unknown")
        idea = item.get("idea", "")
        link = item.get("link", "")
        keywords = item.get("keywords", [])

        person_folder = create_person_folder(run_folder, person)

        with open(os.path.join(person_folder, "idea.txt"), "w", encoding="utf-8") as f:
            f.write(f"{idea}\n\n{link}")

        with open(os.path.join(person_folder, "keywords.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(keywords))

        with open(os.path.join(person_folder, "selection.json"), "w", encoding="utf-8") as f:
            json.dump(item, f, ensure_ascii=False, indent=2)

        print(f"Saved -> {person_folder}")


# ---------------- ENTRY ----------------
if __name__ == "__main__":

    run_folder = sys.argv[1]

    ideas_text = load_ideas(run_folder)
    result = choose_best_ideas(ideas_text)

    save_results(result, run_folder)