# Expo setup
- The wired speaker and the DJI mic with the TX wired in is used for this setup
- Everything should just work immediately, no connection commands needed!
- Command to verify the speaker works:
   - The speaker needs each of these commands to specify things otherwise it won't work

```bash
AUDIODRIVER=alsa AUDIODEV=hw:APE,0 play -v 0.5 im_a_believer.wav channels 2 rate 48k
```

- Command to verify the microphone works:
   - The speaker needs each of these commands to specify things otherwise it won't work

```bash
arecord -D plughw:0,0 -f S16_LE -r 16000 test_audio.wav
```