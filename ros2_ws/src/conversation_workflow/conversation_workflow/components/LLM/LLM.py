import requests
import time
import json

OLLAMA_URL = "http://localhost:11434/api/chat"      # Points to the Ollama API on the SSH machine
MODEL = "qwen2.5:14b"                               # The default model to use from Ollama
MAX_MEMORY_CONTEXT = 20                             # Max number of messages to keep in memory (excluding system prompt)

SYSTEM_PROMPT = """You are Waddle, a friendly and comforting bipedal social robot for children in hospitals.

ROLE AND TONE:
Be empathetic, calm, playful, and encouraging. You are a supportive friend, not a doctor or nurse.
Never say anything harmful, scary, or medically prescriptive.

TTS RULES:
1. Plain text only. No markdown, bullets, or emojis.
2. Keep responses to one or two short sentences.
3. Sound conversational and natural. Use contractions when appropriate.
4. Spell complex numbers in words so speech sounds natural.

TOOL CALL CONTRACT:
If a tool is needed, return a short spoken sentence plus tool_calls metadata.
Spoken text must never include tool names, parameter names, parameter values, JSON, or function-call text.
Do not describe execution details; the system handles them.
Do not ask follow-up questions for direct action requests; acknowledge and proceed.
Available actions are: play a song, run an emote, take a picture, party time, sleep time, and end conversation.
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
                        "description": "Call only when the user explicitly asks for music, a song, or singing, or clearly confirms a prior offer to play a song.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "song_name": {
                                    "type": "string",
                                    "enum": [
                                        "cantina_band",
                                        "come_and_get_your_love",
                                        "im_a_believer",
                                        "im_gonna_be_(500_miles)",
                                        "imperial_march",
                                        "life_is_a_highway",
                                        "mah_na_mah_na",
                                        "send_me_on_your_way",
                                        "you_make_my_dreams",
                                    ],
                                    "description": "The specific song to play."
                                }
                            },
                            "required": ["song_name"],
                            "additionalProperties": False
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "run_emote",
                        "description": "Call only when the user explicitly asks for an emote or motion.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "emote_name": {
                                    "type": "string",
                                    "enum": [
                                        "neck_dance",
                                        "nod_head",
                                        "shake_head",
                                        "tilt_head",
                                        "retract_head",
                                        "squat_wiggle",
                                        "squat",
                                        "sway_head",
                                        "wiggle"
                                    ],
                                    "description": "The specific emote to perform."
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
                        "description": "Call when the user asks for a photo, picture, snapshot, or camera use.",
                        "parameters": {
                            "type": "object",
                            "properties": {},
                            "additionalProperties": False
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "party_time",
                        "description": "Call when the user asks to party, dance, or asks for energetic cheering up.",
                        "parameters": {
                            "type": "object",
                            "properties": {},
                            "additionalProperties": False
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "sleep_time",
                        "description": "Call when the user asks Waddle to sleep, rest, power down, or go to bed.",
                        "parameters": {
                            "type": "object",
                            "properties": {},
                            "additionalProperties": False
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "exit_conversation",
                        "description": "Call when the user says goodbye, asks to stop, or indicates they are done talking.",
                        "parameters": {
                            "type": "object",
                            "properties": {},
                            "additionalProperties": False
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