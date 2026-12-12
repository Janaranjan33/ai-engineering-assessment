import json, os, requests

URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
CHAT = os.getenv("CHAT_MODEL", "llama3.2:3b")
EMBED = os.getenv("EMBED_MODEL", "nomic-embed-text")

def embed(text):
    r = requests.post(f"{URL}/api/embed", json={"model": EMBED, "input": text}, timeout=120)
    r.raise_for_status()
    return r.json()["embeddings"][0]

def ask_json(system, data):
    """Instructions go in `system`; untrusted text is passed only as JSON data."""
    r = requests.post(f"{URL}/api/chat", timeout=300, json={
        "model": CHAT, "stream": False, "format": "json", "options": {"temperature": 0},
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": json.dumps(data)}]})
    r.raise_for_status()
    try:
        return json.loads(r.json()["message"]["content"])
    except (ValueError, KeyError):
        return {}
