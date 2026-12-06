import platform
import importlib.util


def gpu_info() -> dict:
    info = {
        "python": platform.python_version(),
        "os": platform.platform(),
        "cuda_available": False,
        "device": "CPU",
        "torch_installed": bool(importlib.util.find_spec("torch")),
    }
    if info["torch_installed"]:
        import torch

        info.update(
            torch_version=torch.__version__,
            cuda_runtime=torch.version.cuda,
            cuda_available=torch.cuda.is_available(),
        )
        if torch.cuda.is_available():
            p = torch.cuda.get_device_properties(0)
            free, total = torch.cuda.mem_get_info()
            info.update(
                device=p.name,
                total_vram_bytes=total,
                free_vram_bytes=free,
                precision="bf16" if torch.cuda.is_bf16_supported() else "fp16",
                peak_vram_bytes=torch.cuda.max_memory_allocated(),
            )
    return info
