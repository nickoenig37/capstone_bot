# Noting Down things and installation steps for getting this done 

## Important- checking if other processes are running on the server:
```bash
watch -n 5 nvidia-smi
```

## 1. Getting SSH access to McMaster's CS servers
**MAKE SURE YOU ARE ON CAMPUS WIFI OR VPN**

SSH into schools machine:
```bash
ssh <YOUR MACID>@<SERVER NAME>.cas.mcmaster.ca
```

Here are the list of server names:
```
s3090a
s3090b
s3090t
s4090a
s4090b
grace
ada
```

## Installing things once SSHing in:
```bash
python3 -m venv ~/venv
source ~/venv/bin/activate
pip install fastapi uvicorn
```
- For going into that venv if you set it up go: source ~/venv/bin/activate
- To exit the venv: deactivate

* Create a file called server.py:
```python
# server.py
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()

class ComputeRequest(BaseModel):
    x: float
    y: float

@app.post("/compute")
def compute(req: ComputeRequest):
    result = req.x + req.y
    return {"result": result}
```

* Then run that on a local port
```bash
uvicorn server:app --host 127.0.0.1 --port 5000
```
- Leave that running (you can also run it in a tmux or screen session if you want to keep it alive while testing).


## Now on the Jetson or your local machine
* If you want to Connect to that server through an ssh tunnel
```bash
ssh -L 5000:127.0.0.1:5000 <YOUR MACID>@<SERVER NAME>.cas.mcmaster.ca
```

Then on your machine (Jetson or local) install:
```bash
pip install requests
```


## Now trying real work:
Idea:
```bash
[ Jetson Orin Nano ]                            [ McMaster SSH Machine ]
───────────────────────                         ───────────────────────────
ROS 2 Node (ollama_client_node.py)     ←────SSH Tunnel────→  FastAPI Server (ollama_server.py)
       |                                                        |
       | ROS topic: /ollama_request                             | Ollama runtime (local to that machine)
       | ROS topic: /ollama_response                            |

```

### On the McMaster Machine
1. Create a python ENV:
```bash
python3 -m venv ~/ollama_env
source ~/ollama_env/bin/activate
pip install fastapi uvicorn pydantic
```

2. Check if Ollama Runs Properly:
Then run and make sure it shows model info:
```bash
ollama run llama3 --help
```
Don't try to install it, may trigger CAS

3. Create the server file `ollama_server.py`:
```python
# ollama_server.py
from fastapi import FastAPI
from pydantic import BaseModel
import subprocess
import json

app = FastAPI()

class OllamaRequest(BaseModel):
    prompt: str

@app.post("/query")
def query_ollama(req: OllamaRequest):
    try:
        # Run ollama command-line client with a JSON response
        result = subprocess.run(
            ["ollama", "run", "llama3", req.prompt, "--json"],
            capture_output=True, text=True, check=True
        )
        # Parse only the last JSON line
        lines = [line for line in result.stdout.splitlines() if line.strip()]
        data = json.loads(lines[-1])
        return {"response": data.get("response", "")}
    except subprocess.CalledProcessError as e:
        return {"error": e.stderr}
```

4. Run the server:
```bash
uvicorn ollama_server:app --host 127.0.0.1 --port 5000
```

5. If the server is set up from a different machine, then the next step is to create an SSH tunnel by running the following on the jetson (or whatever machine broadcasting):
```bash
ssh -L 5000:127.0.0.1:5000 <YOUR MACID>@<SERVER NAME>.cas.mcmaster.ca
```

### Step 3: On the Jetson make the ROS2 Node to call it:

1. Make a ROS2 workspace if you don't have one:
```bash
cd /ros2_ws/src
ros2 pkg create --build-type ament_python ollama_client
```

2. Then make a node at ollama_client/ollama_client/ollama_client_node.py
```python
TOO MUCH TO PUT IN HERE, SEE THE FILE IN THE REPO
```

3. Then build and source the workspace:
```bash
cd /ros2_ws
colcon build --symlink-install
source install/setup.bash
```

4. run the node for the server:
```bash
ros2 run ollama_client ollama_client_node
```

5.Run the node to send prompts:
```bash
ros2 run ollama_client ollama_prompt_node
```



