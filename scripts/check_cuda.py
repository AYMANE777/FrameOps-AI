"""Check the CUDA build and perform a small synchronized GPU operation."""
import json
import sys
import time

import torch

report = {"python": sys.version.split()[0], "torch": torch.__version__,
          "cuda_build": torch.version.cuda, "available": torch.cuda.is_available()}
if report["available"]:
    device = torch.cuda.current_device()
    report.update(name=torch.cuda.get_device_name(device),
                  capability=torch.cuda.get_device_capability(device),
                  architectures=torch.cuda.get_arch_list())
    started = time.monotonic()
    a = torch.randn((512, 512), device="cuda", dtype=torch.float16)
    b = a @ a
    torch.cuda.synchronize()
    report.update(matmul_finite=bool(torch.isfinite(b).all().item()),
                  seconds=round(time.monotonic() - started, 4))
print(json.dumps(report, indent=2))
if not report.get("matmul_finite"):
    raise SystemExit(1)
