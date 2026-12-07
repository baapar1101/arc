"""Disposable host inventory fixtures; no Docker, network or real PBX."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import host_readiness as gate


class HostInventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.proc = self.root / "proc"
        (self.proc / "net").mkdir(parents=True)
        (self.proc / "meminfo").write_text("MemAvailable: 4194304 kB\n")
        self.header = "  sl  local_address rem_address st\n"
        self.ami = "0: 0100007F:13AE 00000000:0000 0A\n"
        (self.proc / "net/tcp").write_text(self.header + self.ami)
        (self.proc / "net/tcp6").write_text(self.header)
        (self.root / "certs").mkdir(mode=0o755)
        (self.root / "journal").mkdir(mode=0o700)
        (self.root / "edge.staging.env").write_text("SYNTHETIC=never-report\n")
        (self.root / "edge.staging.env").chmod(0o600)
        for name in ("edge.key", "edge.crt", "edge-ca.crt", "postgres-ca.crt", "redis-ca.crt"):
            file = self.root / "certs" / name
            file.write_text("synthetic\n")
            file.chmod(0o600 if name == "edge.key" else 0o644)
        owner = patch.multiple(gate, UID=os.getuid(), GID=os.getgid())
        owner.start()
        self.addCleanup(owner.stop)
        self.kwargs = dict(proc=self.proc, env={"ARC_EDGE_HOST_INVENTORY_CONFIRMED": "1"},
                           system="Linux", cpus=4, disk_free=gate.MIN_DISK,
                           which=lambda _: "/synthetic/tool")

    def report(self, **updates):
        return gate.inventory(self.root, **(self.kwargs | updates))

    def test_valid_inventory_is_not_deployment_approval(self):
        report = self.report()
        self.assertTrue(report["local_inventory_passed"])
        self.assertTrue(all(report["checks"].values()))
        for name in ("docker_daemon_verified", "provider_isolation_verified",
                     "firewall_verified", "connected_preflight_verified",
                     "deployment_authorized", "production_ready"):
            self.assertIs(report[name], False)
        self.assertNotIn("never-report", str(report))

    def test_opt_in_and_linux_required(self):
        for updates in ({"env": {}}, {"system": "Windows"}):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                self.report(**updates)

    def test_resource_and_cli_floors(self):
        for updates, name in (({"cpus": 1}, "cpu_floor_met"),
                              ({"disk_free": 0}, "work_directory_free_space_floor_met"),
                              ({"which": lambda _: None}, "docker_cli_present")):
            with self.subTest(name=name):
                report = self.report(**updates)
                self.assertFalse(report["checks"][name])
                self.assertFalse(report["local_inventory_passed"])
        (self.proc / "meminfo").write_text("MemAvailable: 1024 kB\n")
        self.assertFalse(self.report()["checks"]["available_memory_floor_met"])

    def test_public_ami_refused(self):
        (self.proc / "net/tcp").write_text(self.header + self.ami +
                                         "1: 00000000:13AE 00000000:0000 0A\n")
        self.assertFalse(self.report()["checks"]["ami_loopback_only"])

    def test_missing_ami_refused(self):
        (self.proc / "net/tcp").write_text(self.header)
        self.assertFalse(self.report()["checks"]["ami_loopback_only"])

    def test_occupied_edge_ports_refused_including_ipv6(self):
        (self.proc / "net/tcp").write_text(self.header + self.ami +
                                         "1: 0100007F:20FB 00000000:0000 0A\n")
        (self.proc / "net/tcp6").write_text(self.header +
            "0: 00000000000000000000000000000000:2384 00000000000000000000000000000000:0000 0A\n")
        report = self.report()
        self.assertFalse(report["checks"]["edge_https_port_free"])
        self.assertFalse(report["checks"]["audiosocket_port_free"])

    def test_missing_listener_inventory_refused(self):
        (self.proc / "net/tcp6").unlink()
        with self.assertRaises(OSError):
            self.report()

    def test_unsafe_permissions_refused(self):
        (self.root / "edge.staging.env").chmod(0o644)
        (self.root / "certs/edge.key").chmod(0o644)
        (self.root / "journal").chmod(0o755)
        report = self.report()
        for name in ("private_env_file", "tls_private_key", "private_journal_directory"):
            self.assertFalse(report["checks"][name])

    def test_symlink_and_hardlink_refused(self):
        key = self.root / "certs/edge.key"
        key.rename(self.root / "original")
        key.symlink_to(self.root / "original")
        self.assertFalse(self.report()["checks"]["tls_private_key"])
        key.unlink()
        os.link(self.root / "original", key)
        self.assertFalse(self.report()["checks"]["tls_private_key"])

    def test_unsafe_cert_directory_refused(self):
        (self.root / "certs").chmod(0o777)
        self.assertFalse(self.report()["checks"]["tls_directory"])
        self.assertFalse(self.report()["checks"]["tls_public_files"])


if __name__ == "__main__":
    unittest.main()
