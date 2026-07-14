# Microphone Setup

This guide covers the Jetson microphone and speaker audio path used by the capstone robot.

## Enable I2S Audio

1. Open Jetson-IO and enable `I2S2`.
2. Reboot the device.
3. Route the audio mixer to the I2S source:

```bash
amixer -c APE cset name='ADMAIF1 Mux' 'I2S2'
```

## Test Recording

Record a short sample:

```bash
arecord -D hw:APE,0 -c 2 -r 48000 -f S32_LE -d 3 test_audio.wav
```

## Test Playback

Play the file back on the robot:

```bash
aplay test_audio.wav
```

If you are using VS Code on a development machine, you can also open the WAV file there and play it locally to confirm the recording captured audio.
