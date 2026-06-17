import os
import sys
import whisperx
import time


# ---------------- TIME FORMAT ----------------
def format_time(seconds):
    ms = int((seconds - int(seconds)) * 1000)
    s = int(seconds) % 60
    m = (int(seconds) // 60) % 60
    h = int(seconds) // 3600
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


# ---------------- PROCESS AUDIO ----------------
def process_audio(audio_file, model, align_models, device):
    folder = os.path.dirname(audio_file)
    print(f"Processing: {folder}")

    try:
        result = model.transcribe(audio_file, batch_size=4)
    except Exception as e:
        print(f"Transcribe failed: {audio_file} -> {e}")
        return False

    language = result.get("language", "en")

    # lazy-load alignment model per language
    if language not in align_models:
        align_model, metadata = whisperx.load_align_model(
            language_code=language,
            device=device
        )
        align_models[language] = (align_model, metadata)

    align_model, metadata = align_models[language]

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
            srt_path = os.path.join(root, "output.srt")
            # جلوگیری از پردازش دوباره
            if os.path.exists(srt_path):
                continue
            audio_files.append(os.path.join(root, "audio.wav"))

    if not audio_files:
        print("No new audio files to process.")
        sys.exit(0)

    device = "cpu"

    print("Loading WhisperX model...")
    model = whisperx.load_model("small", device)

    align_models = {}

    print(f"Found {len(audio_files)} audio files")

    for audio_file in audio_files:
        start_time = time.time()

        ok = process_audio(audio_file, model, align_models, device)

        # جلوگیری از freeze بی‌نهایت روی یک فایل
        if time.time() - start_time > 600:
            print(f"Timeout on: {audio_file}")
            continue

    print("All SRT files generated.")