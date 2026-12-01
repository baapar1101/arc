import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APPLY = ROOT / "_apply_l10n_file.py"
OUT = ROOT / "_extract_out"

JOBS = [
    ("widgets/barcode/mobile_barcode_scan_screen.dart", "barWeb"),
    ("widgets/workflow/workflow_analytics_dialog.dart", "wfAn"),
    ("widgets/support/user_support_tab_bar.dart", "usrSup"),
    ("widgets/support/ticket_csat_dialog.dart", "tktCsat"),
    ("widgets/support/ai_ticket_assistant.dart", "aiTkt"),
    ("widgets/person/person_balances_by_currency_card.dart", "pBal"),
    ("widgets/invoice/commission_percentage_field.dart", "commPct"),
    ("widgets/calculator/calculator_dialog.dart", "calcDlg"),
    ("widgets/support/ticket_action_bar.dart", "tktAct"),
    ("widgets/product/label_pdf_preview_embed_web.dart", "lblPdf"),
    ("widgets/hscript/hscript_params_form.dart", "hsPar"),
    ("widgets/ai/ai_workflow_chat_actions.dart", "aiWf"),
    ("widgets/ai/ai_skill_marketplace_card.dart", "aiMkt"),
]


def main() -> None:
    for rel, prefix in JOBS:
        stem = Path(rel).stem
        map_path = OUT / f"{stem}_en.json"
        cmd = [sys.executable, str(APPLY), rel, prefix, str(map_path), "all"]
        print("+", " ".join(cmd[-4:]))
        subprocess.check_call(cmd, cwd=str(ROOT.parent))


if __name__ == "__main__":
    main()
