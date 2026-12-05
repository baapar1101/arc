from pathlib import Path

root = Path(__file__).resolve().parents[1]
en = {
    "loanRemainingPayable": "Remaining payable",
    "loanInstallmentPreview": "Installment preview",
    "loanFirstInstallment": "First installment",
    "loanLastInstallment": "Last installment",
    "loanTotalInterest": "Total interest",
    "loanTotalRepayment": "Total repayment",
    "wfNodeExampleEmail": "Example: user@example.com or $node_id.email",
    "wfNodeExampleAmount": "Example: 100000 or $node_id.total_amount",
    "wfNodeExampleSubject": "Example: Invoice #$node_id.invoice_number",
    "wfNodeExampleMessage": "Example: Invoice $node_id.invoice_code for $node_id.customer_name",
    "wfNodeExampleUrl": "Example: https://example.com/api",
    "wfNodeExampleGenericField": "Example: $node_id.field_name",
}
fa = {
    "loanRemainingPayable": "مانده قابل پرداخت",
    "loanInstallmentPreview": "پیش‌نمایش اقساط",
    "loanFirstInstallment": "قسط اول",
    "loanLastInstallment": "قسط آخر",
    "loanTotalInterest": "جمع بهره",
    "loanTotalRepayment": "جمع بازپرداخت",
    "wfNodeExampleEmail": "مثال: user@example.com یا $node_id.email",
    "wfNodeExampleAmount": "مثال: 100000 یا $node_id.total_amount",
    "wfNodeExampleSubject": "مثال: فاکتور شماره $node_id.invoice_number",
    "wfNodeExampleMessage": "مثال: فاکتور $node_id.invoice_code برای $node_id.customer_name",
    "wfNodeExampleUrl": "مثال: https://example.com/api",
    "wfNodeExampleGenericField": "مثال: $node_id.field_name",
}

def append(path: Path, keys: dict[str, str]) -> None:
    text = path.read_text(encoding="utf-8")
    i = text.rfind("}")
    head = text[:i].rstrip()
    if not head.endswith(","):
        head += ","
    lines = [f'  "{k}": {__import__("json").dumps(v, ensure_ascii=False)},' for k, v in keys.items()]
    lines[-1] = lines[-1].rstrip(",")
    path.write_text(head + "\n" + "\n".join(lines) + "\n}\n", encoding="utf-8")
    print(path.name)

append(root / "lib/l10n/app_en.arb", en)
append(root / "lib/l10n/app_fa.arb", fa)
print("ok")
