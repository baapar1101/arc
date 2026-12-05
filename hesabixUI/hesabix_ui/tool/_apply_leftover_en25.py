import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APPLY = ROOT / "_apply_l10n_file.py"
OUT = ROOT / "_extract_out"

JOBS = [
    ("widgets/support/user_support_page_header.dart", "usrSup"),
    ("widgets/report_template/embedded_pdf_iframe_web.dart", "pdfEmb"),
    ("widgets/person/person_groups_manage_dialog.dart", "pGrp"),
    ("widgets/hscript/hscript_plan_banner.dart", "hsPlan"),
    ("widgets/fx/report_currency_filter_dropdown.dart", "fxFilt"),
    ("widgets/data_table/column_settings_dialog.dart", "colSet"),
    ("widgets/ai/ai_copyable_code_block.dart", "aiCopy"),
    ("widgets/ai/ai_chat_home_view.dart", "aiHome"),
    ("widgets/warehouse/warehouse_location_dropdown.dart", "whLoc"),
    ("widgets/warehouse/unique_product_selector_dialog.dart", "uniqPr"),
    ("widgets/support/ticket_attachment_picker.dart", "tktAtt"),
    ("widgets/permission/access_denied_page.dart", "accDen"),
    ("widgets/fx/fx_data_quality_banner.dart", "fxQual"),
    ("widgets/distribution/distribution_setup_wizard_sheet.dart", "distWz"),
    ("widgets/barcode/web_barcode_scan_screen_stub.dart", "barWeb"),
    ("widgets/ai/ai_chat_thread_view.dart", "aiThrd"),
    ("widgets/ai/ai_chat_onboarding_banner.dart", "aiOnb"),
    ("widgets/ai/ai_chat_model_chip.dart", "aiMdl"),
    ("widgets/ai/ai_chat_context_bar.dart", "aiCtx"),
    ("widgets/support/support_activity_chart.dart", "supAct"),
    ("widgets/report_template/studio/report_template_studio_gallery.dart", "rptGal"),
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
