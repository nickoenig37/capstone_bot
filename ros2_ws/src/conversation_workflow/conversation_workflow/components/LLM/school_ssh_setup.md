## How to Setup McMaster SSH for LLM
1. Choose an SSH server to use from McMaster. The available ones are the following:
    - Find more info about permissions, availability and their GPUs at https://www.cas.mcmaster.ca//support/index.php/Servers#GPU_Cluster
    - Grace is best but is usually used by other students. adaX is often the next best option as it is not used often

```bash
Server name - GPUS

s3090a - 2 x RTX3090   (does not work?)
s3090b - 2 x RTX3090   (does not work?)
s3090t - 2 x RTX3090ti (does not work?)
s4090a - 2 x RTX4090
s4090b - 2 x RTX4090   (does not work?)
grace  - 4 x H100
ada    - 4 x L40s
adaX   - 8 x L40s
```

2. Connect to the SSH server from the Orin Nano or your laptop (doesn't matter which):
    - You must be on Mac WiFi or connected to the VPN. Since the Nano doesn't have VPN, this means that it can only work when on campus

```bash
ssh <YOUR MACID>@<SERVER NAME>.cas.mcmaster.ca
```

3. Find which GPU you want to use. We need to use a GPU that isn't currently being used by other students:
    - `nvidia-smi` prints out info of each GPU and the active running processes. Each GPU will have a percentage of how much it is being used, and each process will say which GPU it utilizes
    - Find a GPU that has 0% usage and is not being used by any processes! Keep this number for the next step
    - IMPORTANT: We need to use 2 GPUs for our use case, so find two!

```bash
nvidia-smi
```

Example output: The processes show that all GPUs 0, 1, 2 and 3 are being used
```
+-----------------------------------------------------------------------------------------+
| NVIDIA-SMI 590.48.01              Driver Version: 590.48.01      CUDA Version: 13.1     |
+-----------------------------------------+------------------------+----------------------+
| GPU  Name                 Persistence-M | Bus-Id          Disp.A | Volatile Uncorr. ECC |
| Fan  Temp   Perf          Pwr:Usage/Cap |           Memory-Usage | GPU-Util  Compute M. |
|                                         |                        |               MIG M. |
|=========================================+========================+======================|
|   0  NVIDIA H100 PCIe               Off |   00000000:4A:00.0 Off |                    0 |
| N/A   34C    P0             77W /  350W |    7879MiB /  81559MiB |      0%      Default |
|                                         |                        |             Disabled |
+-----------------------------------------+------------------------+----------------------+
|   1  NVIDIA H100 PCIe               Off |   00000000:61:00.0 Off |                    0 |
| N/A   36C    P0             85W /  350W |    6621MiB /  81559MiB |      0%      Default |
|                                         |                        |             Disabled |
+-----------------------------------------+------------------------+----------------------+
|   2  NVIDIA H100 PCIe               Off |   00000000:CA:00.0 Off |                    0 |
| N/A   34C    P0             78W /  350W |   28489MiB /  81559MiB |      0%      Default |
|                                         |                        |             Disabled |
+-----------------------------------------+------------------------+----------------------+
|   3  NVIDIA H100 PCIe               Off |   00000000:E1:00.0 Off |                    0 |
| N/A   34C    P0             78W /  350W |    6541MiB /  81559MiB |      1%      Default |
|                                         |                        |             Disabled |
+-----------------------------------------+------------------------+----------------------+

+-----------------------------------------------------------------------------------------+
| Processes:                                                                              |
|  GPU   GI   CI              PID   Type   Process name                        GPU Memory |
|        ID   ID                                                               Usage      |
|=========================================================================================|
|    0   N/A  N/A         2098592      C   python                                 7404MiB |
|    0   N/A  N/A         2425241      C   /usr/local/bin/ollama                   452MiB |
|    1   N/A  N/A         2098592      C   python                                 6716MiB |
|    2   N/A  N/A         2098592      C   python                                 7070MiB |
|    2   N/A  N/A         2425241      C   /usr/local/bin/ollama                 21476MiB |
|    3   N/A  N/A         2098592      C   python                                 6598MiB |
+-----------------------------------------------------------------------------------------+
```

4. Start up the Ollama service. This starts a server that sits in the background and waits for orders:
    - `nohup env` sets this command to run in the background, meaning you can close the terminal/ssh and it will still run
    - `OLLAMA_HOST=127.0.0.1:11500` sets the port of the ollama server
    - `CUDA_VISIBLE_DEVICES` sets the GPU that the ollama server must use. Use the GPU number found from the last step. Not setting this will try to use ALL GPUs
    - Ex. `CUDA_VISIBLE_DEVICES=1,2`
    - The expected output is something like `[1] 289108`, but this does not tell you whether it worked or not

```bash
nohup env OLLAMA_KEEP_ALIVE=-1m OLLAMA_HOST=127.0.0.1:11500 CUDA_VISIBLE_DEVICES=<GPU NUMBER> ollama serve > ollama.log 2>&1 &
```

5. Check that it worked by the two following steps:
    - Run `curl http://localhost:11500/`, which should output `Ollama is running`. Change this if you used a different port
    - Run `cat ollama.log` to read the most recent logs. If the last log is not something like `Error: listen tcp 127.0.0.1:11500: bind: address already in use` then you should be good! If it is, this means that you either kept it running since last time, or somebody else already has a server running. A simple way to check would be by killing all your ollama processes with `pkill -u $(whoami) ollama` and then doing everything again!

6. Download the LLM model that Waddle uses. SKIP IF YOU HAVE DONE THIS ALREADY:

```bash
OLLAMA_HOST=127.0.0.1:11500 ollama pull qwen2.5:72b
```

7. Send a warmup command to warmup the LLM as it needs to load the model for the first request. After this, the model will stay warmed up at all times

```bash
curl -X POST http://localhost:11500/api/generate -d '{"model": "qwen2.5:72b"}'
```

7. On the Nano, run the following command to create an ssh tunnel:
    - This creates a tunnel such that anything that requests port `11434` on the nano teleports to port `11500` on the SSH!
    - The window for this MUST be kept open otherwise the tunnel closes
    - Again, if you used a different port for the ssh, switch `11500` to that

```bash
ssh -L 11434:localhost:11500 <YOUR MACID>@<SERVER NAME>.cas.mcmaster.ca
```

8. Test that everything works by running the following script!

```bash
python LLM.py
```

9. SAFETY CHECK: Run the following to make sure that ollama is running on the GPU that YOU specified. This only works once ollama has served atleast one request!

```bash
nvidia-smi
```

10. When you are done, kill all ollama processes from your user so that they aren't running forever:

```bash
pkill -u $(whoami) ollama
```

11. An example usage in the SSH to test it
`OLLAMA_HOST=127.0.0.1:11500 ollama run qwen2.5:72b --verbose`

Extra notes:
- qwen2.5:72b works quick enough on 2 GPUs, but its tool following isn't as good.
- llama3.3:70b works quick enough on 4 GPUs, and its tool following is quite good.