import os
import sys
import json
import time
import argparse
import subprocess
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
OUTPUT_ROOT = os.path.join(PROJECT_ROOT, "output")

STEPS = [
    "ideas.py",
    "idea.py",
    "scenario.py",
    "TTS.py",
    "timestamps.py",
    "gifs.py",
    "image.py",
    "edit.py",
    "thumbnail.py",
    "upload_youtube.py",
]

MAX_RETRIES = 2
RETRY_SLEEP_SECONDS = 3


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def append_log(log_path, message):
    line = f"[{now_iso()}] {message}\n"
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(line)


# ===================== AUTO RESUME CORE =====================
def find_last_batch():
    if not os.path.exists(OUTPUT_ROOT):
        return None

    batches = []
    for root, _, files in os.walk(OUTPUT_ROOT):
        if "manifest.json" in files:
            batches.append(root)

    if not batches:
        return None

    return max(batches, key=os.path.getmtime)


def create_batch_folder():
    date_str = datetime.now().strftime("%Y-%m-%d")
    time_str = datetime.now().strftime("%H%M%S")

    day_folder = os.path.join(OUTPUT_ROOT, date_str)
    os.makedirs(day_folder, exist_ok=True)

    batch_folder = os.path.join(day_folder, f"batch_{time_str}")

    suffix = 1
    final_folder = batch_folder
    while os.path.exists(final_folder):
        final_folder = f"{batch_folder}_{suffix}"
        suffix += 1

    os.makedirs(final_folder, exist_ok=True)
    return final_folder


def manifest_path(run_folder):
    return os.path.join(run_folder, "manifest.json")


def log_path(run_folder):
    return os.path.join(run_folder, "pipeline.log")


def init_manifest(run_folder):
    manifest = {
        "batch_id": os.path.basename(run_folder),
        "created_at": now_iso(),
        "status": "running",
        "current_step": None,
        "steps": {
            os.path.splitext(step)[0]: {
                "script": step,
                "status": "pending",
                "retries": 0,
                "started_at": None,
                "finished_at": None,
                "error": None,
            }
            for step in STEPS
        },
        "errors": [],
    }
    save_manifest(run_folder, manifest)
    return manifest


def load_manifest(run_folder):
    path = manifest_path(run_folder)
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_manifest(run_folder, manifest):
    with open(manifest_path(run_folder), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)


# ===================== FIXED AUTH =====================
def ensure_auth():
    import pickle

    token_path = os.path.join(PROJECT_ROOT, "token.pickle")

    if os.path.exists(token_path) and os.path.getsize(token_path) > 0:
        return

    auth_script = os.path.join(PROJECT_ROOT, "auth_youtube.py")

    result = subprocess.run(
        [sys.executable, auth_script],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        raise RuntimeError("YouTube authentication failed")


# ===================== OUTPUT CHECK =====================
def expected_output_exists(step_name, run_folder):
    checks = {
        "ideas": "ideas.txt",
        "scenario": "scenario.txt",
        "TTS": "audio.wav",
        "timestamps": "output.srt",
        "edit": "final_video.mp4",
        "thumbnail": "thumbnail.jpg",
    }

    if step_name in checks:
        target = checks[step_name]
        for root, _, files in os.walk(run_folder):
            if target in files:
                return True

    if step_name == "upload_youtube":
        return True

    return True


# ===================== RUN STEP =====================
def run_script(script_name, run_folder, step_name, manifest):
    script_path = os.path.join(PROJECT_ROOT, script_name)

    step_info = manifest["steps"][step_name]
    step_info["status"] = "running"
    step_info["started_at"] = now_iso()
    manifest["current_step"] = step_name
    save_manifest(run_folder, manifest)

    result = subprocess.run(
        [sys.executable, script_path, run_folder],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr)

    step_info["status"] = "done"
    step_info["finished_at"] = now_iso()
    save_manifest(run_folder, manifest)


# ===================== PIPELINE =====================
def run_pipeline(run_folder=None):

    # ✅ AUTO RESUME
    if run_folder is None:
        last = find_last_batch()

        if last:
            manifest = load_manifest(last)
            if manifest and manifest.get("status") in ["running", "failed"]:
                run_folder = last

    # create new only if no resume
    if run_folder is None:
        run_folder = create_batch_folder()
        init_manifest(run_folder)

    manifest = load_manifest(run_folder)
    if manifest is None:
        manifest = init_manifest(run_folder)

    print("Batch folder:", run_folder)

    ensure_auth()

    for script_name in STEPS:
        step_name = os.path.splitext(script_name)[0]
        step_info = manifest["steps"][step_name]

        if step_info["status"] == "done":
            continue

        retries = 0

        while retries <= MAX_RETRIES:
            try:
                print("Running:", step_name)

                run_script(script_name, run_folder, step_name, manifest)
                break

            except Exception as e:
                step_info["status"] = "failed"
                step_info["error"] = str(e)
                save_manifest(run_folder, manifest)

                retries += 1
                time.sleep(RETRY_SLEEP_SECONDS)

                if retries > MAX_RETRIES:
                    manifest["status"] = "failed"
                    save_manifest(run_folder, manifest)
                    return

    manifest["status"] = "completed"
    manifest["current_step"] = None
    save_manifest(run_folder, manifest)
    print("DONE")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-folder", default=None)
    args = parser.parse_args()

    run_pipeline(args.run_folder)