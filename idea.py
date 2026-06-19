from openai import OpenAI
import re
import json
import os
from dotenv import load_dotenv
import sys
from config import IDEA_COUNT

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


# ---------------- JSON CLEAN ----------------
def extract_json(text):
    if not text:
        raise ValueError("Model returned empty content")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Find the first "{" and parse exactly one valid JSON object from
        # there, instead of a greedy regex that can swallow trailing text
        # or multiple objects.
        start = text.find("{")
        if start == -1:
            raise ValueError("No JSON found in model output")
        decoder = json.JSONDecoder()
        obj, _ = decoder.raw_decode(text, start)
        return obj


# ---------------- LOAD IDEAS ----------------
def load_ideas(run_folder):
    file_path = os.path.join(run_folder, "ideas.txt")
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"ideas.txt not found in {run_folder}")
    with open(file_path, "r", encoding="utf-8") as f:
        return f.read()


# ---------------- PROMPT BUILDING ----------------
def build_format_example(count):
    item_template = (
        "    {\n"
        '      "selected_index": int,\n'
        '      "person": string,\n'
        '      "idea": string,\n'
        '      "link": string,\n'
        '      "keywords": ["keyword1", "keyword2"]\n'
        "    }"
    )
    items = ",\n".join([item_template] * count)
    return "{\n  \"ideas\": [\n" + items + "\n  ]\n}"


# ---------------- AI SELECTION ----------------
def choose_best_ideas(text):
    format_example = build_format_example(IDEA_COUNT)

    prompt = f"""
You are a viral video idea selector.

From the following news list, choose the TOP {IDEA_COUNT} best ideas for viral videos.

Rules:
- prefer famous people
- prefer scandals, accidents, arrests, shocking events
- choose EXACTLY {IDEA_COUNT} different item(s)
- return STRICT JSON only

Also generate image search keywords for each idea.
Keywords rules:
- 2 to 5 keywords
- must be visual and searchable
- include person + event context

Format:
{format_example}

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


# ---------------- KEYWORDS SAFETY NET ----------------
def ensure_keywords(item):
    keywords = item.get("keywords") or []
    keywords = [k.strip() for k in keywords if isinstance(k, str) and k.strip()]

    if not keywords:
        fallback = (item.get("person") or item.get("idea") or "celebrity news").strip()
        keywords = [fallback]
        print(f"Warning: model returned no keywords for '{fallback}', using fallback keyword.")

    item["keywords"] = keywords
    return item


# ---------------- SAVE RESULTS ----------------
def save_results(result, run_folder):
    ideas = result.get("ideas", [])
    if not isinstance(ideas, list) or not ideas:
        raise ValueError("Invalid or empty 'ideas' list in model output")

    for item in ideas:
        item = ensure_keywords(item)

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