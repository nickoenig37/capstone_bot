import pyaudio
import numpy as np
import openwakeword
from openwakeword.model import Model

CHUNK = 1280                            # Setup chunk size, which is the number of audio samples per frame
MODEL_PATH = "./waddle_wake_word.onnx"  # Path to the wake word model file

# Download and load the hey jarvis model
openwakeword.utils.download_models()
model = Model(wakeword_models=[MODEL_PATH], inference_framework="onnx")

audio = pyaudio.PyAudio()
mic_stream = audio.open(format=pyaudio.paInt16,
                        channels=1,
                        rate=16000,
                        input=True,
                        frames_per_buffer=CHUNK)

print("Listening for 'Waddle'...")

# 4. THE LOOP
try:
    while True:
        # READ AUDIO
        # You must read exactly CHUNK samples. 
        # exception_on_overflow=False prevents crashes if your CPU is busy.
        audio_data = np.frombuffer(mic_stream.read(CHUNK, exception_on_overflow=False), dtype=np.int16)

        # PREDICT
        # The model consumes the chunk and updates its internal buffer.
        prediction = model.predict(audio_data)
        
        # prediction is a dictionary: {'waddle': 0.002, ...}
        # We assume a standard threshold of 0.25
        for model_name, score in prediction.items():
            print(f"Score for {model_name}: {score:.3f}")

            if score > 0.25:
                print(f"WAKE WORD DETECTED: {model_name} (Score: {score:.3f})")
                
                # RESET
                # Reset the model after detection to avoid double-triggering on the same utterance
                model.reset()

except KeyboardInterrupt:
    print("\nStopping...")
    mic_stream.stop_stream()
    mic_stream.close()
    audio.terminate()