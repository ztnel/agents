#!/usr/bin/env python3
"""Run the discovery smoke test for every host whose CLI is installed."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOSTS = {"copilot": [], "grok": [Path.home() / ".grok" / "bin" / "grok"]}


def main() -> int:
    ran, failed = [], []
    for host, fallbacks in HOSTS.items():
        if not (shutil.which(host) or any(path.is_file() for path in fallbacks)):
            print(f"skip {host}: CLI not installed")
            continue
        ran.append(host)
        if subprocess.run([sys.executable, str(HERE / f"{host}.py")]).returncode != 0:
            failed.append(host)
    if not ran:
        print("SMOKE_FAIL: no host CLI is installed", file=sys.stderr)
        return 1
    if failed:
        print(f"SMOKE_FAIL: {', '.join(failed)}", file=sys.stderr)
        return 1
    print(f"SMOKE_OK {' '.join(ran)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
