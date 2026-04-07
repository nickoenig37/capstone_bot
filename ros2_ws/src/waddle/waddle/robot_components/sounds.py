import subprocess
import os
import random
import threading
import queue
import time

class Sounds:
    def __init__(self, volume=1.0, sound_directory="./"):
        self.volume = str(volume)
        self.sound_directory = sound_directory
        self.sounds = {}
        self.ok = True
        
        # ALSA environment overrides for the Jetson Orin Nano
        self.custom_env = os.environ.copy()
        self.custom_env["AUDIODRIVER"] = "alsa"
        self.custom_env["AUDIODEV"] = "hw:APE,0"

        # --- THREADING SETUP ---
        # A queue to pass sound requests from the main loop to the audio thread
        self.audio_queue = queue.Queue(maxsize=1) 
        # A flag so the main loop can check if the speaker is currently busy
        self.is_playing = False 
        
        # Start the background audio worker thread
        # daemon=True means this thread will automatically die when your main ROS node shuts down
        self.worker_thread = threading.Thread(target=self._audio_worker, daemon=True)
        self.worker_thread.start()

        # Load sounds
        try:
            for file in os.listdir(sound_directory):
                if file.endswith(".wav"):
                    sound_path = os.path.join(sound_directory, file)
                    self.sounds[file] = sound_path 
                    print(f"Found: {file}")
        except FileNotFoundError:
            print(f"Directory {sound_directory} not found.")
            self.ok = False
            
        if len(self.sounds) == 0:
            print("No sound files found in the directory.")
            self.ok = False

    def set_volume(self, volume):
        self.volume = str(volume)

    def _audio_worker(self):
        while True:
            filepath, sound_name = self.audio_queue.get()
            self.is_playing = True
            
            command = [
                'play', 
                '-v', self.volume, 
                filepath, 
                'channels', '2', 
                'rate', '48k'
            ]

            try:
                # Capture the output instead of silencing it!
                result = subprocess.run(
                    command, 
                    env=self.custom_env, 
                    capture_output=True, 
                    text=True
                )
                
                # If SoX/ALSA crashed, print the exact error message
                if result.returncode != 0:
                    print(f"\n[Audio Thread Error] Failed to play: {sound_name}")
                    print(f"-> {result.stderr.strip()}\n")
                    
            except FileNotFoundError:
                print("[Audio Thread Error] 'play' command missing.")
            except Exception as e:
                print(f"[Audio Thread Error] Python exception: {e}")
            finally:
                self.is_playing = False
                self.audio_queue.task_done()

    def play(self, sound_name):
        """
        Called by your 50Hz RL loop. Returns instantly.
        """
        if not self.ok:
            return
            
        if sound_name not in self.sounds:
            print(f"Sound '{sound_name}' not found!")
            return

        # If the worker is already busy, drop the request to prevent queue backups
        if self.is_playing or not self.audio_queue.empty():
            print(f"[Audio] Busy. Dropping request for '{sound_name}'")
            return

        # Instantly put the sound in the queue for the worker thread to grab
        filepath = self.sounds[sound_name]
        try:
            self.audio_queue.put_nowait((filepath, sound_name))
            print(f"Queued: {sound_name}")
        except queue.Full:
            pass # Failsafe just in case the queue is full

    def play_random_sound(self):
        if not self.ok:
            return
            
        excluded_sounds = {"snoring.wav", "camera.wav", "staying_alive.wav"}
        available_sounds = [s for s in self.sounds.keys() if s not in excluded_sounds]
        
        if not available_sounds:
            return
            
        sound_name = random.choice(available_sounds)
        self.play(sound_name)

    def play_happy(self):
        self.play("happy1.wav")


# ==========================================
#  Standalone Test Mode
# ==========================================
if __name__ == "__main__":
    sound_player = Sounds(volume=0.5, sound_directory="../config/sounds/")
    
    print("Testing Happy Sound...")
    sound_player.play_happy()
    
    # Because the audio is on a daemon thread, if this main script ends, it kills the audio.
    # We use a simple while loop here just to keep the test script alive until the sound finishes.
    while sound_player.is_playing or not sound_player.audio_queue.empty():
        time.sleep(0.1)
        
    print("Test complete.")