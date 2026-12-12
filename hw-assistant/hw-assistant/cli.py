import requests
import agent

print("Hardware assistant (local). Type 'exit' to quit. Tip: run `sudo -v` first for memory slot details.")
history = agent.new_history()
while True:
    try:
        q = input("\nyou> ").strip()
    except (EOFError, KeyboardInterrupt):
        break
    if q in ("exit", "quit"):
        break
    if q:
        try:
            print("bot>", agent.ask(history, q))
        except requests.RequestException:
            print("bot> I can't reach the local model. Is `ollama serve` running?")
