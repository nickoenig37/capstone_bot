import pyaudio
import numpy as np
import torch
from silero_vad import load_silero_vad, VADIterator

class VoiceActivityDetector:
    """
    A Voice Activity Detector (VAD) that listens to microphone input and detects when speech starts and ends.
    Utilizes the Silero VAD model for detection.
    1. Continuously listens to microphone input.
    2. Uses Silero VAD to detect speech segments.
    3. Blocks until speech is detected and finished, then returns the recorded audio data.
    """
    def __init__(self, sample_rate=16000, threshold=0.5, min_silence_ms=700):
        print("[VAD] Loading Silero voice activity detection...")
        self.model = load_silero_vad()
        self.iterator = VADIterator(self.model,
                                    threshold=threshold,
                                    min_silence_duration_ms=min_silence_ms,
                                    speech_pad_ms=30)
        self.RATE = sample_rate
        self.CHUNK = 512

        # Open the stream once for reuse
        self.pa = pyaudio.PyAudio()
        self.stream = self.pa.open(format=pyaudio.paInt16,
                                   channels=1,
                                   rate=self.RATE,
                                   input=True,
                                   frames_per_buffer=self.CHUNK)
        print("[VAD] Microphone stream initialized.")

    def listen_until_silence(self):
        """
        Listens until speech is detected and then finished.
        Returns: numpy array (float32) of the recorded speech.
        """

        # This throws away all the audio that happened while the robot was thinking, as the stream is still listening in between calls
        chunk_count = 0
        while True:
            # Check how many frames are ready to be read
            to_read = self.stream.get_read_available()
            if to_read == 0:
                break
            
            # Read and discard
            try:
                self.stream.read(to_read, exception_on_overflow=False)
                chunk_count += 1
            except Exception:
                break

        print("[VAD] Listening for speech...")
        frames = []
        is_speaking = False

        # Reset VAD internal state for a fresh detection session
        self.iterator.reset_states()

        try:
            while True:
                # Read audio data from the existing microphone stream
                data = self.stream.read(self.CHUNK, exception_on_overflow=False)
                audio_int16 = np.frombuffer(data, np.int16)
                
                # Convert for VAD
                audio_float32 = audio_int16.astype(np.float32) / 32768.0
                audio_tensor = torch.from_numpy(audio_float32)

                # Get speech dict
                speech_dict = self.iterator(audio_tensor, return_seconds=True)

                # If speech_dict is None, no state change detected
                if speech_dict is None:
                    # If speaking, we still need to record the audio frames
                    if is_speaking:
                        frames.append(audio_float32)
                    continue

                if "start" in speech_dict:
                    print("Speech commenced.", end='\r')
                    is_speaking = True
                    frames.append(audio_float32)
                
                elif "end" in speech_dict:
                    print("\nSpeech ended.")
                    frames.append(audio_float32)
                    break
                
                # Double check to ensure we capture frames if state didn't change but we are inside a speech segment
                # (Note: silero VAD logic is complex, sometimes simple frame appending is safer inside the None check above, 
                # but 'is_speaking' flag handles the state persistence).
                if is_speaking:
                     # Avoid duplicating frames if we already appended in 'start' block
                     if "start" not in speech_dict and "end" not in speech_dict:
                        frames.append(audio_float32)

        except KeyboardInterrupt:
            print("\n[VAD] Interrupted by user.")
            return None

        if not frames:
            return None

        return np.concatenate(frames)

    def __del__(self):
        """
        Cleanup when the program exits
        """
        if hasattr(self, 'stream') and self.stream.is_active():
            self.stream.stop_stream()
            self.stream.close()
        if hasattr(self, 'pa'):
            self.pa.terminate()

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
    
    # Run listener loop
    try:
        while True:
            # We ignore the return data since we just want to see the prints
            audio_data = vad.listen_until_silence()
            
            if audio_data is None:
                # If interrupted or no audio, break loop
                break
            
            print("\n" +"-" * 30 + "\n")

    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()