"""Collect a small, read-only workstation health snapshot."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys


def names(values):
    if len(values) > 10:
        raise ValueError("select at most ten service names")
    seen = set()
    for name in values:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.@-]{0,79}", name):
            raise ValueError("invalid service name (use simple names without wildcards)")
        key = name.casefold() if sys.platform == "win32" else name
        if key in seen:
            raise ValueError("duplicate service name")
        seen.add(key)
    return values


def query_service(name, system=sys.platform):
    if system.startswith("linux"):
        unit = name if name.endswith(".service") else name + ".service"
        command = ["systemctl", "show", "--no-pager", "--property=LoadState",
                   "--property=ActiveState", "--", unit]
    elif system == "win32":
        # name has already passed names(): no quote, wildcard, or interpolation.
        ps = ("$ErrorActionPreference='Stop'; "
              f"(Get-Service -Name '{name}').Status.ToString()")
        command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps]
    else:
        return {"name": name, "status": "not_supported"}
    try:
        proc = subprocess.run(command, capture_output=True, timeout=3, check=False)
    except FileNotFoundError:
        return {"name": name, "status": "unavailable"}
    except subprocess.TimeoutExpired:
        return {"name": name, "status": "timed_out"}
    except OSError:
        return {"name": name, "status": "unavailable"}
    text = proc.stdout.decode("utf-8", "replace").strip()
    if system.startswith("linux"):
        fields = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
        state = fields.get("ActiveState")
        if fields.get("LoadState") == "not-found":
            state = "not_found"
        elif proc.returncode or state not in {"active", "reloading", "inactive", "failed",
                                             "activating", "deactivating", "maintenance", "refreshing"}:
            state = "unavailable"
    else:
        state = text.lower()
        if proc.returncode or state not in {"running", "stopped", "paused", "startpending",
                                            "stoppending", "continuepending", "pausepending"}:
            state = "unavailable"
    return {"name": name, "status": state}


def collect(path, service_names, min_free_percent):
    if not path.is_dir():
        raise ValueError("disk path must be an existing directory")
    disk = shutil.disk_usage(path)
    if disk.total <= 0:
        raise ValueError("filesystem did not report a positive capacity")
    free_percent = 100 * disk.free / disk.total
    observations = [query_service(name) for name in service_names]
    findings = []
    if free_percent < min_free_percent:
        findings.append("disk_below_free_space_threshold")
    if any(s["status"] not in {"active", "running"} for s in observations):
        findings.append("one_or_more_selected_services_need_review")
    return {
        "sampled_at": datetime.now(timezone.utc).isoformat(),
        "os": {"system": platform.system(), "release": platform.release(),
               "architecture": platform.machine(), "logical_cpu_count": os.cpu_count()},
        "filesystem": {"total_bytes": disk.total, "free_bytes": disk.free,
                       "free_percent": round(free_percent, 2), "min_free_percent": min_free_percent},
        "selected_services": observations,
        "review": findings,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--disk-path", type=Path, default=Path.cwd(), help="directory on the filesystem to measure")
    p.add_argument("--service", action="append", default=[], help="exact local service name; repeat to select more")
    p.add_argument("--min-free-percent", type=float, default=10.0)
    p.add_argument("--output", type=Path, help="new JSON file; default stdout")
    a = p.parse_args()
    try:
        if not 0 <= a.min_free_percent <= 100:
            raise ValueError("min-free-percent must be 0–100")
        selected = names(a.service)
        result = json.dumps(collect(a.disk_path, selected, a.min_free_percent), indent=2, allow_nan=False)
        if a.output:
            with a.output.open("x", encoding="utf-8") as f:
                f.write(result + "\n")
            print("Diagnostic snapshot saved.")
        else:
            print(result)
    except (OSError, ValueError) as exc:
        print(f"Cannot collect workstation diagnostics: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
