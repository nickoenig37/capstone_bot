import requests
import time

OLLAMA_URL = "http://localhost:11434/api/chat"       # Points to the Ollama API on the SSH machine
MODEL = "llama3.2"                                   # The default model to use from Ollama
SYSTEM_PROMPT = "You are a helpful robot assistant." # The default system prompt for the LLM
MAX_MEMORY_CONTEXT = 100                             # Max number of messages to keep in memory (excluding system prompt)

class LLM:
    """
    The core logic for Large Language Model (LLM) interaction using the ollama API on a remote machine.
    It maintains a conversation history with a sliding window memory to avoid reaching the context limit.
    """
    def __init__(self):
        self.system_prompt = {"role": "system", "content": SYSTEM_PROMPT}
        self.history = [self.system_prompt]

    def _manage_memory(self):
        """
        Trims history of conversation if it gets too long.
        Always preserves the System Prompt at index 0.
        """
        # If history (minus system prompt) exceeds the limit, trim the oldest messages by the excess amount
        if len(self.history) - 1 > MAX_MEMORY_CONTEXT:
            excess_messages = len(self.history) - 1 - MAX_MEMORY_CONTEXT
            self.history = [self.system_prompt] + self.history[excess_messages + 1:]
            print("Trimmed conversation history to manage memory.")

    def generate_response(self, prompt):
        # Add new user message to history of conversation, and trim if necessary
        self.history.append({"role": "user", "content": prompt})
        self._manage_memory()

        # Set up the request payload to send to Ollama
        payload = {
            "model": MODEL,
            "messages": self.history,
            "stream": False
        }
        
        start_time = time.time()
        
        try:
            print(f"Initiating request (Sending {len(self.history)} messages)...")

            # Send the POST request to the Ollama API on the remote machine. This will block until a response is received
            response = requests.post(OLLAMA_URL, json=payload, timeout=30)
            response.raise_for_status()
            
            # Retrieve the response from the JSON reponse object
            data = response.json()
            answer = data['message']['content']
            
            # Add response to history of conversation
            self.history.append({"role": "assistant", "content": answer})
            
            duration = time.time() - start_time
            print(f"Response complete. Received in {duration:.2f}s")
            return answer.strip()

        except requests.exceptions.ConnectionError:
            return "Error: SSH Tunnel is down. Check the ssh tunnel."
        except requests.exceptions.Timeout:
            return "Error: Request timed out. Check the model."
        except Exception as e:
            return f"Error: {str(e)}"

    def start_new_conversation(self):
        """
        Clears the conversation history, retaining only the system prompt to start a new conversation.
        """
        self.history = [self.system_prompt]
        print("Memory cleared.")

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
            if user_input.lower() == 'clear':
                llm.start_new_conversation()
                continue
            
            reply = llm.generate_response(user_input)
            print(f"Response: {reply}\n")
    except KeyboardInterrupt:
        print("\nLLM interrupted by user.")

if __name__ == "__main__":
    main()