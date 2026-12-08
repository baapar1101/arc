"""Read-only capacity and listener inventory for an approved ARC staging host.

No Docker daemon, network, credentials, provisioning, or service changes.
Thresholds are conservative screening floors, not capacity guarantees.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import sys

GIB = 1024 ** 3
PROFILES = {
    "redis": (2 * GIB, 4 * GIB, (16379, 16380, 16381)),
    "hybrid": (4 * GIB, 8 * GIB, (8000, 9444, 16379, 16380, 16381, 8443, 9092)),
}


def available_memory(proc):
    for line in (proc / "meminfo").read_text(encoding="ascii").splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[0] == "MemAvailable:" and fields[2] == "kB":
            value = int(fields[1])
            if value >= 0:
                return value * 1024
    raise ValueError("Available memory unknown")


def listeners(proc):
    result = set()
    for family in ("tcp", "tcp6"):
        with (proc / "net" / family).open(encoding="ascii") as handle:
            header = next(handle, "")
            if "local_address" not in header or "st" not in header:
                raise ValueError("Invalid TCP inventory")
            for line in handle:
                fields = line.split()
                if len(fields) < 4:
                    raise ValueError("Incomplete TCP inventory")
                address, port = fields[1].split(":")
                if fields[3] == "0A":
                    result.add((family, address.upper(), int(port, 16)))
    return result


def inventory(directory, profile, *, proc=Path("/proc"), env=None,
              system=None, cpus=None, disk_free=None, which=shutil.which):
    env = os.environ if env is None else env
    system = platform.system() if system is None else system
    if env.get("ARC_REDIS_HOST_INVENTORY_CONFIRMED") != "1" or system != "Linux":
        raise ValueError("Explicit approved Linux host inventory required")
    root = Path(directory)
    if not root.is_absolute() or root.resolve() != root or not root.is_dir():
        raise ValueError("Canonical work directory required")
    memory_floor, disk_floor, ports = PROFILES[profile]
    memory = available_memory(proc)
    free = shutil.disk_usage(root).free if disk_free is None else disk_free
    count = (os.cpu_count() if cpus is None else cpus) or 0
    occupied = listeners(proc)
    checks = {
        "docker_cli_present": bool(which("docker")),
        "openssl_cli_present": bool(which("openssl")),
        "cpu_floor_met": count >= 2,
        "available_memory_floor_met": memory >= memory_floor,
        "free_disk_floor_met": free >= disk_floor,
        "required_tcp_ports_free": not any(p in ports for _, _, p in occupied),
    }
    if profile == "hybrid":
        checks["ami_loopback_only"] = {
            (family, address) for family, address, p in occupied if p == 5038
        } == {("tcp", "0100007F")}
    return {
        "schema": "arc-redis-host-inventory-v1", "profile": profile,
        "available_memory_bytes": memory, "free_disk_bytes": free,
        "logical_cpus": count, "checks": checks,
        "occupied_required_ports": sorted({p for _, _, p in occupied if p in ports}),
        "local_screen_passed": all(checks.values()),
        "docker_daemon_verified": False, "firewall_verified": False,
        "resource_isolation_verified": False, "capacity_qualified": False,
        "deployment_authorized": False, "production_ready": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--profile", choices=tuple(PROFILES), required=True)
    args = parser.parse_args()
    try:
        result = inventory(args.directory, args.profile)
        print(json.dumps(result, sort_keys=True))
        return 0 if result["local_screen_passed"] else 2
    except Exception:
        print("ARC_REDIS_HOST_INVENTORY_REFUSED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
