import numpy as np
import torch
import subprocess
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
    An immediate test of the voice activity detector using the currently connected microphone
    via the `arecord` command line utility.
    """

    # Initialize the VAD
    vad = VoiceActivityDetector()

    # Define the arecord command. 
    # Omitting the filename makes it stream directly to stdout.
    record_cmd = [
        "arecord",
        "-D", "plughw:0,0",
        "-f", "S16_LE",
        "-r", "16000",
        "-c", "1",     # Force mono channel
        "-q"           # Quiet mode (suppresses arecord's standard console output)
    ]

    print(f"Starting audio stream with command: {' '.join(record_cmd)}")
    
    # Start the subprocess, capturing stdout
    process = subprocess.Popen(record_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    # 512 frames * 2 bytes per frame (16-bit audio) = 1024 bytes per chunk
    CHUNK_FRAMES = 512
    BYTES_PER_CHUNK = CHUNK_FRAMES * 2 

    print("Now listening for speech. Speak into the microphone...\n")
    
    # Run listener loop
    try:
        while True:
            # Read exact chunk size from the subprocess stdout
            data = process.stdout.read(BYTES_PER_CHUNK)
            
            if len(data) == 0:
                print("\nAudio stream ended unexpectedly.")
                break
                
            # If we get a partial chunk (e.g., stopping the script), skip it
            if len(data) < BYTES_PER_CHUNK:
                continue
                
            audio_int16 = np.frombuffer(data, dtype=np.int16)
            
            # Feed the audio chunk to the VAD and get the current speech status
            status = vad.process_chunk(audio_int16)
            if status == "start":
                print("Speech commenced.", end='\r', flush=True)
            elif status == "end":
                print("\nSpeech ended.")
                print("\n" + "-" * 30 + "\n")
                vad.reset()

    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    finally:
        # Gracefully terminate the ALSA recording process
        process.terminate()
        process.wait()

if __name__ == "__main__":
    main()