import time
import os
import numpy as np
from faster_whisper import WhisperModel

# Default Configuration
MODEL_SIZE = "small.en"
COMPUTE_TYPE = "int8"   # Saves RAM on Jetson
DEVICE = "cuda"

class STT:
    """
    The core logic for Speech-to-Text (STT) using the Faster Whisper model.
    """
    def __init__(self):
        print(f"[STT] Loading Whisper ({MODEL_SIZE}) on {DEVICE} using {COMPUTE_TYPE}...")
        self.model = WhisperModel(MODEL_SIZE, device=DEVICE, compute_type=COMPUTE_TYPE)
    
    def transcribe(self, audio_input):
        """
        Transcribes audio input into text.
        Input:
            - audio_input: Can be a filepath (str) OR a numpy array (float32) from VAD.
        Output:
            - String (Full transcription)
        """
        # If no input or it is an empty numpy array of audio data, return an empty string
        if audio_input is None or (isinstance(audio_input, np.ndarray) and len(audio_input) == 0):
            return ""

        # Transcribe the audio input, which can be a file path or numpy array. language="en" forces English which makes it more efficient
        segments, _ = self.model.transcribe(audio_input, beam_size=5, language="en")
        
        # faster-whisper returns a generator, so each segment must be iterated to retrieve the full text
        full_text = []
        for segment in segments:
            full_text.append(segment.text.strip())

        return " ".join(full_text)

# ==========================================
#  Standalone Test Mode: When this file is run directly, it simulates how the node would behave
# ==========================================
def main():
    """
    An immediate test of the STT engine using a hardcoded audio file.
    This block ONLY runs if you execute: python STT.py
    """
    # Use a demo audio file included in the repo
    AUDIO_FILE_PATH = "./demo_audio.wav"
    if not os.path.exists(AUDIO_FILE_PATH):
        print(f"Error: Could not find '{AUDIO_FILE_PATH}'")
        exit(1)

    # Initialize the STT engine
    stt = STT()

    # Transcribe the audio file. This is timed for performance measurement
    print(f"Transcribing '{AUDIO_FILE_PATH}'...")
    start_time = time.time()
    text = stt.transcribe(AUDIO_FILE_PATH)
    end_time = time.time()

    duration = end_time - start_time
    print(f"DONE. Execution time: {duration:.2f} seconds.")
    print(f"FULL TRANSCRIPTION: {text}")

if __name__ == "__main__":
    main()