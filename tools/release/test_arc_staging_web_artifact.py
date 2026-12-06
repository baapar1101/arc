import importlib.util
import json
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


if __name__ == "__main__":
    unittest.main()
