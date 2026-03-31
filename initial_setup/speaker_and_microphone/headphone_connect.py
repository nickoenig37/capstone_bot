import subprocess
import time

def connect_and_force_profile(mac_address):
    # Normalize formats: bluetoothctl needs colons (aa:bb), pactl needs underscores (aa_bb)
    mac_colons = mac_address.replace("_", ":")
    mac_underscores = mac_address.replace(":", "_")
    
    card_name = f"bluez_card.{mac_underscores}"
    
    print(f"--- Attempting to connect to {mac_colons} ---")

    try:
        # 1. Connect via bluetoothctl
        # We capture output to check for "Connection successful"
        result = subprocess.run(
            ["bluetoothctl", "connect", mac_colons],
            capture_output=True, text=True
        )
        
        if "Failed to connect" in result.stdout or result.returncode != 0:
            print(f"Error: Could not connect to device. {result.stdout.strip()}")
            return

        print("Bluetooth connection initiated...")

        # 2. Wait for the audio card to appear (The Blind Spot Fix)
        # PulseAudio needs time to register the device after connection.
        # We poll for the card availability.
        max_retries = 10
        card_ready = False
        
        print(f"Waiting for audio subsystem to register {card_name}...")
        
        for _ in range(max_retries):
            check_card = subprocess.run(
                ["pactl", "list", "cards", "short"],
                capture_output=True, text=True
            )
            if card_name in check_card.stdout:
                card_ready = True
                break
            time.sleep(1) # Wait 1 second before retrying
            
        if not card_ready:
            print("Timeout: Device connected, but audio card not found. Is PulseAudio/PipeWire running?")
            return

        # 3. Force the profile to Handsfree
        print(f"Setting profile to handsfree_head_unit...")
        subprocess.run(
            ["pactl", "set-card-profile", card_name, "handsfree_head_unit"],
            check=True, stdout=subprocess.DEVNULL
        )
        
        # 4. Set it as the default source (Microphone)
        source_name = f"bluez_source.{mac_underscores}.handsfree_head_unit"
        subprocess.run(
            ["pactl", "set-default-source", source_name],
            check=True, stdout=subprocess.DEVNULL
        )
        
        print(f"Success: Connected to {mac_colons} and switched to Handsfree (Mic active).")
        
    except subprocess.CalledProcessError as e:
        print(f"Command failed: {e}")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")

# Example usage (works with either format now)
connect_and_force_profile("80_99_E7_9A_37_3D")