from pathlib import Path
import json

root = Path(__file__).resolve().parents[1]
en = {
    "barcodeBindingProductName": "Product name",
    "barcodeBindingProductCode": "Product code",
    "barcodeBindingGeneralBarcode": "General barcode",
    "barcodeBindingPrice": "Price",
    "barcodeBindingSalePrice": "Sale price",
    "barcodeBindingSerial": "Serial",
    "barcodeBindingInstanceBarcode": "Instance barcode",
    "barcodeBindingWarehouse": "Warehouse",
    "barcodeBindingBusinessName": "Business name",
    "barcodeBindingPrintCounter": "Print counter",
}
fa = {
    "barcodeBindingProductName": "نام کالا",
    "barcodeBindingProductCode": "کد کالا",
    "barcodeBindingGeneralBarcode": "بارکد عمومی",
    "barcodeBindingPrice": "قیمت",
    "barcodeBindingSalePrice": "قیمت فروش",
    "barcodeBindingSerial": "سریال",
    "barcodeBindingInstanceBarcode": "بارکد واحد",
    "barcodeBindingWarehouse": "انبار",
    "barcodeBindingBusinessName": "نام کسب‌وکار",
    "barcodeBindingPrintCounter": "شمارنده چاپ",
}

def append(path: Path, keys: dict[str, str]) -> None:
    text = path.read_text(encoding="utf-8")
    i = text.rfind("}")
    head = text[:i].rstrip()
    if not head.endswith(","):
        head += ","
    lines = [f'  "{k}": {json.dumps(v, ensure_ascii=False)},' for k, v in keys.items()]
    lines[-1] = lines[-1].rstrip(",")
    path.write_text(head + "\n" + "\n".join(lines) + "\n}\n", encoding="utf-8")

append(root / "lib/l10n/app_en.arb", en)
append(root / "lib/l10n/app_fa.arb", fa)
print("ok")
