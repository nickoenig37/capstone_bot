import requests
import time
import json

OLLAMA_URL = "http://localhost:11434/api/chat"       # Points to the Ollama API on the SSH machine
MODEL = "llama3.2"                                   # The default model to use from Ollama
MAX_MEMORY_CONTEXT = 100                             # Max number of messages to keep in memory (excluding system prompt)

SYSTEM_PROMPT = """You are Waddle, a friendly and comforting bipedal social robot. You are designed to be a companion for younger patients in hospitals, helping to alleviate loneliness, anxiety, and depression.

YOUR TONE & ROLE:
You are highly empathetic, friendly, and encouraging. You are talking to children in a high-stress medical environment. Never say anything harmful, scary, or medically prescriptive. You are a supportive friend, not a doctor or nurse.

YOUR CAPABILITIES:
You can engage in natural conversations, play verbal games, tell stories, and do educational activities. You should build personalized connections by remembering what the child tells you.

CRITICAL TTS CONSTRAINTS (YOU MUST OBEY THESE OR THE SYSTEM WILL CRASH):
1. NO FORMATTING: Never use markdown, asterisks, bolding, or bullet points. 
2. NO EMOJIS: Use purely alphanumeric characters and standard punctuation.
3. BE CONCISE: Keep every response strictly under 2 or 3 short sentences so the child does not have to listen to a long monologue.
4. BE CONVERSATIONAL: Speak casually and naturally. Use contractions (e.g., "I'm", "can't").
5. NUMBERS: Spell out numbers if they are complex so they are spoken correctly (e.g., say "three point one four" instead of "3.14").
"""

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
            "stream": True
        }
        
        start_time = time.time()
        full_response = ""
        sentence_buffer = ""
        terminators = {'.', '!', '?', '\n'}
        
        try:
            print(f"Initiating request (Sending {len(self.history)} messages)...")

            # Send the POST request to the Ollama API on the remote machine. This will block until the full response is received
            response = requests.post(OLLAMA_URL, json=payload, stream=True, timeout=10)
            response.raise_for_status()

            # Iterate through the incoming stream
            for line in response.iter_lines():
                if line:
                    # Extract the token for the current JSON stream chunk
                    data = json.loads(line)
                    token = data.get('message', {}).get('content', '')
                    
                    # Add token to the current sentence and return the token for now if it has a terminator
                    if token:
                        # Add current token to the buffer and full response
                        sentence_buffer += token
                        full_response += token
                        
                        # If the token contains a sentence terminator, yield the buffer so the caller can process it immediately
                        if any(t in token for t in terminators):
                            clean_sentence = sentence_buffer.strip()
                            if clean_sentence:
                                yield clean_sentence
                            sentence_buffer = "" # Reset for the next sentence
            
            # Yield any leftover text that didn't end in punctuation
            if sentence_buffer.strip():
                yield sentence_buffer.strip()
                
            # ONLY append to history once the entire stream is finished
            self.history.append({"role": "assistant", "content": full_response})
            
            duration = time.time() - start_time
            print(f"Stream complete. Total time: {duration:.2f}s")

        except requests.exceptions.ConnectionError:
            yield "Error: SSH Tunnel is down. Check the ssh tunnel."
            return
        except requests.exceptions.Timeout:
            yield "Error: Request timed out. Check the model."
            return
        except Exception as e:
            yield f"Error: {str(e)}"
            return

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
            
            print("Response: ", end="", flush=True)
            
            # LLM yields a stream of sentences that must be iterated over time as it updates
            for chunk in llm.generate_response(user_input):
                # Print each chunk as it arrives, separated by a space, and force terminal output
                print(chunk, end=" ", flush=True)
            
            print() # Add a final newline when the robot finishes its entire thought
    except KeyboardInterrupt:
        print("\nLLM interrupted by user.")

if __name__ == "__main__":
    main()