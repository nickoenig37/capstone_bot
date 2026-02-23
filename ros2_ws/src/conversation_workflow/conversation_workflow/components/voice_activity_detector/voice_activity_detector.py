import numpy as np
import torch
from silero_vad import load_silero_vad, VADIterator

class VoiceActivityDetector:
    """
    A Voice Activity Detector (VAD) that takes in microphone input in the form of chunks and detects when speech starts and ends.
    Utilizes the Silero VAD model for detection.
    1. Continuously gets passed in microphone input as chunks of audio data.
    2. Uses Silero VAD to detect speech segments.
    3. Returns the current state of the speech (silence, start, speaking, end) for each chunk.
    """
    def __init__(self, threshold=0.5, min_silence_ms=700):
        print("[VAD] Loading Silero voice activity detection...")
        self.model = load_silero_vad()
        self.iterator = VADIterator(self.model,
                                    threshold=threshold,
                                    min_silence_duration_ms=min_silence_ms,
                                    speech_pad_ms=30)
        self.is_speaking = False

        print("[VAD] Microphone stream initialized.")

    def reset(self):
        """
        Resets the internal state of the VAD. Should be called after a complete speech segment has been processed.
        """
        self.iterator.reset_states()
        self.is_speaking = False

    def process_chunk(self, audio_int16_chunk):
        """
        Analyzes a single 512-frame chunk of audio.
        Returns the current speaking state: 'silence', 'start', 'speaking', or 'end'
        """
        # Convert int16 to float32 for the Silero tensor
        audio_float32 = audio_int16_chunk.astype(np.float32) / 32768.0
        audio_tensor = torch.from_numpy(audio_float32)

        speech_dict = self.iterator(audio_tensor, return_seconds=True)

        # If speech_dict is None, there is no state change. Return the persistent state.
        if speech_dict is None:
            return "speaking" if self.is_speaking else "silence"

        # Handle state transitions
        if "start" in speech_dict:
            self.is_speaking = True
            return "start"
        
        elif "end" in speech_dict:
            self.is_speaking = False
            return "end"

        return "speaking" if self.is_speaking else "silence"

# ==========================================
#  Standalone Test Mode: When this file is run directly, it simulates how the node would behave
# ==========================================
def main():
    """
    An immediate test of the voice activity detector using the currently connected microphone.
    This block ONLY runs if you execute: python voice_activity_detector.py
    """

    # Initialize the VAD
    vad = VoiceActivityDetector()

    # Initialize PyAudio for microphone input
    import pyaudio
    CHUNK = 512
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16,
                    channels=1,
                    rate=16000,
                    input=True,
                    frames_per_buffer=CHUNK)

    print("Now listening for speech. Speak into the microphone...\n")
    
    # Run listener loop
    try:
        while True:
            # Read an audio chunk from the microphone
            data = stream.read(CHUNK, exception_on_overflow=False)
            audio_int16 = np.frombuffer(data, dtype=np.int16)
            
            # Feed the audio chunk to the VAD and get the current speech status
            status = vad.process_chunk(audio_int16)
            if status == "start":
                print("Speech commenced.", end='\r', flush=True)
            elif status == "end":
                print("\nSpeech ended.")
                print("\n" +"-" * 30 + "\n")
                vad.reset()

    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    finally:
        stream.stop_stream()
        stream.close()
        p.terminate()

if __name__ == "__main__":
    main()