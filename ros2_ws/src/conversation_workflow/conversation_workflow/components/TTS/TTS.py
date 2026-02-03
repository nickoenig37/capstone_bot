import subprocess

VOICE = "en-us+f4"  # Nasal formant
PITCH = "0"         # High pitch
SPEED = "170"       # Fast speed
VOLUME = "20"       # Louder

class TTS:
    """
    The core logic for Text-to-Speech (TTS) using espeak-ng
    """
    def speak(self, text):
        """
        Synthesizes speech and BLOCKS until audio is finished playing.
        Input: text (string) to be spoken
        """
        if not text:
            return

        print(f"[TTS] Speaking: '{text}'")
        
        command = [
            'espeak-ng',
            '-v', VOICE,   # Voice variant
            '-p', PITCH,   # Pitch (0-99)
            '-s', SPEED,   # Speed (words per minute)
            '-k', VOLUME,  # Volume amplification
            text
        ]
        
        try:
            # We use .run() to block execution until speech is done. This is critical so the robot doesn't start listening to itself.
            subprocess.run(command, check=True)
        except subprocess.CalledProcessError as e:
            print(f"[TTS] Error running espeak: {e}")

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