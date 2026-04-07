import subprocess
import os
import threading

VOICE = "en-us+f4"  # Nasal formant
PITCH = "0"         # High pitch
SPEED = "170"       # Fast speed

class TTS:
    """
    The core logic for Text-to-Speech (TTS) using espeak-ng piped to SoX (play)
    """
    def __init__(self, volume=0.5):
        self.set_volume(volume)
        self._proc_lock = threading.Lock()
        self._espeak_proc = None
        self._play_proc = None

    def set_volume(self, volume):
        clamped_volume = max(0.0, min(1.0, float(volume)))
        self.volume = f"{clamped_volume:.2f}"

    def speak(self, text):
        """
        Synthesizes speech and BLOCKS until audio is finished playing.
        Input: text (string) to be spoken
        """
        if not text:
            return

        print(f"[TTS] Speaking: '{text}' at volume {self.volume}")
        
        # 1. Generate speech and output to stdout (--stdout) instead of speakers
        espeak_command = [
            'espeak-ng',
            '-v', VOICE,
            '-p', PITCH,
            '-s', SPEED,
            '--stdout',  
            text
        ]
        
        # 2. The play command reading from stdin ('-') with your hardware formatting
        play_command = [
            'play', 
            '-v', self.volume,  # SoX volume control
            '-',           # Tells play to read from standard input
            'channels', '2', 
            'rate', '48k'
        ]
        
        # 3. Set the required environment variables for the Jetson Orin Nano
        custom_env = os.environ.copy()
        custom_env["AUDIODRIVER"] = "alsa"
        custom_env["AUDIODEV"] = "hw:APE,0"

        try:
            # Start espeak-ng, catching its stdout
            espeak_proc = subprocess.Popen(espeak_command, stdout=subprocess.PIPE)
            
            # Start play, feeding it espeak's stdout, and using your custom environment variables
            play_proc = subprocess.Popen(
                play_command, 
                stdin=espeak_proc.stdout, 
                env=custom_env
            )

            with self._proc_lock:
                self._espeak_proc = espeak_proc
                self._play_proc = play_proc
            
            # Allow espeak to cleanly close if the 'play' process exits early
            espeak_proc.stdout.close()
            
            # .communicate() safely BLOCKS execution until the audio finishes playing
            play_proc.communicate()
            
            if play_proc.returncode != 0:
                print(f"[TTS] Warning: 'play' command exited with code {play_proc.returncode}")

        except FileNotFoundError as e:
            print(f"[TTS] Missing dependency: {e}. Ensure 'espeak-ng' and 'sox' are installed.")
        except Exception as e:
            print(f"[TTS] Error during playback: {e}")
        finally:
            with self._proc_lock:
                self._espeak_proc = None
                self._play_proc = None

    def stop(self):
        """
        Immediately stop any in-flight playback.
        """
        with self._proc_lock:
            play_proc = self._play_proc
            espeak_proc = self._espeak_proc

            if play_proc is not None and play_proc.poll() is None:
                play_proc.terminate()

            if espeak_proc is not None and espeak_proc.poll() is None:
                espeak_proc.terminate()

# ==========================================
#  Standalone Test Mode: When this file is run directly, it simulates how the node would behave
# ==========================================
def main():
    """
    An immediate test of the TTS engine using the user's text input.
    This block ONLY runs if you execute: python TTS.py
    """
    tts = TTS()

    print("Enter text to speak (or 'quit' to exit):")
    try: 
        while True:
            user_input = input("> ").strip()
            
            if user_input.lower() == 'quit':
                print("TTS Quitting.")
                break
            elif user_input:
                tts.speak(user_input)
    except KeyboardInterrupt:
        print("\nTTS Interrupted by user.")

if __name__ == "__main__":
    main()