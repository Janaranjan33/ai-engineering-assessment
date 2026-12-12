"""Read-only hardware tools. The LLM can only pick a tool name; it never writes a command."""
import json, re, shutil, subprocess

# Allow-list: name -> (fixed argv, needs_root). Nothing else can ever be executed.
COMMANDS = {
    "lscpu": (["lscpu", "-J"], False),
    "free": (["free", "-b"], False),
    "lsblk": (["lsblk", "-J", "-b", "-o", "NAME,SIZE,TYPE,ROTA,TRAN,MODEL"], False),
    "lspci": (["lspci"], False),
    "nvidia": (["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"], False),
    "dmidecode_mem": (["dmidecode", "-t", "memory"], True),
}

def run(name):
    """Returns (output, error). Root commands use `sudo -n`, which never prompts for a password."""
    argv, root = COMMANDS[name]
    if not root and shutil.which(argv[0]) is None:
        return None, f"{argv[0]} is not installed on this machine"
    if root and shutil.which("sudo") is None:
        return None, "sudo is not available"
    try:
        p = subprocess.run((["sudo", "-n"] if root else []) + argv, capture_output=True, text=True, timeout=15)
    except subprocess.TimeoutExpired:
        return None, "command timed out"
    if p.returncode != 0:
        return None, "needs root permission (run `sudo -v` first)" if root else (p.stderr.strip()[:200] or "command failed")
    return p.stdout, None

def gb(n):
    return round(int(n) / 1024**3, 1)

# ---- parsers: raw command output -> small dicts ----
def parse_lscpu(text):
    f = {x["field"].rstrip(":").strip(): x["data"] for x in json.loads(text)["lscpu"]}
    keys = {"Model name": "model", "Architecture": "architecture", "CPU(s)": "logical_cpus",
            "Thread(s) per core": "threads_per_core", "Core(s) per socket": "cores_per_socket",
            "Socket(s)": "sockets", "CPU max MHz": "max_mhz"}
    return {v: f[k] for k, v in keys.items() if k in f}

def parse_free(text):
    out = {}
    for line in text.splitlines():
        p = line.split()
        if p and p[0] in ("Mem:", "Swap:"):
            out[p[0].rstrip(":").lower()] = {"total_gb": gb(p[1]), "available_gb": gb(p[6]) if p[0] == "Mem:" else gb(p[3])}
    return out

def parse_lsblk(text):
    disks = []
    for d in json.loads(text)["blockdevices"]:
        if d.get("type") != "disk" or not int(d.get("size") or 0) or d["name"].startswith("zram"):
            continue
        rota = d.get("rota") in (True, 1, "1")
        virtual = "virtual" in (d.get("model") or "").lower() or d.get("tran") == "virtio" or d["name"].startswith("vd")
        kind = ("unknown (virtual disk, cannot tell the real drive type)" if virtual else
                "NVMe SSD" if (d.get("tran") == "nvme" or d["name"].startswith("nvme")) else ("HDD" if rota else "SSD"))
        disks.append({"name": d["name"], "size_gb": gb(d["size"]), "type": kind,
                      "model": (d.get("model") or "").strip() or None, "interface": d.get("tran")})
    return disks

def parse_dmidecode(text):
    info = {}
    m = re.search(r"Maximum Capacity: (.+)", text)
    n = re.search(r"Number Of Devices: (\d+)", text)
    if not m and not n:
        raise ValueError("no memory slot data in dmidecode output")
    if m: info["max_capacity"] = m.group(1).strip()
    if n: info["slots_total"] = int(n.group(1))
    mods = []
    for block in text.split("Memory Device")[1:]:
        size = re.search(r"\n\s*Size: (.+)", block)
        if size and "No Module" not in size.group(1):
            kind, speed = re.search(r"\n\s*Type: (.+)", block), re.search(r"\n\s*Speed: (.+)", block)
            mods.append({"size": size.group(1).strip(), "type": kind and kind.group(1).strip(),
                         "speed": speed and speed.group(1).strip()})
    info["modules"], info["slots_used"] = mods, len(mods)
    if "slots_total" in info:
        info["slots_free"] = info["slots_total"] - len(mods)
    return info

def parse_lspci(text):
    pat = r"^\S+ (?:VGA compatible controller|3D controller|Display controller): (.*)$"
    return [m.group(1) for m in map(lambda l: re.match(pat, l), text.splitlines()) if m]

# ---- tools the LLM may call ----
def _get(name, parser):
    out, err = run(name)
    if err:
        return None, err
    try:
        return parser(out), None
    except (ValueError, KeyError, IndexError) as e:
        return None, f"could not parse {name} output ({e})"

def get_cpu():
    data, err = _get("lscpu", parse_lscpu)
    return {"error": err} if err else data

def get_memory():
    data, err = _get("free", parse_free)
    if err:
        return {"error": err}
    slots, slot_err = _get("dmidecode_mem", parse_dmidecode)
    data["slots"] = slots if slots else {"unavailable": slot_err, "note": "Slot count, installed modules and maximum capacity are UNKNOWN. Do not guess."}
    return data

def get_storage():
    data, err = _get("lsblk", parse_lsblk)
    return {"error": err} if err else {"disks": data}

def get_gpu():
    data, err = _get("lspci", parse_lspci)
    result = {"devices": data} if data is not None else {"lspci_error": err}
    out, _ = run("nvidia") if shutil.which("nvidia-smi") else (None, None)
    if out:
        result["nvidia"] = out.strip()
    return result

def get_system():
    info = {}
    try:
        info = dict(l.rstrip().split("=", 1) for l in open("/etc/os-release") if "=" in l)
    except OSError:
        pass
    return {"os": info.get("PRETTY_NAME", "unknown").strip('"')}

TOOLS = {
    "get_cpu": (get_cpu, "CPU model, cores, threads, architecture, max speed"),
    "get_memory": (get_memory, "Installed RAM, available RAM, swap, memory slots used/free and maximum supported capacity"),
    "get_storage": (get_storage, "Disks with size and type (NVMe SSD, SSD or HDD)"),
    "get_gpu": (get_gpu, "Graphics cards and GPU memory"),
    "get_system": (get_system, "Operating system name"),
}

def call(name):
    if name not in TOOLS:
        return {"error": f"unknown tool {name}"}
    return TOOLS[name][0]()

SCHEMA = [{"type": "function", "function": {"name": n, "description": d,
           "parameters": {"type": "object", "properties": {}}}} for n, (_, d) in TOOLS.items()]
