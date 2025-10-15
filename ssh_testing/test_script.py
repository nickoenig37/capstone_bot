import requests

data = {"x": 3, "y": 5}
resp = requests.post("http://127.0.0.1:5000/compute", json=data)
print(resp.json())
