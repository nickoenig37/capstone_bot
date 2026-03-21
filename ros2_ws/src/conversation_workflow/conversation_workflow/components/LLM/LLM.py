import requests
import time
import json

OLLAMA_URL = "http://localhost:11434/api/chat"       # Points to the Ollama API on the SSH machine
MODEL = "qwen2.5:32b"                                # The default model to use from Ollama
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

The system is also able to do the following actions: End conversation, play a song, do an emote
If the user wants you to trigger one of these actions, follow these rules for you response:
- Respond with a short sentence accepting the request and responding with anything relevant to the reason for the request
- Do not provide specific details to what the response of the request will be like, as the system will handle that, not you. Ex. if the user says "Can you play a song for me?", do not respond with what kind of song it is or any details about the song.
- Do not ask the user for more information about the request, as the system will handle that, not you. Just provide an agreement.
- Provide the tool call at the end of your response so the system can parse it correctly.

LAST BUT NOT LEAST, KEEP RESPONSES SHORT, MAXING OUT AT A SENTENCE OR TWO.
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
            "stream": True,
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "play_song",
                        "description": "Play a song for the child.",
                        "parameters": {
                            "type": "object",
                            "properties": {}
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "run_emote",
                        "description": (
                            "Play a robot emote. Use when the user asks for a gesture, dance, nod, shake, "
                            "asks Waddle to react physically, or the users message or your response prompts an emote. "
                            "Allowed emotes: look_down, neck_dance, nod_head, shake_head, tilt_head."
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "emote_name": {
                                    "type": "string",
                                    "enum": [
                                        "look_down",
                                        "neck_dance",
                                        "nod_head",
                                        "shake_head",
                                        "tilt_head"
                                    ],
                                    "description": "The specific emote to perform. Use 'look_down' for sadness, shame, or deep thought. Use 'neck_dance' for extreme excitement, joy, or celebration. Use 'nod_head' for agreement or understanding. Use 'shake_head' for disagreement, disappointment, or disbelief. Use 'tilt_head' for confusion, curiosity, or inquisitiveness."
                                }
                            },
                            "required": ["emote_name"],
                            "additionalProperties": False
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "take_picture",
                        "description": "Take a picture.",
                        "parameters": {
                            "type": "object",
                            "properties": {}
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "exit_conversation",
                        "description": "End the conversation.",
                        "parameters": {
                            "type": "object",
                            "properties": {}
                        }
                    }
                }
            ]
        }
        
        start_time = time.time()
        full_response = ""
        sentence_buffer = ""
        terminators = {'.', '!', '?', '\n'}

        # Collect any tool calls to execute and append to history
        tool_calls = []
        
        try:
            print(f"Initiating request (Sending {len(self.history)} messages)...")

            # Send the POST request to the Ollama API on the remote machine. This will block until the full response is received
            response = requests.post(OLLAMA_URL, json=payload, stream=True, timeout=10)
            response.raise_for_status()

            # Iterate through the incoming stream
            for line in response.iter_lines():
                if line:
                    # Extract the message for the current JSON stream chunk
                    data = json.loads(line)
                    message = data.get('message', {})
                    
                    # 1. Check for tool call, which is a function to call that the LLM triggers
                    if 'tool_calls' in message:
                        for tool_call in message['tool_calls']:
                            tool_calls.append(tool_call)
                            func_name = tool_call.get('function', {}).get('name')
                            func_args = tool_call.get('function', {}).get('arguments')
                            
                            # Yield the tool call directly to the console instead of executing, specified by type "tool"
                            yield {"type": "tool", "name": func_name, "args": func_args}

                    # 2. Check for standard text tokens. Add token to the current sentence and return the token for now if it has a terminator
                    token = message.get('content', '')
                    if token:
                        # Add current token to the buffer and full response
                        sentence_buffer += token
                        full_response += token
                        
                        # If the token contains a sentence terminator, yield the buffer so the caller can process it immediately
                        if any(t in token for t in terminators):
                            clean_sentence = sentence_buffer.strip()
                            if clean_sentence:
                                yield {"type": "text", "content": clean_sentence}
                            sentence_buffer = "" # Reset for the next sentence
            
            # Yield any leftover text that didn't end in punctuation
            if sentence_buffer.strip():
                yield {"type": "text", "content": sentence_buffer.strip()}
                
            # ONLY append to history once the entire stream is finished
            assistant_message = {"role": "assistant", "content": full_response}
            if tool_calls:
                assistant_message["tool_calls"] = tool_calls
            
            self.history.append(assistant_message)
            
            duration = time.time() - start_time
            print(f"Stream complete. Total time: {duration:.2f}s")

        except requests.exceptions.ConnectionError:
            yield {"type": "text", "content": "Error: SSH Tunnel is down. Check the ssh tunnel."}
            return
        except requests.exceptions.Timeout:
            yield {"type": "text", "content": "Error: Request timed out. Check the model."}
            return
        except Exception as e:
            yield {"type": "text", "content": f"Error: {str(e)}"}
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
                if chunk["type"] == "text":
                    print(chunk["content"], end=" ", flush=True)
                elif chunk["type"] == "tool":
                    print(f"\nTool call: {chunk['name']} with args: {chunk['args']}", end=" ", flush=True)
            
            print() # Add a final newline when the robot finishes its entire thought
    except KeyboardInterrupt:
        print("\nLLM interrupted by user.")

if __name__ == "__main__":
    main()