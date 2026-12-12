"""Runs without any LLM: python tests.py"""
import json
import agent, tools

LSCPU = json.dumps({"lscpu": [{"field": "Architecture:", "data": "x86_64"}, {"field": "CPU(s):", "data": "8"},
        {"field": "Model name:", "data": "Intel Core i5"}, {"field": "Thread(s) per core:", "data": "2"}]})
LSBLK = json.dumps({"blockdevices": [{"name": "nvme0n1", "size": 512110190592, "type": "disk", "rota": False, "tran": "nvme", "model": "Samsung"},
        {"name": "sda", "size": 1000204886016, "type": "disk", "rota": True, "tran": "sata", "model": None},
        {"name": "loop0", "size": 1000, "type": "loop", "rota": False, "tran": None, "model": None}]})
FREE = "              total used free shared buff/cache available\nMem: 17179869184 4000000000 8000000000 0 5000000000 12884901888\nSwap: 2147483648 0 2147483648\n"
DMI = """Physical Memory Array
\tMaximum Capacity: 64 GB
\tNumber Of Devices: 2
Memory Device
\tSize: 16 GB
\tType: DDR4
\tSpeed: 3200 MT/s
Memory Device
\tSize: No Module Installed
"""
LSPCI = "00:02.0 VGA compatible controller: Intel Corporation UHD Graphics\n01:00.0 3D controller: NVIDIA Corporation GA107\n00:1f.3 Audio device: Intel\n"

assert tools.parse_lscpu(LSCPU)["model"] == "Intel Core i5"
assert [d["type"] for d in tools.parse_lsblk(LSBLK)] == ["NVMe SSD", "HDD"]
assert tools.parse_free(FREE)["mem"]["total_gb"] == 16.0
d = tools.parse_dmidecode(DMI)
assert (d["slots_total"], d["slots_used"], d["slots_free"], d["max_capacity"]) == (2, 1, 1, "64 GB")
assert len(tools.parse_lspci(LSPCI)) == 2
assert "error" in tools.call("rm -rf /"), "unknown tool names must be refused"

# agent loop with a fake model: asks for a tool, then answers from the result
replies = iter([{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "get_system"}}]},
                {"role": "assistant", "content": "done"}])
agent.chat = lambda messages: next(replies)
h = agent.new_history()
assert agent.ask(h, "what OS?") == "done" and h[-2]["role"] == "tool"
try:
    tools.parse_dmidecode("# No SMBIOS nor DMI entry point found, sorry.\n")
    raise AssertionError("empty dmidecode output must be an error")
except ValueError:
    pass
print("all tests passed")
