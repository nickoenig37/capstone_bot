import time
from faster_whisper import WhisperModel

AUDIO_FILE_PATH = "./audio_files/test_two.m4a"

# Options: tiny, base, small, medium, large-v2
# The .en specifies the english only model, which makes it more accurate. It can be removed to work for ALL languages
MODEL_SIZE = "small.en"                          

def main():
    print(f"1. Loading {MODEL_SIZE} model to GPU (int8)...")
    
    # Use cuda to use the Jetson's GPU. Use int8 to lessen RAM usage
    model = WhisperModel(MODEL_SIZE, device="cuda", compute_type="int8")
    
    print(f"2. Transcribing '{AUDIO_FILE_PATH}'...")
    start_time = time.time()

    # beam_size=5 gives better accuracy (looks at more possibilities)
    # The 'transcribe' function returns a generator, so execution happens as you iterate
    segments, info = model.transcribe(AUDIO_FILE_PATH, beam_size=5, language="en")

    print("-" * 50)

    # Output loop
    full_text = ""
    for segment in segments:
        print(f"[{segment.start:.2f}s -> {segment.end:.2f}s] {segment.text}")
        full_text += segment.text + " "

    end_time = time.time()
    duration = end_time - start_time

    print("-" * 50)
    print(f"DONE. Execution time: {duration:.2f} seconds.")
    print(f"Full Transcription: {full_text.strip()}")

if __name__ == "__main__":
    main()