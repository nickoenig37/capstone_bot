## How to Setup Personal Laptop SSH for LLM
1. Open git bash terminal and run the following command to start the server
- 11440 is the server address, this can be changed if wanted to something else

```bash
env OLLAMA_KEEP_ALIVE=-1m OLLAMA_HOST=127.0.0.1:11440 ollama serve
```

2. Open a new git bash terminal and run the following command to verify that the server is active. It should say `Ollama is running`

```bash
curl http://localhost:11440/
```

3. Run the following to warm up the server for the first time, and it should stay warmed up forever until you close it:
- You will need to pull `qwen2.5:14b` if you haven't already!

```bash
curl -X POST http://localhost:11440/api/generate -d '{"model": "qwen2.5:14b"}'
```

4. Connect to the HURON LAB Wi-Fi or your home Wi-Fi on your laptop, in order to have a static IP address as the Mac-WiFi will produce dynamic IP addressed
5. Do the same for the Jetson Orin Nano, and then run the following command to set the ssh tunnel
- You can find username from your laptop users. You can find IP address by clicking on the Wi-Fi properties and reading the IPv4 address.
- The password will either be your laptop password, or the password to your gmail/microsoft account for your laptop user.

```bash
ssh -L 11434:127.0.0.1:11440 username@LAPTOP_IP_ADDRESS
```

An example is:

```bash
ssh -L 11434:127.0.0.1:11440 luaih@192.168.1.102
```

6. In a new window on the Nano, run the following to ensure that the tunnel is working. It should return `Ollama is running`

```bash
curl http://127.0.0.1:11434
```

7. Everything should now work! To close the server on your laptop, just close the terminal.