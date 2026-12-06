import json
import subprocess
from pathlib import Path
from src.gpu import gpu_info

if __name__ == "__main__":
    info = gpu_info()
    for name, command in [
        ("driver", ["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv"]),
        ("wsl", ["wsl", "--list", "--quiet"]),
    ]:
        try:
            result = subprocess.run(command, capture_output=True, timeout=10)
            info[name] = result.stdout.decode(errors="replace").replace("\u0000", "").strip()
        except (OSError, subprocess.TimeoutExpired):
            info[name] = "Not available"
    Path("docs").mkdir(exist_ok=True)
    Path("docs/environment.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(json.dumps(info, indent=2))
