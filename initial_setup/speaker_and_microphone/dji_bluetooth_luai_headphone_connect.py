import subprocess
import time

def connect_headphone_speaker(mac_address):
    mac_colons = mac_address.replace("_", ":")
    mac_underscores = mac_address.replace(":", "_")
    
    card_name = f"bluez_card.{mac_underscores}"
    
    print(f"--- Attempting to connect to {mac_colons} ---")

    try:
        # 1. Connect via bluetoothctl
        result = subprocess.run(
            ["bluetoothctl", "connect", mac_colons],
            capture_output=True, text=True
        )
        
        if "Failed to connect" in result.stdout or result.returncode != 0:
            print(f"Error: Could not connect to device. {result.stdout.strip()}")
            return

        print("Bluetooth connection initiated...")

        # 2. Wait for the audio card to appear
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

        # 3. Force the profile to a2dp_sink (High Fidelity Playback, Output Only)
        print(f"Setting profile to a2dp_sink (High Fidelity Output Only)...")
        subprocess.run(
            ["pactl", "set-card-profile", card_name, "a2dp_sink"],
            check=True, stdout=subprocess.DEVNULL
        )
        
        # 4. Set it as the default sink (Speaker output)
        sink_name = f"bluez_sink.{mac_underscores}.a2dp_sink"
        subprocess.run(
            ["pactl", "set-default-sink", sink_name],
            check=True, stdout=subprocess.DEVNULL
        )
        
        print(f"Success: Connected to {mac_colons} and switched to a2dp_sink (Speaker active, Mic disabled).")
        
    except subprocess.CalledProcessError as e:
        print(f"Command failed: {e}")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")

def connect_dji_mic(mic_mac):
    mic_colons = mic_mac.replace("_", ":")
    mic_underscores = mic_mac.replace(":", "_")
    mic_card = f"bluez_card.{mic_underscores}"

    print(f"--- Connecting DJI Mic 2 ({mic_colons}) ---")
    try:
        subprocess.run(["bluetoothctl", "connect", mic_colons], check=False, stdout=subprocess.DEVNULL)

        # Wait for mic card to register
        mic_ready = False
        for _ in range(10):
            cards = subprocess.run(["pactl", "list", "cards", "short"], capture_output=True, text=True)
            if mic_card in cards.stdout:
                mic_ready = True
                break
            time.sleep(1)

        if mic_ready:
            print("DJI Mic registered. Searching for input stream...")

            # Find and set the default source (microphone)
            source_name = None
            for _ in range(5):
                sources = subprocess.run(["pactl", "list", "sources", "short"], capture_output=True, text=True)
                for line in sources.stdout.splitlines():
                    # Stricter check: Must contain the MAC, must be a source, and MUST NOT be a monitor
                    if mic_underscores in line and "monitor" not in line:
                        source_name = line.split()[1]
                        break
                if source_name: break
                time.sleep(1)

            if source_name:
                subprocess.run(["pactl", "set-default-source", source_name], check=False)
                print(f"Success: DJI Mic 2 set as default microphone ({source_name}).")
            else:
                print("Warning: Could not isolate DJI Mic source.")
        else:
            print("Error: DJI Mic connected but audio card not found.")

    except Exception as e:
        print(f"Error during DJI Mic setup: {e}")

connect_headphone_speaker(mac_address="80_99_E7_9A_37_3D")
connect_dji_mic(mic_mac="8C_58_23_C5_70_4A")