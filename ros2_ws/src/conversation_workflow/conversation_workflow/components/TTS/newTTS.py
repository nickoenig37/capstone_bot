from elevenlabs.client import ElevenLabs
from elevenlabs.play import play
from dotenv import load_dotenv
import os

load_dotenv()  # reads .env into environment variables
client = ElevenLabs(
    api_key=os.getenv("API_KEY")
)

class TTS:
    """
    The core logic for Text-to-Speech (TTS) using ElevenLabs
    """
    def speak(self, text):
        """
        Synthesizes speech.
        Input: text (string) to be spoken
        """
        if not text:
            return

        audio = client.text_to_speech.convert(
            text=text,
            voice_id="cqgT0adfXzS8Rkfqfnvl",
            model_id="eleven_flash_v2_5",
            output_format="mp3_44100_128",
        )

        play(audio)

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