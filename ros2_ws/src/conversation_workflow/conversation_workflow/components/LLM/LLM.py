import requests
import time

OLLAMA_URL = "http://localhost:11434/api/generate" # Points to the Ollama API on the SSH machine
MODEL = "llama3.2"                                 # The default model to use from Ollama

class LLM:
    """
    The core logic for Large Language Model (LLM) interaction using the ollama API on a remote machine.
    """
    def generate_response(self, prompt):
        """
        Sends text to the remote school computer and returns the response.
        """
        # Set up the request payload to send to Ollama
        payload = {
            "model": MODEL,
            "prompt": prompt,
            "stream": False
        }
        
        start_time = time.time()
        
        try:
            print(f"Initiating ollama request to remote machine...")

            # Send the POST request to the Ollama API on the remote machine. This will block until a response is received
            response = requests.post(OLLAMA_URL, json=payload, timeout=30)
            response.raise_for_status()
            
            # Retrieve the response from the JSON reponse object
            data = response.json()
            answer = data['response']
            
            duration = time.time() - start_time
            print(f"Response complete. Received in {duration:.2f}s")
            return answer.strip()

        except requests.exceptions.ConnectionError:
            return "Error: SSH Tunnel is down. Check the ssh tunnel."
        except requests.exceptions.Timeout:
            return "Error: Request timed out. Check the model."
        except Exception as e:
            return f"Error: {str(e)}"

# ==========================================
#  Standalone Test Mode: When this file is run directly, it simulates how the node would behave
# ==========================================
def main():
    """
    An immediate test of the LLM engine using the user's text input.
    This block ONLY runs if you execute: python LLM.py
    """
    llm = LLM()

    print("Enter text to send to the LLM (type 'exit' or 'quit' to stop):")
    try:
        while True:
            user_input = input("> ").strip()
            if user_input.lower() in ['exit', 'quit']:
                break
            
            reply = llm.generate_response(user_input)
            print(f"Response: {reply}\n")
    except KeyboardInterrupt:
        print("\nLLM interrupted by user.")

if __name__ == "__main__":
    main()