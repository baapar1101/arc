# Hesabix Telephony Connector

عامل سبک برای اتصال **Issabel / Asterisk** به حسابیکس.

مخزن: [extraScripts/HesabixTelephonyConnector](https://source.hesabix.ir/hesabix/arc/src/branch/master/extraScripts/HesabixTelephonyConnector)

## نصب یک‌خطی (پیشنهادی)

روی سرور Issabel/Asterisk با root:

```bash
# اگر sudo دارید (مثلاً Ubuntu):
curl -fsSL https://source.hesabix.ir/hesabix/arc/raw/branch/master/extraScripts/HesabixTelephonyConnector/install.sh | sudo bash

# اگر sudo ندارید (مثلاً Debian یا Issabel با ورود root):
curl -fsSL https://source.hesabix.ir/hesabix/arc/raw/branch/master/extraScripts/HesabixTelephonyConnector/install.sh | bash
```

آدرس API پیش‌فرض `https://hsxn.hesabix.ir` است. برای تغییر از همان لحظهٔ نصب:

```bash
curl -fsSL https://source.hesabix.ir/hesabix/arc/raw/branch/master/extraScripts/HesabixTelephonyConnector/install.sh \
  | HESABIX_API_URL=https://my-api.example.com bash
```

اسکریپت:
1. توزیع را تشخیص می‌دهد (Debian/Ubuntu با apt، Issabel/CentOS/RHEL با yum یا dnf)
2. پیش‌نیازها را نصب می‌کند (`python3`, `rsync`, `curl`, `git`)
3. کانکتور را از مخزن حسابیکس می‌گیرد
4. دستور `hesabix-pbx` را در سیستم نصب می‌کند
5. ویزارد پیکربندی (API / توکن / AMI) را اجرا می‌کند — آدرس API قابل تغییر است
6. سرویس systemd را فعال می‌کند

قبل از نصب، در حسابیکس: افزونه را فعال کنید → مرکز تلفن بسازید → توکن را کپی کنید.

## دستورات روزمره

```bash
hesabix-pbx status      # وضعیت سرویس، سیستم‌عامل و پیکربندی
hesabix-pbx test        # تست AMI + اتصال به حسابیکس
hesabix-pbx update      # به‌روزرسانی از مخزن (+ تلاش برای نصب Softphone deps)
hesabix-pbx softphone-setup  # نصب خودکار Softphone Relay
hesabix-pbx restart     # ری‌استارت
hesabix-pbx stop
hesabix-pbx start
hesabix-pbx configure   # تغییر توکن / AMI / آدرس API
hesabix-pbx logs        # آخرین لاگ‌ها
hesabix-pbx follow      # لاگ زنده
hesabix-pbx uninstall   # حذف سرویس
hesabix-pbx help
```

## نیازمندی‌ها

- دسترسی root روی سرور تلفن (با یا بدون `sudo`)
- خروجی HTTPS از سرور تلفن به API حسابیکس (پورت ورودی لازم نیست)
- کاربر AMI روی Asterisk (اسکریپت در صورت تمایل می‌سازد)
- **Python ≥ 3.8** برای اجرای Connector (کد از `from __future__ import annotations` و typing مدرن استفاده می‌کند)

پیش‌نیازهای نرم‌افزاری در صورت نبود، هنگام `install`/`update` خودکار نصب می‌شوند.

### پایتون روی Issabel / Rocky / CentOS 8

روی این توزیع‌ها `python3` سیستم اغلب **3.6** است و سرویس با SyntaxError کرش می‌کند.
از نسخهٔ `1.3.1` اسکریپت `hesabix-pbx` خودش:

1. مفسر ≥3.8 را پیدا می‌کند (`python3.9` / `python3.8` / …)
2. در صورت نبود، بستهٔ `python39` (یا معادل) را با `dnf`/`yum`/`apt` نصب می‌کند
3. یونیت systemd را به همان مفسر اشاره می‌دهد (نه `/usr/bin/python3` سیستم)
4. مسیر را در `/opt/HesabixTelephonyConnector/.python-bin` ذخیره می‌کند

دستی (اگر لازم شد):

```bash
dnf install -y python39 python39-pip   # Rocky/Issabel 8
hesabix-pbx update
hesabix-pbx softphone-setup
```

### توزیع‌های پشتیبانی‌شده

| خانواده | نمونه‌ها | مدیر بسته |
|---------|----------|-----------|
| Debian | Debian، Ubuntu | `apt-get` |
| RHEL | CentOS، Rocky، Alma، Issabel | `yum` یا `dnf` |

## پیکربندی (ویزارد)

```bash
hesabix-pbx configure
```

از شما فقط می‌پرسد:
1. آدرس API (پیش‌فرض `https://hsxn.hesabix.ir`)
2. **کلید API** از حسابیکس: پروفایل ← کلیدهای API
3. انتخاب کسب‌وکار از لیست
4. انتخاب یا ایجاد مرکز تلفن (توکن Connector خودکار گرفته می‌شود)
5. تنظیمات AMI محلی

دیگر نیازی به وارد کردن دستی Business ID / PBX ID نیست.

مقدار پیش‌فرض `HESABIX_API_URL` برابر `https://hsxn.hesabix.ir` است.

## Softphone Media Relay

از نسخهٔ دارای Softphone، Connector علاوه بر AMI یک **تونل رسانه خروجی (WSS)** به حسابیکس و یک **AudioSocket محلی** (`127.0.0.1:9092`) دارد.

### نصب خودکار (پیشنهادی)

روی سرور PBX با root:

```bash
hesabix-pbx update
hesabix-pbx softphone-setup
```

`softphone-setup` این کارها را خودش انجام می‌دهد:
1. نصب `websocket-client` (pip)
2. افزودن کلیدهای Softphone به `.env` (`MEDIA_TUNNEL_ENABLED`, `AUDIOSOCKET_*`)
3. ری‌استارت سرویس
4. بررسی آمادگی

از نسخهٔ `1.3.0` به بعد، خودِ `hesabix-pbx update` هم تلاش می‌کند `websocket-client` را نصب کند.

### نصب دستی (در صورت نیاز)

```bash
pip3 install -r /opt/HesabixTelephonyConnector/requirements-softphone.txt
# یا:
pip3 install websocket-client
```

متغیرهای `.env`:

```bash
AUDIOSOCKET_HOST=127.0.0.1
AUDIOSOCKET_PORT=9092
MEDIA_TUNNEL_ENABLED=1
```

نمونه دیال‌پلن: `dialplan/hesabix-softphone-relay.conf.sample`

در حسابیکس: نگاشت کاربر↔داخلی را روی `endpoint_mode=relay` بگذارید، سپس از صفحه Softphone «آنلاین شدن» را بزنید.

**امنیت:** همچنان هیچ پورت ورودی روی PBX لازم نیست؛ فقط خروجی HTTPS/WSS به API حسابیکس.

### عیب‌یابی: `Handshake status 403 Forbidden`

اگر AMI و AudioSocket بالا می‌آیند ولی تونل رسانه با **403** قطع می‌شود:

1. روی خودِ PBX تست کنید (باید `101 Switching Protocols` ببینید، نه 403):

```bash
python3 - <<'PY'
from websocket import create_connection
url = "wss://hsxn.hesabix.ir/ws/telephony/connector/media"
ws = create_connection(url, timeout=10, suppress_origin=True)
print("OK", ws.connected)
ws.close()
PY
```

2. اگر همین تست روی PBX **403** است ولی از جای دیگر OK است → معمولاً **WAF آروان** IP عمومی سرور PBX را برای Upgrade وب‌سوکت مسدود کرده. IP را در پنل آروان whitelist کنید، یا تونل را به origin مستقیم بزنید:

```bash
# در /opt/HesabixTelephonyConnector/.env
HESABIX_MEDIA_WS_URL=wss://YOUR_ORIGIN_HOST/ws/telephony/connector/media
systemctl restart hesabix-telephony-connector
```

3. اگر تست OK است ولی سرویس هنوز 403 می‌دهد → `hesabix-pbx update` و ری‌استارت سرویس.


## بازیابی فرمان بعد از Restart

Connector قبل از ارسال فرمان Poll‌شده به AMI، شناسه و اثرانگشت آن را در SQLite ثبت می‌کند. مسیر پیش‌فرض وضعیت **`/var/lib/hesabix-telephony-connector`** است و با `HESABIX_COMMAND_STATE_DIR` قابل تغییر است. این مسیر باید روی دیسک محلی پایدار، خارج از پوشه نصب، متعلق به کاربر سرویس و با مجوز 0700 باشد. فایل‌ها با مجوز 0600 ساخته می‌شوند. از حذف، بازنشانی یا اجرای دو Connector روی یک PBX بدون هماهنگی خودداری کنید.

- نتیجه ثبت‌شده پس از قطعی ACK فقط مجدداً تأیید می‌شود؛ فرمان AMI تکرار نمی‌شود.
- اگر فرایند پس از ثبت claim و قبل از ثبت نتیجه متوقف شود، فرمان در وضعیت uncertain باقی می‌ماند. لاگ تعداد موارد نامشخص را در راه‌اندازی نشان می‌دهد؛ قبل از هر اقدام مجدد، وضعیت تماس/PBX و فرمان سرور بررسی شود.
- ACK قدیمی با dispatch_state=submitted_to_ami فقط ارسال محلی را نشان می‌دهد. نسخه جدید برای فرمان‌های Poll‌شده منتظر پاسخ دارای ActionID متناظر می‌ماند؛ Originate علاوه بر پاسخ پذیرش، به OriginateResponse نیاز دارد. نتیجه موفق با ami_confirmed و رد صریح فرمان تک‌عملیاتی با ami_rejected ثبت می‌شود. این نتایج اثبات کامل شدن تماس یا سلامت رسانه نیستند. پاسخ ناقص یا متفاوت در فرمان چندعملیاتی، قطع اتصال و پایان مهلت ۱۸۰ ثانیه، در وضعیت uncertain باقی می‌مانند. فرمان‌های مستقیم تونل رسانه خارج از این Journal هستند.
- Journal فقط شناسه، اثرانگشت، وضعیت و نتیجه دسته‌بندی‌شده ذخیره می‌کند. پیام کامل فرمان، توکن و صوت در Journal ذخیره نمی‌شوند.

تغییر API URL، Business ID یا PBX ID دامنه Journal را تغییر می‌دهد. هنگام انتقال یا بازگردانی Connector، دامنه و فایل وضعیت را حفظ کنید. حذف یا بازگرداندن نسخه قدیمی Journal ممکن است حفاظت از ارسال تکراری را از بین ببرد. این سازوکار روی یک میزبان محلی معتبر است؛ از چند میزبان یا نصب با فایل وضعیت جداگانه جلوگیری نمی‌کند.


### آزمایش بازیابی هویت Bridge (غیرفعال به‌صورت پیش‌فرض)

در محیط ایزوله، `ARC_BRIDGE_JOURNAL_ENABLED=1` ثبت پایدار شناسه Session، AudioSocket، Call و Bridge را در همان SQLite فعال می‌کند. هیچ کانال AMI یا فریم صوتی از روی Journal بازسازی نمی‌شود. Bridgeهای prepared/active پس از Restart و موارد قطع رسانه یا درخواست Hangup با نتیجه نامشخص به uncertain منتقل می‌شوند؛ شناسه قدیمی قابل احیا نیست. Session حل‌نشده برای Bridge جدید نیز مسدود می‌شود؛ تطبیق و تعیین تکلیف اپراتوری باید قبل از ادامه انجام شود. ابزار تعیین تکلیف، تطبیق وضعیت واقعی PBX و بازیابی خودکار رسانه هنوز پیاده‌سازی نشده‌اند. این گزینه را در محیط مشتری فعال نکنید. AudioSocket دیگر اجازه نمی‌دهد اتصال دوم با UUID تکراری، اتصال موجود را جایگزین یا پاک کند. تست‌ها از Socket محلی و شناسه‌های مصنوعی استفاده می‌کنند.


### گزارش تطبیق وضعیت PBX (فقط‌خواندنی)

پس از تکمیل تست‌ها و در محیط آزمایشی دارای Bridge Journal، روی همان میزبان PBX و با کاربر مالک Journal اجرا کنید:

```bash
python3 /opt/HesabixTelephonyConnector/app/pbx_reconciliation.py
```

این ابزار از پیکربندی موجود استفاده می‌کند، SQLite را فقط‌خواندنی باز می‌کند و روی اتصال مستقل AMI محلی، Login و Status را می‌فرستد. فهرست باید ActionID یکسان و StatusComplete با تعداد Items منطبق داشته باشد. فقط HSX_UUID و HSX_SID برای تطبیق استفاده می‌شوند؛ شماره تماس و متن خام AMI در خروجی درج نمی‌شوند.

نتیجه ممکن است matching_channels_observed (هویت کامل مشاهده شد)، identity_conflict_or_partial (تعارض یا هویت ناقص)، یا no_matching_channel_observed (هویت مشاهده نشد) باشد. هیچ‌کدام وضعیت uncertain را تغییر نمی‌دهند. Snapshot لحظه‌ای است و ممکن است متغیرهای کانال به‌ویژه در تماس‌های ورودی کامل نباشند. نبود تطبیق، اثبات پایان تماس نیست. عملیات Hangup، Originate، Setvar، بازسازی رسانه و رفع قرنطینه خودکار انجام نمی‌شوند. ابزار تنها اتصال loopback را می‌پذیرد. مهلت کل خواندن AMI ۱۵ ثانیه است. دسترسی و رفتار نسخه واقعی Asterisk هنوز باید در PBX آزمایشی تأیید شود.


### بررسی کانال‌های مرتبط (Linkedid)

گزارش فقط‌خواندنی PBX اکنون Uniqueid و Linkedid هر کانال را نیز هنگام دریافت Status بررسی می‌کند. فقط تطبیق دقیق HSX_UUID و HSX_SID مبنای شناسایی گروه است. کانال‌های بدون متغیر HSX که Linkedid مشترک دارند در شمار کانال‌های مرتبط لحاظ می‌شوند؛ این ارتباط مجوز قطع یا کنترل آن‌ها نیست.

فیلد group_observation یکی از related_live_legs_observed، group_identity_conflict، channel_identity_incomplete یا group_not_observed است. گزارش تعداد کانال‌های مرتبط و گروه‌ها را بدون انتشار Uniqueid/Linkedid خام نشان می‌دهد. نبود کانال، حتی در Snapshot کامل، اثبات پایان تمام تماس نیست. هنگام انتقال تماس ممکن است Linkedid تغییر کند و فیلتر رویدادهای AMI یا نسخه PBX شواهد را ناقص کند. pbx_termination_verified همچنان false باقی می‌ماند؛ رفع قرنطینه و پایان خودکار تماس فعال نشده‌اند. برای تأیید نهایی باید آزمون واقعی PBX شامل تماس چندکاناله، انتقال، قطع تک‌کانال، Restart و رویدادهای ناقص انجام شود.


### سازگاری آزمایشی Multiplex V3

ماژول مستقل app/media_multiplex.py برای آزمایش Codec و چرخه عضویت Session اضافه شده است. AMX2 شامل ۴ بایت Magic، ۱۶ بایت Session UUID، ۱۶ بایت نسل مجوز Bridge و PCM زوج غیرخالی تا ۴۰۹۶ بایت است. HSXM قدیمی شناسه نسل ندارد؛ تبدیل آن تنها با LocalMember از قبل معتبر و همان شیء اتصال AudioSocket مجاز است. نسل مجوز با UUID فیزیکی AudioSocket یکسان فرض نمی‌شود. فریم با طول، نوع، پرچم یا جهت نامعتبر رد می‌شود.

MultiplexSessionAdapter صرفاً ماشین حالت تک‌نخی است. میزبان مورد اعتماد باید اعضای اولیه و deadline محافظه‌کارانه محلی (حداکثر ۶۰ ثانیه)، اتصال دقیق و Ticketهای یک‌بارمصرف را فراهم کند. ready باید دقیقاً با اعضای مورد انتظار منطبق باشد. افزودن/تمدید/حذف فقط پس از پاسخ مطابق اعمال می‌شود؛ حذف در انتظار پاسخ بلافاصله رسانه همان عضو را متوقف می‌کند. timeout سه‌ثانیه‌ای handshake یا فرمان، پاسخ متناقض و ابهام در نتیجه به بسته شدن ماشین حالت می‌انجامد. میزبان باید check_deadline را حتی هنگام بیکاری فراخوانی کند، در قطع ارتباط disconnect را اجرا کند، عملیات شبکه و callbackها را سریال کند، و پیش از نوشتن PCM مالکیت همان اتصال فیزیکی را دوباره بررسی کند. خروجی to_audio یا to_hsxm صرفاً عضو و داده تأییدشده محلی است، نه مجوز قطعی عملیات PBX. بازپخش فرمان یا استفاده مجدد از Adapter مجاز نیست.

ماژول به main.py، MediaTunnelClient، سرور AudioSocket عملیاتی یا AMI متصل نشده است. آزمون socketpair از فریم‌های مصنوعی و توابع واقعی AudioSocket استفاده می‌کند؛ آزمون مشترک Backend از Redis TLS آزمایشی و ASGI درون‌پردازه‌ای استفاده می‌کند. ارتباط واقعی WSS، هماهنگ‌کننده صدور Ticket و اتصال هم‌زمان legacy/dynamic، مالکیت Thread و I/O و حذف خودکار نسل‌های منقضی‌شده در محیط عملیاتی هنوز نیازمند آزمون و طراحی هستند. هیچ تماس یا دستور قطع PBX اجرا نمی‌شود.


### Transport شبکه‌ای آزمایشی Multiplex V3

ماژول media_multiplex_transport.py مسیر WSS مستقل تک‌نسلی را برای Adapter اضافه می‌کند. تنها endpoint آزمایشی wss://127.0.0.1:<port>/media/multiplex مجاز است؛ اعتبارسنجی CA و hostname اجباری، TLS حداقل 1.2 و compression غیرفعال است. وابستگی آزمایشی websockets==13.1 با Python 3.8 و 3.12 در CI بررسی می‌شود. سقف پیام 4132 بایت، صف دریافت کتابخانه 8 پیام، صف خروجی محلی 32 فریم، حداکثر عمر فریم صف 100ms و حداکثر ارسال چهار فریم در هر گردش است. offer_pcm و offer_update صرفاً پذیرش محلی را گزارش می‌کنند، نه تحویل قطعی. برای تغییر عضویت تنها یک فرمان در انتظار پاسخ پذیرفته می‌شود؛ پاسخ revocation نامرتبط تایید فرمان محسوب نمی‌شود.

Transport و تمام callbackهای آن در یک event loop مالک اجرا می‌شوند. میزبان باید مالکیت فعلی اتصال فیزیکی AudioSocket را از طریق is_audio_current بررسی و callback خروجی on_pcm را بدون انسداد اجرا کند. اتصال Threadهای AudioSocket به event loop باید جداگانه با صف محدود و اعتبارسنجی مجدد پیش از نوشتن پیاده‌سازی شود. این ماژول هیچ اتصال فیزیکی یا AMI را مالک نیست. خطا، انقضای پاسخ یا قطع WSS نسل را نامعتبر و صف را پاک می‌کند؛ اتصال مجدد یا replay خودکار وجود ندارد. پس از بسته شدن، run دوباره ممنوع است؛ میزبان باید Ticket و Adapter جدید تهیه کند. خطاهای شبکه به فراخواننده منتقل می‌شوند. هیچ توکن یا PCM در گزارش نوشته نمی‌شود.

CI سمت Connector از سرور WSS محلی و گواهی مصنوعی برای round-trip و عدم restart استفاده می‌کند. تست یکپارچه Backend، سرور Uvicorn واقعی با TLS، Redis TLS اختصاصی و خود Transport را به هم متصل می‌کند؛ رد CA نامعتبر، اضافه/حذف عضو، جایگزینی هویت اتصال محلی و ابطال Fence بررسی می‌شوند. این آزمایش هنوز شامل تماس واقعی، شبکه WAN، مدیریت Threadهای AudioSocket یا صدور مجوز عملیاتی نیست. main.py، مسیر legacy، Docker و Production تغییر نکرده‌اند. وابستگی WSS تنها در CI آزمایشی نصب می‌شود.

### ARC isolated Multiplex V3 rehearsal (experimental)

Default `ARC_MULTIPLEX_REHEARSAL=0` preserves the original connector.
Setting it to `1` selects a **separate one-shot rehearsal** in main.py before
AMI/API initialization. It does not run CTI, legacy media, or business commands.
Do not enable it in the production systemd service. No automatic fallback,
reconnect, ticket minting, or dynamic membership is provided by this entrypoint.

A trusted local launcher supplies one JSON line on a private stdin pipe (never
command-line arguments, environment, logs, or checked-in files):

- `url`: verified `wss://127.0.0.1:<port>/media/multiplex` endpoint.
- `ca_file`: absolute path to the trusted local gateway CA certificate.
- `audio_port`: dedicated loopback TCP listener port (not the live legacy port).
- `bundle_token`: fresh single-use gateway bundle ticket.
- `members`: 1–4 objects, each containing canonical UUIDs `session_id`,
  `generation`, `audio_uuid` and integer `ttl_seconds` (1–60, not beyond
  independently granted authority). The launcher is responsible for the grant
  and coordinating local AudioSocket peers. UUIDs alone are not credentials.

The runtime admits each listed UUID at most once and binds its exact physical
socket. All peers must arrive within three seconds of listener startup. The
local deadline starts when the plan is parsed, not when WSS becomes ready.
Any physical disconnect, expiration, WSS termination, or ambiguous setup
ends the entire rehearsal; a new run needs independently issued fresh grants.
The listener is loopback-only; run on an isolated trusted host. No real Asterisk
or remote gateway deployment is implied by the disposable CI test.

For automatic ticket acquisition in an explicitly configured private rehearsal,
set the plan's `bundle_token` to JSON null and supply the existing connector
credential via `HESABIX_CONNECTOR_TOKEN`. After exact AudioSocket binding the
runtime makes one verified HTTPS POST to /media/bundle-ticket on the same
loopback endpoint; no redirect, proxy, or retry. A trusted backend host must
explicitly mount the isolated issuer route and supply the live credential-bound
runtime with TunnelBundleStore. The existing business API and rehearsal app do
not mount this route automatically. The plan must still supply authorized
member identities and local deadlines; no automatic discovery is implemented.

The backend provides an explicit `build_private_multiplex_app(runtime)` factory
in `gateway_private_app.py`: HTTPS issuer, WSS Multiplex V3 and private client
rehearsal endpoint share a single credential-bound runtime and Redis store.
Run only on 127.0.0.1 with a verified TLS certificate and proxy headers disabled;
no production mount or automatic host provisioning. The ordinary rehearsal
factory remains unchanged. The runtime tracks multiplex sockets for shutdown.

For automatic session discovery, the private stdin plan can instead specify
`"members": null, "bundle_token": null, "discovery": {"business_id": 1, "pbx_id": 1}`
along with the usual URL, CA and audio port. The connector makes one verified
HTTPS POST to /media/session-discovery before starting its audio listener.
The gateway returns only existing credential-bound authorized generations in
that exact business/PBX; no ticket, call metadata, or new bridge is created.
Deadlines are capped by both local lifecycle and Redis fence TTLs and reduced
by elapsed request time. The bundle issuer independently rechecks all grants
once exact physical sockets are bound. Empty or ambiguous discovery fails
closed; no polling, automatic call creation, or legacy fallback is enabled.

Discovery-mode execution now detaches individual disconnected, expired or
revoked members from the existing Multiplex V3 tunnel. Local forwarding stops
immediately; removal controls are serialized and never replayed. Other current
members continue until the final member ends or a control outcome becomes
ambiguous. The old explicit-member rehearsal retains its original all-or-nothing
behavior by default. No dynamic member admission or automatic renewal ticket
acquisition is enabled yet.

Private dynamic gateways now include a random `tunnel_id` in the V3 ready
message. The verified HTTPS POST /media/update-ticket accepts that identifier,
add/renew action and exact session/generation/audio UUIDs. The gateway resolves
its own live binding and checks current credential and fence; Redis binds the
single-use ticket to the exact lease owner. No raw Redis owner leaves the server.
The response includes a conservative ttl_ms. The Connector client exposes
acquire_update(), but automatic scheduling of renew/add is not yet enabled.
Old V3 ready messages remain accepted for existing tests; they provide no
identifier for HTTPS updates. No public routes or production mount.

Discovery-mode runtime now requests a fresh lease/action-bound renewal ticket
when an active local member has at most five seconds left. Old audio remains
eligible until the exact acknowledgement; the replacement is committed only
on the same current socket before the old deadline. Failed or denied issuance
retires that member without retry. An ambiguous WSS acknowledgement closes
the tunnel. The initial 64-control budget remains unchanged; this is not an
unlimited-duration production call implementation. Client-side media grants
still have their independent lifecycle, and automatic member addition is not
enabled yet.

Discovery mode polls authorized members while the tunnel is active (at most
once per second when capacity and control availability permit). Each new UUID
gets one admission window of at most five seconds. Exact local socket evidence
is required before a fresh action-bound add ticket is acquired; WSS ACK controls
remote eligibility. Spent UUIDs cannot be readmitted; the lifetime cap is 68
UUIDs and four simultaneous members. Backend IntegratedMediaRuntime.register_host
is a trusted in-process enrollment method, limited to four distinct hosts over
the runtime lifetime; no public bridge-creation or AMI integration is provided.
Read-only discovery failures do not extend existing authorization. A rejected
addition is not retried. Legacy and manual plans remain unchanged.

Private AMI integration candidate: backend gateway_ami_observer.py provides a
single-use loopback AMI reader with Login as its only outbound AMI action and
an in-process PreparedBridge registry. A trusted launcher must supply the
credential-bound host, independently current MediaHub capture, and exact AMI
ActionID/Uniqueid. OriginateResponse success is additional evidence, not an
authorization grant. Exact Hangup or AMI disconnect revokes the enrolled
handles without sending PBX commands. No Linkedid/channel-name fallback,
reconnect, production mount, or live PBX credential provisioning is enabled.
This is not yet wired to main.py command dispatch or actual Asterisk; CI uses
a disposable AMI-protocol TCP peer, Redis TLS and synthetic capture objects.

Opt-in AMI dispatcher evidence: a trusted local launcher may pass a connected
AF_UNIX SOCK_SEQPACKET socketpair descriptor via ARC_AMI_EVIDENCE_FD, with
ARC_BRIDGE_JOURNAL_ENABLED=1. The actual Connector main loop sends confirmed
single-Originate identities only after durable ami_confirmed command outcome,
exact wire ActionID and Uniqueid, current journal mapping and physical audio
connection. It waits at most five seconds for local media readiness. Hangup
is matched by Uniqueid only; disconnect closes the relay. The backend
run_dispatch_evidence(observer,sock,resolve_host) requires a separately trusted
credential-bound host resolver, independently matches the full capture, and
revokes enrolled members on EOF. No raw credentials cross this pipe. A full
queue or send failure closes the relay; no replay. Redirect/Setvar inbound
paths remain unsupported by this evidence mode. The trusted launcher's
credential resolver and actual PBX/Multiplex co-location are still required;
no service starts this receiver or passes an FD by default. Legacy command
execution and media remain unchanged with the opt-in disabled.

Trusted launcher rehearsal: gateway_private_launcher.run_private_launcher owns
one loopback TLS server and one Connector subprocess (explicit environment,
no inherited parent environment), creates the private UNIX evidence socketpair,
and stops/revokes the runtime on child, relay or gateway failure. Explicit stop
terminates the child with a three-second grace period, then kills and reaps it.
IntegratedMediaRuntime(..., allow_empty=True) permits private startup with no
initial bridges. CredentialHostRegistry accepts independently authenticated
ClientCredential/ConnectorCredential snapshots and a current MediaHub capture,
consumes them once, and constructs a credential-bound lifecycle host. It does
not authenticate requests or acquire credentials from dispatcher evidence.
The caller still must supply live authenticated capture provisioning, direct
PostgreSQL LISTEN and Redis clients, certificates and a trusted entrypoint.
The normal Connector child uses legacy media; co-locating Multiplex audio and
command execution in the same real PBX path remains a separate integration
gate. No default service or Vercel production deployment is changed.

Live credential provisioning candidate: an explicitly attached
CredentialHostRegistry on the exact MediaHub lets the existing authenticated
Softphone/Connector WS handlers capture hash-only handshake snapshots. No
call must exist at authentication time. On dispatcher evidence, resolve()
requires the current exact client and tunnel link objects, scope and active
bridge capture, then constructs a one-use CredentialBoundLifecycle. Fresh DB
validation still gates activation; socket replacement cannot inherit a prior
snapshot. The registry is bounded to four client links, one PBX, and four
lifetime bridge enrollments. Close it explicitly when the trusted host stops.
No production code attaches the registry by default; the trusted co-located
host must attach it before authentication and pass registry.resolve to the
launcher. Separate real-PBX and unified Multiplex audio integration remain.

Unified connector audio candidate (explicit opt-in): ARC_UNIFIED_MULTIPLEX=1,
ARC_UNIFIED_MULTIPLEX_URL=wss://127.0.0.1:<port>/media/multiplex and
ARC_UNIFIED_MULTIPLEX_CA=<absolute CA path>, with the existing bridge journal,
inherited evidence FD and enabled verified legacy control tunnel. One exact
AudioSocket listener handles command-reserved provisional sockets. A pending
socket is muted until current discovery and a consumed Multiplex ticket; no
legacy PCM is read or written in this mode, and no fallback/reconnect occurs.
Maximum four lifetime command identities, 60-second provisional deadline.
The original control path still sends bridge.active/failed and agent events.
The trusted host must independently provision the gateway client media role;
the normal Softphone client route is not yet switched to distributed PCM.
This is a private integration candidate, not a production service setting.

Distributed Softphone routing candidate: construct IntegratedMediaRuntime with
explicit distributed_client_scope=(business_id,pbx_id) on its exact MediaHub.
The single in-process router binds a client lease only from a current enrolled
lifecycle host and exact authenticated capture. Existing Softphone WebSocket
PCM framing is preserved, including HSXM direction 2 replies. Client frames
must arrive from the exact socket; legacy connector PCM is dropped in this
scope in both directions. Redis fence and lease checks guard each publish and
delivery; no separate client ticket or second socket is needed. The scope is
sticky for the hub lifetime, including after Runtime shutdown, so failure
cannot enable Legacy PCM. No automatic rebind. Other PBXs keep their legacy
behavior. The trusted launcher must explicitly opt in; no live mount or
production deployment is changed. CI uses a synthetic client socket and real
TLS Redis, WSS and TCP AudioSocket, not a running Flutter/Asterisk pair.

Unified inbound redirect candidate: with the private evidence relay enabled,
softphone_bridge_in requires a recent exact HesabixInboundSoftphone UserEvent
(Uniqueid + Channel), one-use command claim, both journal-confirmed Setvar and
Redirect responses, the updated relay dialplan's HesabixInboundMediaReady
UserEvent (same Uniqueid, Channel and AudioUUID), and current physical audio.
No Linkedid fallback or channel-less Originate fallback in this opt-in path.
The relay retains at most four spent inbound legs and 128 provisional ringing
observations with 60-second expiry. Hangup or channel rename invalidates the
observed leg. Existing backend call/user/PBX authorization remains required;
legacy deployments without evidence relay keep their previous dispatch path.
The sample dialplan change must be reviewed and installed on a real PBX before
this feature can be exercised there. No production dialplan is modified.

Independent client lease recovery candidate: the explicitly enabled distributed
client router permits at most three admission attempts per bridge fence
(initial attempt plus two recovery attempts), with 250/500ms backoff on
confirmed contention. Each recovery revalidates fresh credentials under the
lifecycle lock, exact authenticated WebSocket/capture and current Redis fence,
then claims a new client lease with SET NX and a fresh owner. A confirmed
opted-in client lease loss is isolated by renew_all; standard/tunnel lease loss,
Redis I/O failure, revoked bridge, socket replacement or uncertain WebSocket
write remain fail-closed. No old lease or media ticket is replayed; no PBX
command is executed. This does not recover a disconnected physical AudioSocket
or entire Multiplex tunnel; those need new trusted enrollment. CI exercises
real disposable TLS Redis and two independent in-process client sockets.

Long-duration synthetic soak: the Redis TLS CI runs the existing unified
AudioSocket/Multiplex/Softphone path for 35 seconds by default at 10 PCM
frames per second per direction (320-byte payloads). The workflow_dispatch
soak_seconds input supports 35–300 seconds on a disposable loopback Redis
instance only. It requires at least two confirmed tunnel renewals, >=95%
delivery per direction, p95 <=500ms, no duplicate/foreign/out-of-order frames,
unchanged bridge/tunnel/client lease/physical AudioSocket identities, bounded
supervisor queue and cleanup of leases, fence and socket thread. The uploaded
media-runtime-soak artifact includes ARC_MEDIA_SOAK JSON with measured loss,
p95/max latency, renewals, sampled queue maximum, task counts and process peak
RSS delta (diagnostic only, not a proof of no memory leaks). Synthetic low-rate
measurements are not PBX production capacity or real 50fps audio guarantees.
The existing 64-control-attempt lifetime limit per tunnel is unchanged; a
single-call five-minute run is within the nominal renewal budget, but multi-hour
calls or four simultaneous long calls require a separately tested rollover
policy. No automatic tunnel restart or production deployment is introduced.

Long-duration renewal policy supersedes the earlier combined 64-control cap:
server and Connector both enforce 64 lifetime membership attempts (add/remove)
per tunnel, and an eight-control burst with eight controls/second sustained
monotonic token-bucket rate for all controls. A renew attempt spends rate
credit, not a lifetime membership slot. Denied server controls count too;
rate or membership budget violation closes the server tunnel. Renewal still
requires a fresh one-use Redis ticket bound to the current tunnel lease,
identical live session/fence and strictly later deadline, with no revival of
expired or retired authority. Memory for retired identities remains bounded
by initial members plus successful adds. No wire format change, no increased
active-member limit and no reconnect on ambiguous acknowledgements.
Integration CI exercises 70 additional paced renewals with the actual
Connector adapter and real disposable TLS Redis, replay denial and successful
removal afterwards. This validates the former control cap boundary, not hours
of real PBX traffic. Deploy both ends together for the new policy.

Same-PBX synthetic load gate: tests/test_arc_gateway_same_pbx.py uses four
provisional real TCP AudioSockets, one actual UnifiedAudioRuntime, one TLS WSS
tunnel, real disposable TLS Redis and the distributed Softphone router with
synthetic authenticated client links and DB validator. A test-only startup
barrier ensures a four-member initial bundle (dynamic joins remain separately
tested). Stages: 2s at 15fps/direction, 12s at 50fps/direction (400 total fps),
then selective fence revocation and 3s at 50fps/direction for the surviving
three calls. Per-stream sequence/identity checks reject any foreign, duplicate
or out-of-order PCM. Preliminary performance gate: at least 95% delivery and
p95 <=250ms per stream, unchanged physical socket and owner identities, no
legacy PCM and all leases/fences released. ARC_SAME_PBX JSON is uploaded as
media-same-pbx-benchmark. These thresholds are engineering targets, not
observed results until CI completes. This is not a real Asterisk or WAN test.

Extended qualification gate: for the backend-migration PR the Redis workflow
now selects a 300-second single-call soak (10fps/direction, 6,000 offered
frames) by default; a manual workflow_dispatch may still choose 35–300s.
This deliberately increases the PR CI runtime within the existing 12-minute
job timeout. In addition to aggregate measurements, ARC_MEDIA_SOAK_WINDOWS
reports independent 30-second delivery/latency windows, and ARC_MEDIA_SOAK
reports the maximum observed interval between renewal observations. Each
window must satisfy >=95% delivery and p95 <=500ms. A 300s run requires at
least 19 confirmed renewals and no renewal observation gap above 16s. These
are test gates, not measurements until the extended workflow completes.
Baseline measured at commit 950066cb (GitHub Actions run 46904633934): four
same-PBX calls, 400fps total for 12 seconds, 4800/4800 frames delivered; worst
stream p95 22.555ms, maximum 49.561ms, sampled gateway queue peak 5. Including
warm-up and selective revocation stages, 5940/5940 frames delivered. Synthetic
loopback results only; no production capacity or multi-hour call guarantee.

Physical AudioSocket loss policy: the sample dialplan ends the call after
AudioSocket returns; reconnecting the old UUID or repeating Originate/Redirect
cannot recover the original call. In unified mode exact registered socket
loss sends serialized nonblocking private evidence (type detached) before
legacy signaling and journal cleanup, independently of AMI polling. The
receiver revokes only the matching enrolled fence, not PBX call status. Old
UUID and AMI Uniqueid cannot be reauthorized in this generation. Bounded
UUID tombstones cover loss before confirmation; dispatcher sweep rechecks
active physical identity as a backstop. Same-PBX CI now closes one of four
TCP sockets without AMI Hangup/manual revocation, rejects old-UUID replay,
and measures three survivors. Actual Asterisk and fresh-call recovery remain
separate; no automatic redial, same-call resurrection or production change.

Real Asterisk loopback rehearsal: the new ARC real Asterisk loopback integration
workflow builds an Ubuntu 24.04 Asterisk package container, then runs it as
an unprivileged user with Docker --network none, no SIP/trunk configuration or
production credentials. It uses the repository's relay dialplan, real Local
channels and Echo application, real AMI Originate/Setvar/Redirect acknowledgments,
CommandJournal, DispatchEvidenceSink and exact TCP AudioSocket callbacks. The
scenario checks two concurrent local calls, bidirectional echo, independent
physical disconnect and rejection of the old UUID. This is a component-level
real PBX qualification, not yet the full Unified/Redis/Flutter integration
against Asterisk. No customer's PBX is touched. ARC_REAL_ASTERISK is emitted
only after assertions succeed; the Actions artifact contains the run log.

Asterisk CI build correction: Ubuntu noble installs module libraries under its
architecture-specific lib directory. The Docker build now locates app_audiosocket
using dpkg-query, checks res_audiosocket in the same directory and records the
path for the private asterisk.conf. The runner checks every required module,
actual CLI readiness and the configured relay application before making calls.
The local Echo harness emits paced synthetic silence to avoid idle-timeout
artifacts between calls, enforces one-use admission from the first connection,
and verifies physical-detach evidence without pumping queued AMI Hangup events.
This is still a real-PBX component test; full Redis/WSS end-to-end validation
must not be reported as passing until separately executed.

Asterisk CI Dockerfile parse correction: the previous text replacement inserted
a duplicate Dockerfile suffix into the module-search expression. The image is
now described by a short complete Dockerfile; package installation and module
inventory validation live in a separate install.sh. CI checks both shell
scripts and the Python test syntax before Docker build, and preserves build
and runtime logs even when either stage fails. The image still runs without
external networking, with all capabilities dropped and no production secrets.

Asterisk core startup correction (after successful image build with Asterisk
20.6.0): the disposable configuration incorrectly used /var/lib/asterisk as
astdatadir, whereas Ubuntu packages core-en_US.xml under /usr/share/asterisk.
The installer now derives the data root from the actual installed core XML
inventory and requires a nonempty file. Runtime checks readability as the
asterisk user; astvarlibdir, astcachedir, astdbdir and astkeydir stay private
and writable in the temporary workspace. A test-only EID is configured for
the network-none container and Stasis receives an explicit bounded threadpool
configuration. No core subsystem is disabled. Successful startup and real call
execution still require the new CI result; no production PBX modifications.

Real-PBX distributed E2E candidate: component test passed on Asterisk 20.6.0
(commit c9f1fc55, Actions run 46972396719). CI retains that test, then builds
a separate image from the same local PBX image with backend source/tests and
isolated Python dependencies and disposable TLS Redis. Both run with Docker
--network none and no host mounts. E2E uses actual journaled outbound AMI
Originate and inbound Setvar/Redirect, the private evidence relay and observer,
UnifiedAudioRuntime, authenticated discovery/tickets, WSS Multiplex and the
distributed client router. It checks exact real Echo PCM through the entire
media path, dynamic second-call admission on the same tunnel, physical socket
loss, survivor audio and fence/lease cleanup. DB validation and Softphone
socket are test doubles; no real login/UI or WAN/production capacity claim.
ARC_REAL_ASTERISK_E2E metrics are emitted only after assertions pass.

Persistent edge preparation: real Asterisk distributed E2E passed at commit
41e31d59 (Actions 46973053186), including dynamic second member and selective
physical detach. The private launcher now supports an explicitly supplied
CredentialHostRegistry, matching runtime client scope, and verified CA file.
It attaches the registry within ASGI lifespan, uses existing real Softphone
and Connector authentication handlers on the same global MediaHub, denies
out-of-scope authentication while the private registry is attached, excludes
the synthetic /media/rehearsal route, and derives the child unified WSS/control
URLs from the actual bound loopback TLS port. No external/public mount is
added. The launcher validates cert/key before startup and preserves the child
FD until spawn settles on cancellation. This is opt-in code, not a runnable
production service yet: the real DB-backed route integration, bounded evidence
join, trusted direct LISTEN/Redis configuration, ingress, worker lifecycle and
operator runbook need additional validation. No deployed services changed.

Scoped credential/evidence synchronization: private launcher enables a one-second,
20ms-poll join only for existing exact client and connector socket owners. The
first confirmation consumes its action, unique ID and call/audio identity even
if it expires. No new credentials are created; active bridge capture and fresh
DB authorization remain mandatory. A matching ended/detached packet cancels a
pending join, socket replacement invalidates it, EOF revokes active handles.
Four lifetime evidence identities remain the explicit qualification bound.
PostgreSQL combined CI adds real Softphone/Connector ASGI handlers with real
synthetic DB rows and Redis, wrong credentials, delayed bridge.active,
revocation and replay checks. Licensing and physical ASGI peers remain test
substitutes; this is not a live production authentication rollout.

Private edge staging package: docker/media-edge contains the non-root image,
Linux loopback/host-network staging template and runbook. The service requires
explicit staging opt-in, a direct managed TLS PostgreSQL listener, dedicated
TLS Redis, valid local TLS files and a private persistent journal. Parent
credentials are not inherited by the Connector. The legacy control WSS now
uses the same explicitly configured trusted CA as Multiplex. Health reports
connector authentication separately from runtime readiness. CI builds the
image and checks refusal with missing configuration in network-none mode.
No staging service is deployed by this commit. Four lifetime admissions,
public ingress and same-MediaHub control-plane routing remain release gates.

Long-lived runtime qualification, backend phase: IntegratedMediaRuntime now
supports explicit recycle_hosts=True only with an initially empty allow_empty
runtime. Admission first reclaims non-current hosts under the transition
lock, waits for coordinator close/revocation and worker exit, removes them
from notification fanout and prunes retired client-router cache entries.
Maximum four live hosts remains unchanged. Audio UUID and observed bridge
identity tombstones are retained (64 lifetime admissions, including failed
validation). Unexpected worker exit still fails the runtime closed. Redis CI
adds eight sequential hosts, retired identity replay rejection, four concurrent
hosts and selective replacement. This opt-in backend candidate is not enabled
in the launcher; observer, credential registry and physical Connector still use
prior lifetime bounds. No continuous empty-tunnel or production readiness claim.

Connector turnover candidate (explicit allow_turnover=True): validated removal
or revocation of the last adapter member marks a clean drain; plain disconnect,
ACK timeout and ambiguous control never do. Wait for actual WSS worker exit,
invalidate the old local bindings and queue, retire all discovered UUIDs and
keep the original AudioSocket listener for fresh discovery/tickets. Four live
reservations and 64 lifetime UUID tombstones bound the opt-in mode. Redis CI
adds six successive real TLS WSS tunnels with bidirectional TCP PCM on the
same listener/thread and backend host recycling, plus unit checks for terminal
ACK versus disconnect. Existing mode remains single-generation; launcher,
AMI evidence and registry are not switched to turnover yet. No live deployment.

Long-lived evidence qualification: explicit recycle=True in the dispatcher
sink, AMI observer and credential registry raises lifetime identity capacity
to 64 while pending/active media evidence and prepared credentials stay
bounded by four. Observer opt-in requires host recycling. First-sight
replay guards in the delayed join or opt-in direct relay preserve action,
Uniqueid, audio UUID and full evidence identity even after denial/retirement.
No TTL-based eviction of these tombstones. Registry also rejects old audio
or observed bridge IDs even with a changed call tuple. Existing default
launcher remains limited to four lifetime identities; these switches are not
enabled in the packaged staging service. Unrelated AMI Hangup tombstones
still fail closed at 4096. Connector and real Redis CI add eight sequential
confirmations with retirement and replay checks. Full staged continuous
call lifecycle and generation exhaustion/reconciliation remain release gates.

Continuous real-PBX lifecycle qualification: the existing isolated Asterisk
E2E is retained unchanged in default single-generation mode. A second CI
invocation explicitly enables ARC_REAL_ASTERISK_TURNOVER=1 and connects the
64-identity experimental Dispatcher, Observer, Runtime and Unified Connector.
After two overlapping real calls it tests six additional alternating outbound
and inbound calls on the same Asterisk, AMI session, AudioSocket listener and
Connector thread, each with fresh TLS WSS membership and journal confirmation.
Physical socket detach must revoke the exact Redis fence and drain the tunnel
before the next generation; no coordinator shortcut, legacy PCM or reuse of
the old UUID. Expected total eight calls and seven distinct tunnel generations.
Database validator and Softphone socket are still synthetic in this container;
real PostgreSQL authentication is tested in separate combined CI. Neither the
production launcher nor service staging opt-in is changed here. Metrics only
emit after all assertions succeed.

Coordinated staging opt-in (default off): ARC_EDGE_TURNOVER_ENABLE=1 binds
host recycling, credential registry, AMI observer, inherited evidence sink
and UnifiedAudioRuntime into the same experimental policy. Connector rejects
fresh media commands at its 64-reservation lifetime cap before bridge journal
or AMI dispatch; existing media continues until clean drain and exact socket
retirement, then exits for operator review. No automatic restart. Backend
health reports its separate remaining admission budget. Other evidence limits
can deny earlier and journal uncertainty still requires manual reconciliation.
Do not infer that repeated calls on a previously uncertain Softphone session
are authorized. Full actual packaged-service staging/ingress remains untested.

Offline journal preflight: journal_inspect.py uses the existing scope hash and
nonblocking exclusive lock without creating a missing journal. SQLite is
opened read-only/query-only; active/uncertain crash leftovers, prepared/live
bridges and pending completed ACKs are reported separately. Default output
is count-only; --show-identities emits bounded opaque review IDs. Missing or
unsafe/partial DBs and hot sidecars are refused, not repaired. Turnover startup
now rejects uncertain commands/bridges after quarantine under the exclusive
journal lock. No automatic clearing, state changes or command replay. Tests
check byte-identical snapshots, active-owner refusal and unsafe paths.

Intermittent continuous real-PBX drain regression: Actions 46979358749 failed
at the post-detach transition after previous successful runs. One concrete
race in the protocol is server revocation crossing a client remove of the
same exact member. Both permanently subtract the same identity; the adapter
now accepts that revoke, keeps pending remove until exact idempotent ACK if
other members survive, and drains when the final member is gone. Server ACKs
an already retired exact identity only when no current member occupies its
session; control budget and tombstones remain unchanged. A pending renewal,
unconfirmed add, mismatched ACK or generic disconnect remains fail-closed.
Unit tests cover terminal and survivor races, wrong ACK and uncertain add.
The Asterisk harness records per-generation success and count-only failure
state to distinguish further races. The intermittent failure's exact cause
was not established by the old log; requalification is required.

Connected staging preflight: --preflight on the private edge entrypoint checks
verified local TLS, free local listener ports, AMI TCP reachability, direct TLS
PostgreSQL authorization columns and exact scoped connector credential,
LISTEN continuity, and dedicated media Redis primary/noeviction policy.
PostgreSQL and Redis checks repeat at startup; no migrations, test keys or
PBX dispatch. Notification trigger-name counts are informational. Real TLS
PostgreSQL/Redis CI covers positive/negative dependency checks. AMI auth,
actual deployment, API ingress/routing and offline journal review remain
separate gates. No external staging endpoints have been contacted here.

Authenticated staging preflight adds bounded loopback AMI Login/Ping with
Events off and exact ActionID matching, plus a read-only HTTPS business API
connector/preflight route with no-store fresh nonce and exact scope. No poll,
heartbeat or call dispatch. Real Asterisk CI verifies correct and wrong AMI
credentials, and combined PostgreSQL CI checks the actual route, denied
credentials/scope and unchanged heartbeat state. Production AmiClient's own
login parser and actual ingress/control-plane routing remain separate gates.

### Continuous call test publisher shutdown

Run 47473948660 completed all seven tunnel drains but failed the final health
assertion. The E2E test previously cancelled keepalive publishers at arbitrary
await points. Cancellation inside MediaGateway._io invalidates the entire
shared gateway by design. Normal detach now signals a cooperative stop and
awaits the current bounded publish before physical shutdown; publisher errors
remain fatal. Generation success is logged only after all health and cleanup
assertions, with sanitized worker diagnostics on failure. Existing gateway
cancelled-I/O regression and fail-closed behavior remain unchanged. The exact
cause of the prior failure is not proven until retest. No production change.
