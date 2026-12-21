#!/usr/bin/env python3
"""Build ps_pro_strings.json: English → Afghan Pashto (product/inventory UI)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from gen_ps_pro_strings import apply_glossary

SRC = Path("/tmp/pro_missing.json")
OUT = Path(__file__).resolve().parent / "ps_pro_strings.json"
PH_RE = re.compile(r"\{[^}]+\}")

# Exact English → Pashto (long / idiomatic strings).
PHRASE_EXACT: dict[str, str] = {
    "accept, conditional, or reject": "منل، مشروط، یا رد",
    "Approver user ids, comma separated": "د تایید کوونکي کاروونکي پیژندپاڼې، په کاما جلا",
    "Approver user ids in order, comma separated. Empty uses the default approver, or anyone with permission": (
        "د تایید کوونکي کاروونکي پیژندپاڼې په ترتیب، په کاما جلا. خالي پاتې کېدل د ډیفالټ "
        "تایید کوونکي یا هر چا لپاره دي چې اجازه ولري"
    ),
    "Amount {p0}. This notice is not an accounting document.": (
        "مبلغ {p0}. دا خبرتیا د حسابداري لاسوند نه ده."
    ),
    "Choosing later keeps the outgoing transfer under Awaiting approval.": (
        "که وروسته وټاکئ، بهرېدونکی لیږد به د تایید په تمه پاتې شي."
    ),
    "If you do not approve it now, the request stays under Awaiting approval.": (
        "که اوس تایید نکړئ، غوښتنه به د تایید په تمه پاتې شي."
    ),
    "Contracts ending within 30 days": "په ۳۰ ورځو کې پای ته رسېدونکي قراردادونه",
    "Demand is already covered": "اړتیا لا دمخه پوښل شوې ده",
    "Stock and open orders already cover this quantity. Save it anyway?": (
        "موجودي او خلاص امرونه دا مقدار لا دمخه پوښي. په هر حال ثبت کړئ؟"
    ),
    "No open suggestion. Refresh creates a draft need only after you convert it, never an order.": (
        "خلاص وړاندیز نشته. تازه کول یوازې مسوده اړتیا جوړوي کله چې تاسو یې واړوئ، هیڅکله امر نه."
    ),
    "No supplier profile yet. The person record stays in People; this list only stores approval status.": (
        "تر اوسه د عرضه کوونکي پروفایل نشته. د شخص ریکارډ په خلکو کې پاتې دی؛ دا لیست یوازې د تایید حالت ساتي."
    ),
    "Suggested {p0} — on hand {p1} — open PO {p2} — lead time {p3} days — source {p4} — last price {p5}. The reorder point is for the whole product, not each warehouse.": (
        "وړاندیز {p0} — په لاس {p1} — خلاص PO {p2} — د رسولو وخت {p3} ورځې — سرچینه {p4} — وروستۍ بیه {p5}. "
        "د بیا امر نقطه د ټول توکي لپاره ده، نه پر هر ګدام."
    ),
    "The procurement plugin is not active for this business.": (
        "د دې سوداګرۍ لپاره د تدارکاتو پلګین فعال نه دی."
    ),
    "Open Hesabix over HTTPS to use the camera, or choose a file.": (
        "د کیمرا کارولو لپاره Hesabix په HTTPS خلاص کړئ، یا فایل وټاکئ."
    ),
    "Internal IDs are not required. Copy a category path like \"Raw materials > Plastics\" from the template''s Categories sheet. An empty cell on update means do not change that field.": (
        "داخلي پېژندپاڼې اړینې نه دي. د کټګورۍ لاره لکه \"خام مواد > پلاستیک\" د کينډۍ د کټګورۍ پاڼې څخه کاپي کړئ. "
        "په تازه کولو کې خالي مخونه پدې مانا دي چې هغه ساحه مه بدلوئ."
    ),
    "1) Download the template.\n2) Fill only the Products sheet; other sheets list existing values.\n3) Edit or delete the sample row.\n4) Run a dry-run review, then import for real.": (
        "۱) کينډۍ ډاونلوډ کړئ.\n۲) یوازې د توکو پاڼه ډکه کړئ؛ نورې پاڼې موجودې ارزښتونه لیست کوي.\n"
        "۳) نمونې کرښه سمې یا حذف کړئ.\n۴) لومړی ازموینه وګورئ، بیا واقعي ایمپورت وکړئ."
    ),
    "On update, an empty cell keeps the current value. Write No explicitly to turn a flag off.": (
        "په تازه کولو کې خالي مخونه اوسنی ارزښت ساتي. د ګزینې بندولو لپاره صراحتاً «نه» ولیکئ."
    ),
    "To view this tab, invoice read permission is required. Ask your admin to grant invoices.view.": (
        "د دې ټب لیدو لپاره د فاکتور لوستلو اجازه اړینه ده. له خپل مدیر څخه invoices.view وغواړئ."
    ),
    "Ensure inventory tracking is enabled for this product.": (
        "ډاډه اوسئ چې د دې توکي لپاره د موجودي تعقیب فعال دی."
    ),
    "Ensure at least one confirmed purchase/sales invoice exists for this product.": (
        "ډاډه اوسئ چې د دې توکي لپاره لږترلږه یو تایید شوی پیرود/پلور فاکتور شته."
    ),
    "Ensure related invoices have a posted warehouse document with source type invoice.": (
        "ډاډه اوسئ اړوند فاکتورونه د فاکتور سرچینې ډول سره خپور شوی ګدام لاسوند لري."
    ),
    "Creating the order snapshots materials and outputs from the approved multi-level BOM.": (
        "د امر په جوړولو سره مواد او محصولات د تایید شوي څو کچیز BOM څخه ثبتېږي."
    ),
    "Cancel this order? Material reservation will be released. ": (
        "ایا دا امر لغوه کړئ؟ د موادو ریزرو بیا به خوشې شي. "
    ),
    "If materials were issued, void the warehouse notes first.": (
        "که مواد صادر شوي وي، لومړی ګدام یادښتونه لغوه کړئ."
    ),
    "This order produced less than planned. Enter a close reason to finalize.": (
        "دا امر له پلان څخه لږ تولید کړی. د بشپړولو لپاره د تړلو دلیل ولیکئ."
    ),
    "Business contact data could not be loaded. Check business settings before publishing to the supply network.": (
        "د سوداګرۍ اړیکې معلومات ونه بارېدل. د عرضه شبکې خپرولو مخکې سوداګري تنظیمات وګورئ."
    ),
    "To remove opening quantity, the product default warehouse or the warehouse stored on the opening balance is required": (
        "د پرانیستې مقدار لرې کولو لپاره د توکي ډیفالټ ګدام یا په پرانیستې بیلانس کې ثبت ګدام اړین دی"
    ),
    "product and cloneSourceProductId cannot both be set": "product او cloneSourceProductId دواړه نشي ټاکل کېدای",
    "Materials warehouse and finished-goods warehouse are required": "د موادو او تیار توکو ګدامونه اړین دي",
    "Allocated quantities must equal physical warehouse stock. The document date uses the business calendar.": (
        "ټاکل شوې مقدارونه باید د ګدام فزیکي موجودي سره برابر وي. د لاسوند نېټه د سوداګرۍ جنتري کاروي."
    ),
    "Stock for this attribute is kept separately in the warehouse. Maximum two attributes.": (
        "د دې ځانګړتیا موجودي په ګدام کې جلا ساتل کېږي. اعظمي دوه ځانګړتیاوې."
    ),
    "Enter multiple codes separated by commas (English or Persian comma). Used for quick product lookup on invoices and optional PDF labels.": (
        "څو کوډونه په کاما (انګلیسي یا فارسي) جلا ولیکئ. په فاکتورونو کې د ژرې توکي پیدا کولو او د PDF لیبل لپاره."
    ),
    "When enabled, catalog profile fields (summary, expert review, specifications, contact) are exposed via the public catalog API.": (
        "کله چې فعال وي، د کتلاګ پروفایل ساحې (لنډیز، مسلکي کتنه، مشخصات، اړیکه) د عامه کتلاګ API له لارې څرګندېږي."
    ),
    "For perishables only. Other products stay unchanged. Dates live on the lot and apply from carton to piece.": (
        "یوازې د خرابېدونکو توکو لپاره. نور توکي بدل نه کېږي. نېټې په لات کې دي او له کارتن څخه تر ټوټې پورې پلي کېږي."
    ),
    "If only manufacturing date is entered, expiry is suggested from this number": (
        "که یوازې د تولید نېټه ولیکل شي، د پای نېټه له دې شمیرې څخه وړاندیز کېږي"
    ),
    "1 main unit = factor x subunit; example: 1 carton = 20 items, factor 20": (
        "۱ اصلي واحد = ضریب × فرعي واحد؛ بېلګه: ۱ کارتن = ۲۰ عدد، ضریب ۲۰"
    ),
    "Supply sources for this product with contact and messenger details": (
        "د دې توکي عرضه سرچینې د اړیکو او پیغام رسونکو تفصیلاتو سره"
    ),
    "Warehouse view access is required to print unique-unit labels.": (
        "د یونیک واحد لیبل چاپولو لپاره د ګدام لید لاسرسی اړین دی."
    ),
    "Product price report — PDF and Excel (separate from the simple table export)": (
        "د توکي بیې راپور — PDF او اکسل (له ساده جدول صادرولو جلا)"
    ),
    "All rows matching the current filter (up to the load cap)": (
        "ټولې کرښې چې اوسنې فیلټر سره سمون لري (تر بار حد پورې)"
    ),
    "No published template for this type; the PDF uses the server default.": (
        "د دې ډول لپاره خپور شوې کينډۍ نشته؛ PDF د سرور ډیفالټ کاروي."
    ),
    "To record production operations cost: debit WIP / credit this account": (
        "د تولید عملیاتو لګښت ثبتولو لپاره: WIP پور / د دې حساب اعتبار"
    ),
    "Search and select a customer or supplier (optional)": "پیرودونکی یا عرضه کوونکی ولټوئ او وټاکئ (اختیاري)",
    "Inactive projects are hidden from lists": "غیرفعال پروژې په لیستونو کې نه ښکارېږي",
    "Are you sure you want to delete project “{p0}”?": "ایا ډاډه یاست چې پروژه «{p0}» حذف کړئ؟",
    "The entered code will be saved. Search to see full details.": (
        "داخل شوی کوډ به ثبت شي. بشپړ تفصیل لپاره لټون وکړئ."
    ),
    "prospective, review, approved, suspended, or ended": "prospective، review، approved، suspended یا ended",
    "small, standard, or enterprise": "small، standard یا enterprise",
    "rfq or tender": "rfq یا tender",
    "goods or service": "توکی یا خدمت",
    "order or invoice": "order یا invoice",
}

TERM_REPL: list[tuple[str, str]] = [
    ("Products/Services", "توکي/خدمات"),
    ("Products & services", "توکي او خدمات"),
    ("Product/service", "توکی/خدمت"),
    ("product/service", "توکی/خدمت"),
    ("Product Attributes", "د توکي ځانګړتیاوې"),
    ("Product bundles", "د توکي بنډلونه"),
    ("Production orders", "د تولید امرونه"),
    ("Product suppliers", "د توکي عرضه کوونکي"),
    ("Loading suppliers…", "عرضه کوونکي په بارولو کې…"),
    ("Loading code details...", "د کوډ تفصیل په بارولو کې..."),
    ("Product ID", "د توکي پېژندپاڼه"),
    ("Product name", "د توکي نوم"),
    ("Product photo", "د توکي انځور"),
    ("Product #{", "توکی #{"),
    ("Product ", "توکی "),
    ("Products ", "توکي "),
    ("products ", "توکي "),
    ("product ", "توکی "),
    ("Warehouse document", "ګدام لاسوند"),
    ("Warehouse stock", "ګدام موجودي"),
    ("Finished-goods warehouse", "د تیار توکو ګدام"),
    ("Materials warehouse", "د موادو ګدام"),
    ("Issue warehouse", "د صادرولو ګدام"),
    ("Warehouse", "ګدام"),
    ("warehouse", "ګدام"),
    ("Inventory", "موجودي"),
    ("inventory", "موجودي"),
    ("Stock", "موجودي"),
    ("stock", "موجودي"),
    ("Invoice", "فاکتور"),
    ("invoice", "فاکتور"),
    ("Purchase", "پیرود"),
    ("purchase", "پیرود"),
    ("Sales", "پلور"),
    ("sales", "پلور"),
    ("Sale", "پلور"),
    ("sale", "پلور"),
    ("Supplier", "عرضه کوونکی"),
    ("supplier", "عرضه کوونکی"),
    ("Suppliers", "عرضه کوونکي"),
    ("Order", "امر"),
    ("order", "امر"),
    ("Orders", "امرونه"),
    ("Budget", "بودیجه"),
    ("budget", "بودیجه"),
    ("Project", "پروژه"),
    ("project", "پروژه"),
    ("Projects", "پروژې"),
    ("Production", "تولید"),
    ("Procurement", "تدارکات"),
    ("Quantity", "مقدار"),
    ("Amount", "مبلغ"),
    ("amount", "مبلغ"),
    ("Price", "بیه"),
    ("price", "بیه"),
    ("Discount", "تخفیف"),
    ("Tax", "مالیه"),
    ("Delivery", "رسول"),
    ("Payment", "تادیه"),
    ("Quality", "کیفیت"),
    ("Category", "کټګورۍ"),
    ("Attribute", "ځانګړتیا"),
    ("Formula", "فورمول"),
    ("Contract", "قرارداد"),
    ("Contracts", "قراردادونه"),
    ("Dashboard", "ډشبورډ"),
    ("Attachments", "نښلنونه"),
    ("Attachments", "نښلن"),
    ("Activate", "فعالول"),
    ("Approve and commit", "تایید او ژمنه ثبتول"),
    ("Approve now", "اوس تایید کړئ"),
    ("Approve", "تایید"),
    ("Awaiting approval", "د تایید په تمه"),
    ("Back to the list", "لیست ته بېرته"),
    ("Cost centers", "د لګښت مرکزونه"),
    ("Cost center", "د لګښت مرکز"),
    ("Approval delegate", "د تایید استازی"),
    ("Approval path", "د تایید لاره"),
    ("Applied weight", "پلي شوی وزن"),
    ("Accepted quantity", "منل شوی مقدار"),
    ("Add document", "سند اضافه کول"),
    ("Add line", "کرښه اضافه کول"),
    ("Award reason", "د برجسته ټاکنې دلیل"),
    ("Award", "برنده ټاکل"),
    ("Available {", "شتون {"),
    ("Bid", "بیه وړاندیز"),
    ("Budget id", "د بودیجې پېژندپاڼه"),
    ("Budget line", "د بودیجې کرښه"),
    ("Budget required", "بودیجه اړینه ده"),
    ("Budget increase", "د بودیجې زیاتوالی"),
    ("Budget transfer", "د بودیجې لیږد"),
    ("Budget warnings", "د بودیجې خبرداری"),
    ("Cancel event", "پیښه لغوه کول"),
    ("Cancel open quantity", "خلاص مقدار لغوه کول"),
    ("Committee notes", "د کمیټې یادښتونه"),
    ("Core payment document id", "د اصلي تادیې لاسوند پېژندپاڼه"),
    ("Create need", "اړتیا جوړول"),
    ("Create order", "امر جوړول"),
    ("Direct purchase order", "مستقیم پیرود امر"),
    ("Direct order", "مستقیم امر"),
    ("Edit order", "امر سمون"),
    ("Edit purchase need", "د پیرود اړتیا سمون"),
    ("Edit settings", "تنظیمات سمون"),
    ("Estimated price", "اټکل شوې بیه"),
    ("Expiry date", "د پای نېټه"),
    ("File ids, comma separated", "د فایل پېژندپاڼې، په کاما جلا"),
    ("File id", "د فایل پېژندپاڼه"),
    ("Header discount", "د سرۍ تخفیف"),
    ("Line discount", "د کرښې تخفیف"),
    ("Line tax", "د کرښې مالیه"),
    ("Line description", "د کرښې تشریح"),
    ("Purchase need", "د پیرود اړتیا"),
    ("Purchase budget", "د پیرود بودیجه"),
    ("Reorder", "بیا امر"),
    ("Receipt", "رسید"),
    ("Receive", "ترلاسه کول"),
    ("Return to supplier", "عرضه کوونکي ته بیرته"),
    ("Return reason", "د بیرته راګرځېدلو دلیل"),
    ("Rejection reason", "د رد دلیل"),
    ("Resubmit", "بیا سپارل"),
    ("Record a bid", "بیه ثبتول"),
    ("Record minutes", "د جلسې یادښت ثبتول"),
    ("Request quotes", "بیې غوښتنه"),
    ("Search the loaded lists", "په بار شوي لیستونو کې لټون"),
    ("Send to supplier", "عرضه کوونکي ته لېږل"),
    ("Supplier link", "د عرضه کوونکي لینک"),
    ("Supplier profile", "د عرضه کوونکي پروفایل"),
    ("Supplier invoice", "د عرضه کوونکي فاکتور"),
    ("Supplier document", "د عرضه کوونکي لاسوند"),
    ("Supplier documents", "د عرضه کوونکي لاسوندونه"),
    ("Sourcing event", "د سرچینې پیښه"),
    ("Weighted comparison", "وزن لرونکی پرتله"),
    ("Weighted ranking", "وزن لرونکی درجه‌بندي"),
    ("General Information", "عمومي معلومات"),
    ("Commercial & Pricing", "سوداګری او بیه"),
    ("All categories", "ټولې کټګورۍ"),
    ("Subcategories", "فرعي کټګورۍ"),
    ("General barcodes", "عمومي بارکوډونه"),
    ("Physical products", "فزیکي توکي"),
    ("Split inventory", "جلا موجودي"),
    ("Add combination", "ترکیب اضافه کول"),
    ("Lot policy", "د لات تګلاره"),
    ("Track manufacturing and expiry dates", "د تولید او پای نېټې تعقیب"),
    ("Supply network catalog", "د عرضه شبکې کتلاګ"),
    ("Yes/No", "هو/نه"),
    ("Data type", "د معلوماتو ډول"),
    ("Type values", "د ډول ارزښتونه"),
    ("Add option", "اختیار اضافه کول"),
    ("Options:", "اختیارونه:"),
    ("Please enter a title", "مهرباني وکړئ سرلیک ولیکئ"),
    ("Error saving attribute", "د ځانګړتیا په ثبتولو تېروتنه"),
    ("Error deleting attribute", "د ځانګړتیا په حذف تېروتنه"),
    ("Attribute added", "ځانګړتیا اضافه شوه"),
    ("Attribute updated", "ځانګړتیا تازه شوه"),
    ("Attribute deleted", "ځانګړتیا حذف شوه"),
    ("No products available", "هیڅ توکی نشته",
    ),
    ("Please add a product first", "لومړی یو توکی اضافه کړئ"),
    ("Advanced selection (categories and add)", "پرمختللی ټاکل (کټګورۍ او اضافه کول)"),
    ("Add product/service", "توکی/خدمت اضافه کول"),
    ("Add supplier", "عرضه کوونکی اضافه کول"),
    ("No project", "هیڅ پروژه نشته"),
    ("Create project", "پروژه جوړول"),
    ("New project", "نوې پروژه"),
    ("Active projects only", "یوازې فعالې پروژې"),
    ("Project manager", "د پروژې مدیر"),
    ("Project name", "د پروژې نوم"),
    ("Project name *", "د پروژې نوم *"),
    ("Project code", "د پروژې کوډ"),
    ("Project created", "پروژه جوړه شوه"),
    ("Project updated", "پروژه تازه شوه"),
    ("Delete project", "پروژه حذف"),
    ("Document count", "د لاسوندونو شمېر"),
    ("Total debit", "ټول پور"),
    ("Total credit", "ټول اعتبار"),
    ("Bulk delete", "ډله‌ییز حذف"),
    ("Provider", "عرضه کوونکی"),
    ("Proforma", "مخکینۍ فاکتور"),
    ("Reload", "بیا بارول"),
    ("Reset", "بیا تنظیم"),
    ("Custom", "ځانګړی"),
    ("Day", "ورځ"),
    ("Week", "اونۍ"),
    ("Month", "میاشت"),
    ("Checklist:", "چک لیست:"),
    ("Party", "طرف"),
    ("unit", "واحد"),
    ("Done", "ترسره شو"),
    ("Later", "وروسته"),
    ("Mode", "حالت"),
    ("Kind", "ډول"),
    ("Freight", "لېږد لګښت"),
    ("Guarantee", "ګرانتي"),
    ("Score from 0 to 100", "نمره له ۰ څخه تر ۱۰۰"),
    ("1 to accept a price difference", "۱ د بیې توپیر منلو لپاره"),
    ("Token shown once", "نښه یو ځل ښکاره کېږي"),
    ("No data", "معلومات نشته"),
    ("successfully", "په بریالیتوب سره"),
    (" deleted", " حذف شو"),
    (" created", " جوړ شو"),
    (" updated", " تازه شو"),
    (" saved", " ثبت شو"),
    (" completed", " بشپړ شو"),
    ("Please enter", "مهرباني وکړئ ولیکئ"),
    ("Please add", "مهرباني وکړئ اضافه کړئ"),
    (" cannot be negative", " نشي کولی منفي وي"),
    (" must be a valid number", " باید معتبر عدد وي"),
    (" must be an integer", " باید بشپړ عدد وي"),
    (" must be greater than zero", " باید له صفر څخه لوی وي"),
    (" must be at least ", " باید لږترلږه "),
    (" cannot be more than 100%", " نشي کولی له ۱۰۰٪ څخه زیات وي"),
    (" characters", " حروف وي"),
    (" is required", " اړین دی"),
    (" are required", " اړین دي"),
    ("No ", "تر اوسه "),
    (" yet.", " نشته."),
    ("Add ", "اضافه کول "),
    ("Edit ", "سمون "),
    ("New ", "نوی "),
    ("Delete ", "حذف "),
    ("Select ", "ټاکل "),
    ("Error loading ", "د ... بارولو تېروتنه "),
    ("Error deleting ", "د ... حذف تېروتنه "),
    ("Error creating ", "د ... جوړولو تېروتنه "),
    ("Error updating ", "د ... تازه کولو تېروتنه "),
    ("Loading ", "په بارولو کې "),
    ("Search ", "لټون "),
    ("Save the product first", "لومړی توکی ثبت کړئ"),
    ("Save the item before", "لومړی توکی ثبت کړئ"),
    (" (optional)", " (اختیاري)"),
    (" (copy)", " (کاپي)"),
]

KEY_OVERRIDES: dict[str, str] = {
    "procAcceptedP0RejectedP1QCP2": "منل شوی {p0}، رد شوی {p1}، QC {p2}",
    "procAmountP0P1": "مبلغ {p0} — {p1}",
    "procAvailableP0": "شتون {p0}",
    "prodOrdOrderCompleted": "امر بشپړ شو",
    "productType": "توکی",
    "product": "توکی",
    "productsAndServices": "توکي/خدمات",
    "productsServicesTab": "توکي او خدمات",
}

PERSIAN_MARKERS = ("کنید", " می", " شد", " است", " اگر", " برای ", " را ", "های ", "نیست.", "هستند")


def translate_en(en: str) -> str:
    if en in PHRASE_EXACT:
        return PHRASE_EXACT[en]
    ps = en
    for src, dst in sorted(TERM_REPL, key=lambda x: len(x[0]), reverse=True):
        ps = ps.replace(src, dst)
    ps = apply_glossary(ps)
    return ps


def fix_persian_fragments(ps: str, en: str) -> str:
    if not any(m in ps for m in PERSIAN_MARKERS):
        return ps
    if en in PHRASE_EXACT:
        return PHRASE_EXACT[en]
    return translate_en(en)


def main() -> None:
    with open(SRC, encoding="utf-8") as f:
        src = json.load(f)

    keys = sorted(src.keys())
    out: dict[str, str] = {}
    for key in keys:
        en = src[key]["en"]
        if key in KEY_OVERRIDES:
            ps = KEY_OVERRIDES[key]
        else:
            ps = translate_en(en)
        ps = fix_persian_fragments(ps, en)
        out[key] = ps

    bad: list[str] = []
    for key in keys:
        en = src[key]["en"]
        if PH_RE.findall(en) != PH_RE.findall(out[key]):
            parts = re.split(r"(\{[^}]+\})", en)
            rebuilt: list[str] = []
            for part in parts:
                if PH_RE.fullmatch(part or ""):
                    rebuilt.append(part)
                elif part:
                    rebuilt.append(translate_en(part))
            candidate = "".join(rebuilt)
            if PH_RE.findall(en) == PH_RE.findall(candidate):
                out[key] = candidate
            else:
                bad.append(key)

    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pers = sum(1 for v in out.values() if any(m in v for m in PERSIAN_MARKERS))
    print(
        json.dumps(
            {
                "count": len(out),
                "placeholder_mismatches": bad,
                "placeholder_mismatch_count": len(bad),
                "persian_fragment_hits": pers,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()