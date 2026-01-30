import numpy as np
from openwakeword.model import Model
import os

# Default Parameters
DEFAULT_MODEL_PATH = "waddle_wake_word.onnx" 
CHUNK = 1280
THRESHOLD = 0.25

class WakeWord:
    """
    The core logic for wake word detection, independent of ROS or Audio Drivers.
    """
    def __init__(self, model_path=DEFAULT_MODEL_PATH):        
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"Wake Word Model not found at: {model_path}")

        print(f"[Engine] Loading model from: {model_path}")
        self.model = Model(wakeword_models=[model_path], inference_framework="onnx")
        self.model_name = list(self.model.models.keys())[0]

    def process_audio_data(self, audio_data):
        """
        Takes in an array of audio data and returns the score which represents the likelihood of a wake word being present.
        Input: numpy array of audio data (int16)
        Output: A float of the score, ranging from 0.0 to 1.0
        """
        prediction = self.model.predict(audio_data)
        score = prediction[self.model_name]
        return score

    def reset(self):
        """
        Resets the internal state of the wake word model to avoid double-triggering.
        """
        self.model.reset()

# ==========================================
#  Standalone Test Mode: When this file is run directly, it simulates how the node would behave
# ==========================================
def main():
    """
    An immediate test of the WakeWord engine using the currently connected microphone.
    This block ONLY runs if you execute: python3 wake_word.py
    """
    import pyaudio

    # 1. Create Engine
    engine = WakeWord()

    # 2. Setup audio to read from mic
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16,
                    channels=1,
                    rate=16000,
                    input=True,
                    frames_per_buffer=CHUNK)

    print(f"Listening... (Press Ctrl+C to stop)")

    try:
        while True:
            # Read
            data = stream.read(CHUNK, exception_on_overflow=False)
            audio_int16 = np.frombuffer(data, dtype=np.int16)

            # Process
            score = engine.process_audio_data(audio_int16)

            # Output
            print(f"Score: {score:.3f}", end='\r')
            if score > THRESHOLD:
                print(f"\n WAKE WORD DETECTED: (Score: {score:.3f})\n")
                engine.reset()

    except KeyboardInterrupt:
        print("\nTest Stopped.")
    finally:
        stream.stop_stream()
        stream.close()
        p.terminate()

if __name__ == "__main__":
    main()