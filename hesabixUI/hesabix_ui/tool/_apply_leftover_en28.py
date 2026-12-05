import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APPLY = ROOT / "_apply_l10n_file.py"
OUT = ROOT / "_extract_out"

JOBS = [
    ("services/business_api_service.dart", "bizApi"),
    ("services/biometric_auth_service_io.dart", "bioAuth"),
    ("services/credit_api_service.dart", "credApi"),
    (
        "services/android_notification_keepalive/android_notification_keepalive_service_io.dart",
        "keepAl",
    ),
    ("services/saved_filters_service.dart", "savFlt"),
    ("services/project_service.dart", "projSvc"),
    ("services/currency_service.dart", "curSvc"),
    ("services/receipt_payment_list_service.dart", "rpList"),
]


def main() -> None:
    for rel, prefix in JOBS:
        stem = Path(rel).stem
        map_path = OUT / f"{stem}_en.json"
        cmd = [sys.executable, str(APPLY), rel, prefix, str(map_path), "all"]
        print("+", rel)
        subprocess.check_call(cmd, cwd=str(ROOT.parent))


if __name__ == "__main__":
    main()
