import os
import sys
import time
import whisperx
from concurrent.futures import ProcessPoolExecutor, as_completed, TimeoutError


# ---------------- TIME FORMAT ----------------
def format_time(seconds):
    ms = int((seconds - int(seconds)) * 1000)
    s = int(seconds) % 60
    m = (int(seconds) // 60) % 60
    h = int(seconds) // 3600
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


# ---------------- WORKER ----------------
def process_audio(audio_file, device="cpu"):
    folder = os.path.dirname(audio_file)
    print(f"Processing: {folder}")

    try:
        model = whisperx.load_model("small", device)
        result = model.transcribe(audio_file, batch_size=4)
    except Exception as e:
        print(f"Transcribe failed: {audio_file} -> {e}")
        return False

    language = result.get("language", "en")

    if not result.get("segments"):
        print(f"WARNING: empty segments -> {audio_file}")
        return False

    # -------- ALIGN MODEL SAFE LOAD --------
    try:
        align_model, metadata = whisperx.load_align_model(
            language_code=language,
            device=device
        )
    except Exception as e:
        print(f"Align model load failed ({language}) -> {audio_file} -> {e}")
        return False

    # -------- ALIGN --------
    try:
        result_aligned = whisperx.align(
            result["segments"],
            align_model,
            metadata,
            audio_file,
            device
        )
    except Exception as e:
        print(f"Align failed: {audio_file} -> {e}")
        return False

    if not result_aligned.get("segments"):
        print(f"WARNING: aligned segments empty -> {audio_file}")
        return False

    # -------- SAVE SRT --------
    srt_path = os.path.join(folder, "output.srt")

    with open(srt_path, "w", encoding="utf-8") as f:
        for i, seg in enumerate(result_aligned["segments"], 1):
            start = format_time(seg["start"])
            end = format_time(seg["end"])
            text = seg["text"].strip()
            f.write(f"{i}\n{start} --> {end}\n{text}\n\n")

    print(f"SRT saved -> {srt_path}")
    return True


# ---------------- MAIN ----------------
if __name__ == "__main__":
    run_folder = sys.argv[1]

    audio_files = []
    for root, _, files in os.walk(run_folder):
        if "audio.wav" in files:
            if os.path.exists(os.path.join(root, "output.srt")):
                continue
            audio_files.append(os.path.join(root, "audio.wav"))

    if not audio_files:
        print("No new audio files to process.")
        sys.exit(0)

    device = "cpu"
    print(f"Found {len(audio_files)} audio files")

    max_workers = 2
    timeout_sec = 600

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(process_audio, audio_file, device): audio_file
            for audio_file in audio_files
        }

        for future in as_completed(futures):
            audio_file = futures[future]
            try:
                future.result(timeout=timeout_sec)
            except TimeoutError:
                print(f"TIMEOUT: {audio_file}")
            except Exception as e:
                print(f"FAILED: {audio_file} -> {e}")

    print("All SRT files generated.")