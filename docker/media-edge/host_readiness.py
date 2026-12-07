"""Read-only Linux host inventory for an explicitly approved ARC staging host.

No socket connections, Docker daemon commands, credentials, file changes or
service startup. Local evidence is not a provider or PBX isolation guarantee.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import sys

PORTS = (8443, 9092, 5038)
UID = 10001
GID = 10001
MIN_DISK = 4 * 1024 ** 3
MIN_MEMORY = 2 * 1024 ** 3
MIN_CPUS = 2


def _metadata(path, *, directory=False, owner=None, private=False):
    try:
        info = path.lstat()
        if not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)):
            return False
        if not directory and info.st_nlink != 1:
            return False
        if owner is not None and (info.st_uid, info.st_gid) != owner:
            return False
        if private and info.st_mode & 0o077:
            return False
        if not private and info.st_mode & 0o022:
            return False
        return bool(info.st_mode & (0o400 if not directory else 0o100))
    except OSError:
        return False


def _listeners(proc):
    """Inspect kernel TCP tables, not the network; refuse incomplete data."""
    result = set()
    for name in ("tcp", "tcp6"):
        with (proc / "net" / name).open(encoding="ascii") as handle:
            header = next(handle, "")
            if "local_address" not in header or "st" not in header:
                raise ValueError("Invalid listener inventory")
            for row in handle:
                fields = row.split()
                if len(fields) < 4:
                    raise ValueError("Incomplete listener inventory")
                address, port = fields[1].split(":")
                if fields[3] == "0A":
                    result.add((name, address.upper(), int(port, 16)))
    return result


def _memory(proc):
    with (proc / "meminfo").open(encoding="ascii") as handle:
        for line in handle:
            if line.startswith("MemAvailable:"):
                fields = line.split()
                if len(fields) == 3 and fields[2] == "kB":
                    return int(fields[1]) * 1024
    raise ValueError("Available memory unknown")


def inventory(root, *, proc=Path("/proc"), env=None, system=None,
              cpus=None, disk_free=None, which=shutil.which):
    env = os.environ if env is None else env
    system = platform.system() if system is None else system
    if env.get("ARC_EDGE_HOST_INVENTORY_CONFIRMED") != "1" or system != "Linux":
        raise ValueError("Explicit Linux staging host inventory approval required")
    root = Path(root)
    if not root.is_absolute() or root.resolve() != root or not root.is_dir():
        raise ValueError("Canonical host directory required")
    certs = root / "certs"
    journal = root / "journal"
    tls_dir_ok = _metadata(certs, directory=True)
    checks = {
        "linux": True,
        "docker_cli_present": bool(which("docker")),
        "asterisk_cli_present": bool(which("asterisk")),
        "openssl_cli_present": bool(which("openssl")),
        "cpu_floor_met": ((os.cpu_count() if cpus is None else cpus) or 0) >= MIN_CPUS,
        "available_memory_floor_met": _memory(proc) >= MIN_MEMORY,
        "work_directory_free_space_floor_met": (
            shutil.disk_usage(root).free if disk_free is None else disk_free) >= MIN_DISK,
        "private_env_file": _metadata(root / "edge.staging.env", private=True),
        "private_journal_directory": _metadata(journal, directory=True,
                                                 owner=(UID, GID), private=True),
        "tls_directory": tls_dir_ok,
        "tls_private_key": tls_dir_ok and _metadata(certs / "edge.key",
                                      owner=(UID, GID), private=True),
        "tls_public_files": tls_dir_ok and all(
            _metadata(certs / name) for name in
            ("edge.crt", "edge-ca.crt", "postgres-ca.crt", "redis-ca.crt")),
    }
    listeners = _listeners(proc)
    # Conservative: any listener on either edge port is a conflict, even
    # if bound to another interface. AMI must be present ONLY on IPv4 loopback.
    checks["edge_https_port_free"] = not any(p == PORTS[0] for _, _, p in listeners)
    checks["audiosocket_port_free"] = not any(p == PORTS[1] for _, _, p in listeners)
    checks["ami_loopback_only"] = {
        (family, address) for family, address, p in listeners if p == PORTS[2]
    } == {("tcp", "0100007F")}
    return {"schema": "arc-edge-host-inventory-v1", "checks": checks,
            "local_inventory_passed": all(checks.values()),
            "docker_daemon_verified": False, "provider_isolation_verified": False,
            "firewall_verified": False, "connected_preflight_verified": False,
            "deployment_authorized": False, "production_ready": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        result = inventory(args.directory)
        print(json.dumps(result, sort_keys=True))
        return 0 if result["local_inventory_passed"] else 2
    except Exception:
        print("ARC_EDGE_HOST_INVENTORY_REFUSED", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
