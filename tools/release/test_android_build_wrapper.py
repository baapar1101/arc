"""Exercise the actual build shell with a synthetic Flutter command."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[2] / "hesabixUI/hesabix_ui/tool"

class AndroidBuildWrapperTest(unittest.TestCase):
    def test_success_and_original_failure_status(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            tool = root / "tool"
            tool.mkdir()
            for name in ("arc_android_debug_build.sh", "arc_gradle_diagnostics.py"):
                shutil.copyfile(TOOLS / name, tool / name)
            stub = root / "flutter"
            stub.write_text("""#!/bin/sh
if [ "$ARC_TEST_FAIL" = 1 ]; then
  echo 'FAILURE: Build failed with an exception.'
  echo 'What went wrong: synthetic root cause'
  i=0
  while [ "$i" -lt 300 ]; do
    echo '  at synthetic.StackTrace'
    i=$((i+1))
  done
  exit 23
fi
mkdir -p build/app/outputs/flutter-apk
printf 'fixture' > build/app/outputs/flutter-apk/app-debug.apk
""")
            stub.chmod(0o755)
            log = root / "build.log"
            args = ["bash", str(tool / "arc_android_debug_build.sh"), str(log)]
            env = dict(os.environ, PATH=str(root)+os.pathsep+os.environ["PATH"])
            for fail in ("0", "1"):
                result = subprocess.run(args, env=dict(env, ARC_TEST_FAIL=fail),
                                        capture_output=True, text=True, timeout=10)
                if fail == "0":
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("ARC_ANDROID_DEBUG_BUILD_READY", result.stdout)
                else:
                    self.assertEqual(result.returncode, 23, result.stderr)
                    self.assertIn("synthetic root cause", result.stdout)
                    self.assertIn("synthetic root cause", log.read_text())

if __name__ == "__main__":
    unittest.main()
