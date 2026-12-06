import importlib.util
import json
import os
from unittest.mock import patch
from pathlib import Path
import tempfile
import unittest

SCRIPT = (Path(__file__).resolve().parents[2] /
          "hesabixUI/hesabix_ui/tool/arc_staging_web_artifact.py")
spec = importlib.util.spec_from_file_location("arc_staging_web_artifact", SCRIPT)
artifact = importlib.util.module_from_spec(spec)
spec.loader.exec_module(artifact)
SHA = "a" * 40


class StagingArtifactTest(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"ARC_STAGING_UI_ORIGIN": "https://ui.example.invalid",
            "ARC_STAGING_API_ORIGIN": "https://api.example.invalid",
            "ARC_STAGING_EDGE_ORIGIN": "https://edge.example.invalid"})
        env.start()
        self.addCleanup(env.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "index.html").write_text(
            '<link rel="preconnect" href="https://tamastore.ir" crossorigin>'
            '<link rel="dns-prefetch" href="https://tamastore.ir"><main>ARC</main>')
        (self.root / "main.dart.js").write_text("fixture")
        (self.root / "flutter_bootstrap.js").write_text("bootstrap")

    def test_staging_routes_and_digest(self):
        artifact.finalize(self.root, SHA)
        artifact.verify(self.root, SHA)
        self.assertNotIn("tamastore.ir", (self.root / "index.html").read_text())
        config = json.loads((self.root / "vercel.json").read_text())
        self.assertFalse(config["git"]["deploymentEnabled"])
        self.assertEqual(config["routes"][0]["headers"]["Cache-Control"], "no-store, max-age=0")
        self.assertEqual(config["routes"][1]["status"], 404)
        self.assertEqual(config["routes"][2], {"handle": "filesystem"})
        self.assertEqual(config["routes"][-1]["dest"], "/index.html")
        self.assertFalse(json.loads((self.root / "arc-release.json").read_text())["production_ready"])

    def test_policy_is_exact_and_origin_bound(self):
        artifact.finalize(self.root, SHA)
        config = json.loads((self.root / "vercel.json").read_text())
        policy = config["routes"][0]["headers"]["Content-Security-Policy"]
        directives = {p.split()[0]: p.split()[1:] for p in policy.split("; ")}
        self.assertEqual(directives["connect-src"], ["'self'",
            "https://api.example.invalid", "https://edge.example.invalid",
            "wss://api.example.invalid", "wss://edge.example.invalid"])
        self.assertEqual(directives["default-src"], ["'none'"])
        self.assertNotIn("'unsafe-eval'", directives["script-src"])
        self.assertEqual(directives["frame-ancestors"], ["'none'"])
        with patch.dict(os.environ, {"ARC_STAGING_API_ORIGIN": "https://other.example.invalid"}):
            with self.assertRaises(ValueError):
                artifact.verify(self.root, SHA)
        for bad in ("https://tamastore.ir", "https://api.example.invalid:443",
                    "https://api.example.invalid.", "https://bad host.invalid",
                    "https://api.example.invalid;connect-src *", "https://ui.example.invalid"):
            with patch.dict(os.environ, {"ARC_STAGING_API_ORIGIN": bad}):
                with self.assertRaises(ValueError):
                    artifact.approved_origins()

    def test_tampering_extra_files_and_wrong_sha(self):
        artifact.finalize(self.root, SHA)
        with self.assertRaises(ValueError):
            artifact.verify(self.root, "b" * 40)
        (self.root / "extra.js").write_text("extra")
        with self.assertRaises(ValueError):
            artifact.verify(self.root, SHA)
        (self.root / "extra.js").unlink()
        (self.root / "main.dart.js").write_text("changed")
        with self.assertRaises(ValueError):
            artifact.verify(self.root, SHA)

    def test_unreviewed_production_link_refused(self):
        (self.root / "index.html").write_text('<script src="https://tamastore.ir/app.js"></script>')
        with self.assertRaises(ValueError):
            artifact.finalize(self.root, SHA)

    def test_symlink_refused(self):
        (self.root / "link").symlink_to(self.root / "main.dart.js")
        with self.assertRaises(ValueError):
            artifact.finalize(self.root, SHA)


    def test_symlink_destinations_never_modified(self):
        for name in ("index.html", "vercel.json", "arc-release.json"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "outside"
                target.write_text("do not modify")
                destination = self.root / name
                destination.unlink(missing_ok=True)
                destination.symlink_to(target)
                with self.assertRaises(ValueError):
                    artifact.finalize(self.root, SHA)
                self.assertEqual(target.read_text(), "do not modify")
                destination.unlink()
                if name == "index.html":
                    destination.write_text("<main>ARC</main>")

    def test_root_symlink_and_hardlink_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            alias = Path(tmp) / "alias"
            alias.symlink_to(self.root, target_is_directory=True)
            original = (self.root / "index.html").read_text()
            with self.assertRaises(ValueError):
                artifact.finalize(alias, SHA)
            outside = Path(tmp) / "outside"
            os.link(self.root / "index.html", outside)
            with self.assertRaises(ValueError):
                artifact.finalize(self.root, SHA)
            self.assertEqual(outside.read_text(), original)

    def test_invalid_configuration_has_no_side_effects(self):
        original = (self.root / "index.html").read_text()
        with self.assertRaises(ValueError):
            artifact.finalize(self.root, "wrong")
        with patch.dict(os.environ, {"ARC_STAGING_API_ORIGIN": "https://tamastore.ir"}):
            with self.assertRaises(ValueError):
                artifact.finalize(self.root, SHA)
        self.assertEqual((self.root / "index.html").read_text(), original)
        self.assertFalse((self.root / "vercel.json").exists())


    def test_platform_only_policy_and_scope(self):
        with patch.dict(os.environ, {"ARC_STAGING_PROFILE": "platform-only",
            "ARC_STAGING_EDGE_ORIGIN": "", "ARC_STAGING_BUSINESS_ID": "",
            "ARC_STAGING_PBX_ID": ""}):
            artifact.finalize(self.root, SHA)
            artifact.verify(self.root, SHA)
            manifest = json.loads((self.root / "arc-release.json").read_text())
            self.assertEqual(manifest["profile"], "platform-only")
            self.assertEqual(set(manifest["approved_origins"]), {"ui", "api"})
            policy = json.loads((self.root / "vercel.json").read_text())["routes"][0]["headers"]["Content-Security-Policy"]
            self.assertIn("connect-src 'self' https://api.example.invalid;", policy)
            self.assertNotIn("wss:", policy)
            self.assertNotIn("edge.example.invalid", policy)
            for key in ("ARC_STAGING_EDGE_ORIGIN", "ARC_STAGING_BUSINESS_ID", "ARC_STAGING_PBX_ID"):
                with patch.dict(os.environ, {key: "unexpected"}):
                    with self.assertRaises(ValueError):
                        artifact.verify(self.root, SHA)
        with self.assertRaises(ValueError):
            artifact.verify(self.root, SHA)


if __name__ == "__main__":
    unittest.main()
