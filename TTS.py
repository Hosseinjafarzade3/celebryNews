import os
import re
import wave
import sys
from piper import PiperVoice, SynthesisConfig

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
VOICE_MODEL = "en_US-lessac-medium.onnx"

MIN_AUDIO_BYTES = 1024  # a near-empty wav almost certainly means synthesis silently failed

# Insert a pause only at likely sentence ends: a "." not touching a digit on
# either side (so decimals like "3.5" are left alone), followed by
# whitespace + an uppercase letter, or by end of string.
SENTENCE_PAUSE_RE = re.compile(r"(?<!\d)\.(?!\d)(?=\s+[A-Z]|\s*$)")


# ---------------- FIND VOICE MODEL ----------------
def find_voice_model():
    # Anchored to this script's own folder, not the current working
    # directory, so this resolves correctly regardless of where/how the
    # script is invoked (important for server deployment).
    candidates = [
        os.path.join(SCRIPT_DIR, VOICE_MODEL),
        os.path.join(SCRIPT_DIR, "voices", VOICE_MODEL),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    raise FileNotFoundError(
        f"Voice model not found: {VOICE_MODEL} (checked: {', '.join(candidates)})"
    )


# ---------------- LOAD SCENARIO ----------------
def load_scenario(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read().strip()


# ---------------- GENERATE AUDIO ----------------
def generate_audio_wav(text, folder, voice):
    wav_path = os.path.join(folder, "audio.wav")
    config = SynthesisConfig(length_scale=1.2)

    # slight pause tuning (sentence-ends only, see SENTENCE_PAUSE_RE above)
    tuned_text = SENTENCE_PAUSE_RE.sub(". ... ", text)

    with wave.open(wav_path, "wb") as wav_file:
        voice.synthesize_wav(tuned_text, wav_file, syn_config=config)

    size = os.path.getsize(wav_path) if os.path.exists(wav_path) else 0
    if size < MIN_AUDIO_BYTES:
        raise RuntimeError(f"Synthesized audio is suspiciously small ({size} bytes): {wav_path}")

    print(f"Audio saved -> {wav_path}")


# ---------------- MAIN ----------------
if __name__ == "__main__":
    run_folder = sys.argv[1]

    # find scenario files only inside this batch, skipping ones that
    # already have audio.wav (so a partial-batch resume doesn't redo
    # already-completed TTS work)
    scenario_files = []
    for root, _, files in os.walk(run_folder):
        if "scenario.txt" in files:
            if os.path.exists(os.path.join(root, "audio.wav")):
                continue
            scenario_files.append(os.path.join(root, "scenario.txt"))

    if not scenario_files:
        print("No new scenarios to process.")
        sys.exit(0)

    model_path = find_voice_model()
    print("Loading Piper model...")
    voice = PiperVoice.load(model_path)

    print(f"Found {len(scenario_files)} scenarios")

    for scenario_path in scenario_files:
        folder = os.path.dirname(scenario_path)
        print(f"Generating audio for: {folder}")
        text = load_scenario(scenario_path)
        generate_audio_wav(text, folder, voice)

    print("All audio files generated.")