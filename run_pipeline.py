import os
import sys
import json
import time
import pickle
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

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def append_log(log_file, message):
    line = f"[{now_iso()}] {message}\n"
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(line)


# ===================== LOAD RUN_DATE FROM CONFIG =====================
def get_run_date():
    try:
        import importlib.util
        config_path = os.path.join(PROJECT_ROOT, "config.py")
        spec = importlib.util.spec_from_file_location("config", config_path)
        config = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(config)
        run_date = getattr(config, "RUN_DATE", None)
        if run_date:
            # Validate format
            datetime.strptime(run_date, "%Y-%m-%d")
            return run_date
    except Exception:
        pass
    return None


# ===================== AUTO RESUME CORE =====================
def find_last_batch(date=None):
    if not os.path.exists(OUTPUT_ROOT):
        return None

    if date:
        search_root = os.path.join(OUTPUT_ROOT, date)
        if not os.path.exists(search_root):
            return None
    else:
        search_root = OUTPUT_ROOT

    batches = []
    for root, _, files in os.walk(search_root):
        if "manifest.json" in files:
            batches.append(root)

    if not batches:
        return None

    def batch_sort_key(folder):
        manifest = load_manifest(folder)
        if manifest and manifest.get("created_at"):
            try:
                return datetime.fromisoformat(manifest["created_at"])
            except ValueError:
                pass
        # fallback only if manifest is missing/corrupt/unreadable
        return datetime.fromtimestamp(os.path.getmtime(folder))

    return max(batches, key=batch_sort_key)


def create_batch_folder(date=None):
    date_str = date if date else datetime.now().strftime("%Y-%m-%d")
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
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def save_manifest(run_folder, manifest):
    with open(manifest_path(run_folder), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)


# ===================== AUTH (now actually validates the token) =====================
def ensure_auth():
    token_path = os.path.join(PROJECT_ROOT, "token.pickle")
    auth_script = os.path.join(PROJECT_ROOT, "auth_youtube.py")

    def run_auth_script():
        result = subprocess.run(
            [sys.executable, auth_script],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "no output captured").strip()
            raise RuntimeError(f"YouTube authentication failed: {detail}")

    if not os.path.exists(token_path) or os.path.getsize(token_path) == 0:
        run_auth_script()
        return

    try:
        with open(token_path, "rb") as f:
            creds = pickle.load(f)
    except Exception:
        # token file exists but is unreadable/corrupt -> re-authenticate
        run_auth_script()
        return

    if creds and getattr(creds, "valid", False):
        return

    if creds and getattr(creds, "expired", False) and getattr(creds, "refresh_token", None):
        try:
            from google.auth.transport.requests import Request
            creds.refresh(Request())
            with open(token_path, "wb") as f:
                pickle.dump(creds, f)
            return
        except Exception:
            pass  # refresh failed (e.g. revoked) -> fall through to full re-auth

    run_auth_script()


# ===================== OUTPUT VALIDATION =====================
def expected_output_exists(step_name, run_folder):
    single_file_checks = {
        "ideas": "ideas.txt",
        "idea": "selection.json",
        "scenario": "scenario.txt",
        "TTS": "audio.wav",
        "timestamps": "output.srt",
        "gifs": "gif_plan.json",
        "edit": "final_video.mp4",
        "thumbnail": "thumbnail.jpg",
    }

    if step_name in single_file_checks:
        target = single_file_checks[step_name]
        for root, _, files in os.walk(run_folder):
            if target in files:
                return True
        return False

    if step_name == "image":
        for root, _, files in os.walk(run_folder):
            if os.path.basename(root) == "images" and any(
                f.lower().endswith(IMAGE_EXTS) for f in files
            ):
                return True
        return False

    if step_name == "upload_youtube":
        # no local artifact is produced by a successful upload; exit code is the only signal we have
        return True

    return True


# ===================== RUN STEP =====================
def run_script(script_name, run_folder, step_name, manifest):
    script_path = os.path.join(PROJECT_ROOT, script_name)
    batch_log = log_path(run_folder)

    step_info = manifest["steps"][step_name]
    step_info["status"] = "running"
    step_info["started_at"] = now_iso()
    manifest["current_step"] = step_name
    save_manifest(run_folder, manifest)
    append_log(batch_log, f"START {step_name}")

    result = subprocess.run(
        [sys.executable, script_path, run_folder],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )

    if result.stdout.strip():
        append_log(batch_log, f"[{step_name}] stdout:\n{result.stdout.strip()}")
    if result.stderr.strip():
        append_log(batch_log, f"[{step_name}] stderr:\n{result.stderr.strip()}")

    if result.returncode != 0:
        error_detail = result.stderr.strip() or result.stdout.strip() or "no output captured"
        raise RuntimeError(error_detail)

    if not expected_output_exists(step_name, run_folder):
        raise RuntimeError(
            f"Step '{step_name}' exited successfully but its expected output was not found"
        )

    step_info["status"] = "done"
    step_info["finished_at"] = now_iso()
    save_manifest(run_folder, manifest)
    append_log(batch_log, f"DONE {step_name}")


# ===================== PIPELINE =====================
def run_pipeline(run_folder=None):

    run_date = get_run_date()

    if run_date:
        print(f"RUN_DATE set in config.py: {run_date}")

    # AUTO RESUME
    if run_folder is None:
        last = find_last_batch(date=run_date)

        if last:
            manifest = load_manifest(last)
            if manifest and manifest.get("status") in ["running", "failed"]:
                run_folder = last

    # create new only if no resume
    if run_folder is None:
        run_folder = create_batch_folder(date=run_date)
        init_manifest(run_folder)

    manifest = load_manifest(run_folder)
    if manifest is None:
        manifest = init_manifest(run_folder)

    print("Batch folder:", run_folder)
    append_log(log_path(run_folder), f"Pipeline run started for batch {os.path.basename(run_folder)}")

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
                step_info["retries"] = retries
                manifest["errors"].append({
                    "step": step_name,
                    "attempt": retries + 1,
                    "time": now_iso(),
                    "error": str(e),
                })
                save_manifest(run_folder, manifest)
                append_log(log_path(run_folder), f"FAILED {step_name} (attempt {retries + 1}): {e}")

                retries += 1
                time.sleep(RETRY_SLEEP_SECONDS)

                if retries > MAX_RETRIES:
                    manifest["status"] = "failed"
                    save_manifest(run_folder, manifest)
                    return

    manifest["status"] = "completed"
    manifest["current_step"] = None
    save_manifest(run_folder, manifest)
    append_log(log_path(run_folder), "Pipeline completed")
    print("DONE")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-folder", default=None)
    args = parser.parse_args()

    run_pipeline(args.run_folder)