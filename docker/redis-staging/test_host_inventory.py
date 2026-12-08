"""Synthetic offline host inventory tests. No real host access."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    "host_inventory", Path(__file__).with_name("host_inventory.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class InventoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.proc = self.root / "proc"
        (self.proc / "net").mkdir(parents=True)
        self.header = "sl local_address rem_address st\n"
        self.set_memory(4)
        self.set_listeners()
        self.env = {"ARC_REDIS_HOST_INVENTORY_CONFIRMED": "1"}

    def set_memory(self, gib):
        (self.proc / "meminfo").write_text(
            f"MemAvailable: {gib * 1024 ** 2} kB\n", encoding="ascii")

    def set_listeners(self, tcp="", tcp6=""):
        for family, entries in (("tcp", tcp), ("tcp6", tcp6)):
            (self.proc / "net" / family).write_text(
                self.header + entries, encoding="ascii")

    def call(self, profile="redis", **changes):
        options = dict(proc=self.proc, env=self.env, system="Linux",
                       cpus=2, disk_free=8 * module.GIB,
                       which=lambda name: "/synthetic/" + name)
        options.update(changes)
        return module.inventory(self.root, profile, **options)

    def test_redis_screen_does_not_authorize(self):
        result = self.call()
        self.assertTrue(result["local_screen_passed"])
        for key in ("capacity_qualified", "docker_daemon_verified",
                    "firewall_verified", "resource_isolation_verified",
                    "deployment_authorized", "production_ready"):
            self.assertFalse(result[key])

    def test_hybrid_needs_more_memory_and_loopback_ami(self):
        self.set_listeners("0: 0100007F:13AE 00000000:0000 0A\n")
        self.assertTrue(self.call("hybrid")["local_screen_passed"])
        self.set_memory(2)
        self.assertTrue(self.call()["local_screen_passed"])
        self.assertFalse(self.call("hybrid")["local_screen_passed"])

    def test_ipv6_redis_port_collision(self):
        self.set_listeners(tcp6="0: 00000000000000000000000000000000:3FFB 0:0 0A\n")
        result = self.call()
        self.assertEqual(result["occupied_required_ports"], [16379])
        self.assertFalse(result["local_screen_passed"])

    def test_hybrid_refuses_wildcard_ami(self):
        self.set_listeners("0: 00000000:13AE 00000000:0000 0A\n")
        self.assertFalse(self.call("hybrid")["checks"]["ami_loopback_only"])

    def test_disk_cpu_and_missing_docker(self):
        result = self.call(cpus=1, disk_free=0, which=lambda name: None)
        for key in ("cpu_floor_met", "free_disk_floor_met", "docker_cli_present"):
            self.assertFalse(result["checks"][key])

    def test_missing_approval_or_invalid_proc(self):
        with self.assertRaises(ValueError):
            self.call(env={})
        (self.proc / "net" / "tcp6").write_text("invalid\n", encoding="ascii")
        with self.assertRaises(ValueError):
            self.call()


if __name__ == "__main__":
    unittest.main()
