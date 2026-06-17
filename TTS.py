import os
import wave
import sys
from piper import PiperVoice, SynthesisConfig

VOICE_MODEL = "en_US-lessac-medium.onnx"


# ---------------- FIND VOICE MODEL ----------------
def find_voice_model():
    candidates = [
        VOICE_MODEL,
        os.path.join("voices", VOICE_MODEL),
        os.path.join(os.getcwd(), VOICE_MODEL),
    ]

    for path in candidates:
        if os.path.exists(path):
            return path

    raise FileNotFoundError(f"Voice model not found: {VOICE_MODEL}")


# ---------------- LOAD SCENARIO ----------------
def load_scenario(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read().strip()


# ---------------- GENERATE AUDIO ----------------
def generate_audio_wav(text, folder, voice):
    wav_path = os.path.join(folder, "audio.wav")

    config = SynthesisConfig(
        length_scale=1.2
    )

    # slight pause tuning
    text = text.replace(".", ". ... ")

    with wave.open(wav_path, "wb") as wav_file:
        voice.synthesize_wav(
            text,
            wav_file,
            syn_config=config
        )

    print(f"Audio saved -> {wav_path}")


# ---------------- MAIN ----------------
if __name__ == "__main__":

    run_folder = sys.argv[1]

    # find scenario files only inside this batch
    scenario_files = []

    for root, _, files in os.walk(run_folder):
        if "scenario.txt" in files:
            scenario_files.append(os.path.join(root, "scenario.txt"))

    if not scenario_files:
        raise FileNotFoundError("No scenario.txt files found in batch")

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