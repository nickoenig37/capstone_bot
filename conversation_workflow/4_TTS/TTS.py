import subprocess

def speak_robotic(text):
    command = [
        'espeak-ng',
        '-v', 'en-us+f4',  # Nasal formant
        '-p', '0',         # High pitch
        '-s', '170',       # Fast speed
        '-k', '20',        # Louder
        text
    ]
    subprocess.Popen(command)

speak_robotic("I can move and talk at the same time.")