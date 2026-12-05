from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
out = root / "tool/_extract_out"

pairs = [
    ("basalam_integration_page.extracted.dart", "lib/pages/business/basalam/basalam_integration_page.dart"),
    ("product_import_dialog.extracted.dart", "lib/widgets/product/product_import_dialog.dart"),
    ("workflow_node_config_dialog.extracted.dart", "lib/widgets/workflow/workflow_node_config_dialog.dart"),
    ("kardex_page.extracted.dart", "lib/pages/business/kardex_page.dart"),
]


def inject_getter(text: str, class_pat: str, getter: str) -> str:
    m = re.search(class_pat, text)
    if not m:
        return text
    if getter.strip() in text[m.start() : m.start() + 2500]:
        return text
    # insert after first field block: first occurrence of "  @override\n  void initState" or first method
    start = m.end()
    # find first method after class
    n = re.search(r"\n  (?:@override\n  )?(?:Future<void>|Widget|void|bool|String|int) ", text[start:start+8000])
    if not n:
        return text
    ins = start + n.start()
    return text[:ins] + "\n" + getter + text[ins:]


def cleanup(text: str, use_l10n: bool) -> str:
    text = re.sub(
        r"\n[ \t]*final isFa = AppLocalizations\.of\(context\)\.localeName\.startsWith\('fa'\);\n",
        "\n    final t = AppLocalizations.of(context);\n",
        text,
    )
    text = re.sub(
        r"\n[ \t]*final isFa = Localizations\.localeOf\(context\)\.languageCode == 'fa';\n",
        "\n",
        text,
    )
    text = re.sub(
        r"\n[ \t]*final isFa = t\.localeName\.startsWith\('fa'\);\n",
        "\n",
        text,
    )
    text = re.sub(
        r"\n[ \t]*final isFa = _workflowLangIsFa\(\);\n",
        "\n",
        text,
    )
    if use_l10n:
        text = text.replace("t.wfNode", "l10n.wfNode")
    return text


basalam = (out / "basalam_integration_page.extracted.dart").read_text(encoding="utf-8")
basalam = cleanup(basalam, False)
basalam = inject_getter(
    basalam,
    r"class _BasalamIntegrationPageState extends State<BasalamIntegrationPage> \{",
    "  AppLocalizations get t => AppLocalizations.of(context);\n",
)

imp = (out / "product_import_dialog.extracted.dart").read_text(encoding="utf-8")
imp = cleanup(imp, False)

wf = (out / "workflow_node_config_dialog.extracted.dart").read_text(encoding="utf-8")
wf = cleanup(wf, True)
wf = inject_getter(
    wf,
    r"class _WorkflowNodeConfigDialogState extends State<WorkflowNodeConfigDialog> \{",
    "  AppLocalizations get l10n => AppLocalizations.of(context);\n",
)

kardex = (out / "kardex_page.extracted.dart").read_text(encoding="utf-8")
kardex = cleanup(kardex, False)

(out / "basalam_integration_page.extracted.dart").write_text(basalam, encoding="utf-8")
(out / "product_import_dialog.extracted.dart").write_text(imp, encoding="utf-8")
(out / "workflow_node_config_dialog.extracted.dart").write_text(wf, encoding="utf-8")
(out / "kardex_page.extracted.dart").write_text(kardex, encoding="utf-8")

for src_name, dest in pairs:
    src = out / src_name
    (root / dest).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    print("copied", dest)

# append ARB
def append_arb(arb: Path, frags: list[Path]) -> None:
    text = arb.read_text(encoding="utf-8")
    i = text.rfind("}")
    head = text[:i].rstrip()
    if not head.endswith(","):
        head += ","
    extra = "\n".join(p.read_text(encoding="utf-8").rstrip().rstrip(",") for p in frags)
    extra = extra.replace("\n\n", "\n")
    # ensure commas between fragments
    lines = []
    for line in extra.splitlines():
        if not line.strip():
            continue
        lines.append(line)
    # add commas except last
    body = []
    for n, line in enumerate(lines):
        if n < len(lines) - 1 and not line.rstrip().endswith(",") and not line.strip().startswith("@"):
            # metadata lines already have commas usually
            if line.rstrip().endswith("}") or line.rstrip().endswith("},"):
                if not line.rstrip().endswith(","):
                    line = line.rstrip() + ","
            elif not line.rstrip().endswith(","):
                line = line.rstrip() + ","
        elif n == len(lines) - 1:
            line = line.rstrip().rstrip(",")
        body.append(line)
    arb.write_text(head + "\n" + "\n".join(body) + "\n}\n", encoding="utf-8")
    print("arb", arb.name)


frags_en = [
    out / "basalam_integration_page.en.arbfrag",
    out / "product_import_dialog.en.arbfrag",
    out / "workflow_node_config_dialog.en.arbfrag",
    out / "kardex_page.en.arbfrag",
]
frags_fa = [
    out / "basalam_integration_page.fa.arbfrag",
    out / "product_import_dialog.fa.arbfrag",
    out / "workflow_node_config_dialog.fa.arbfrag",
    out / "kardex_page.fa.arbfrag",
]
append_arb(root / "lib/l10n/app_en.arb", frags_en)
append_arb(root / "lib/l10n/app_fa.arb", frags_fa)
print("done")
