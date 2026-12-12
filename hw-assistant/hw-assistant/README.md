# Hardware Q&A assistant (Linux, local)

    ollama pull qwen2.5:7b
    python3 -m venv .venv && . .venv/bin/activate
    pip install requests
    python tests.py     # no LLM needed
    sudo -v             # optional: lets the assistant read memory slots (dmidecode)
    python cli.py

## Design
question -> LLM picks a tool -> fixed read-only command -> parser -> JSON -> LLM answers from JSON

- Safety: the model only chooses from 5 named tools; each runs an allow-listed command with no
  shell and a timeout. It cannot write a command or pass arguments.
- Permissions: only `dmidecode` needs root. It runs as `sudo -n` (never prompts or stores a
  password). If not allowed, the tool reports "unavailable" and the assistant says it cannot
  tell the slot count or maximum RAM.
- Accuracy: the prompt requires answers from tool results only. Errors and missing tools are
  returned as data so the model can say "I don't know".
- Follow-ups: the whole conversation, including tool results, is kept in history.
- Privacy: a local Ollama model, so nothing leaves the machine.
- Portability: missing commands are reported, not assumed. Tested parsers cover lscpu, lsblk,
  free, lspci and dmidecode formats from recent distros.

## Limits
Small models may misread results or skip a tool call. Virtual machines and WSL often have no
dmidecode data. No battery, network or temperature tools yet.

## Results (tested on WSL2)
- "How much RAM do I have?" -> installed RAM and swap from `free`; no claim about slots.
- "Is my SSD NVMe?" -> says it cannot tell, because WSL disks are virtual.
- "And what about the GPU?" -> follow-up answered from the GPU tool using the conversation history.
- "Can I add more RAM?" -> says slot count and maximum capacity are unknown on a virtual machine.
- "What is my CPU temperature?" -> says it has no tool for that.

## Bugs found while testing
On WSL, `dmidecode` returned no data, and the first version read that as "no modules installed"
and let the model guess a maximum RAM. Empty output is now treated as an error, the tool result
says the slot data is unknown, and the prompt forbids guessing or treating "unknown" as "none".
