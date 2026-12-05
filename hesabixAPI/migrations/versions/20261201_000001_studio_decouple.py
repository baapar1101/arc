"""Remove template design from the default Advanced Accounting description."""

import sqlalchemy as sa
from alembic import op

revision = "20261201_000001_studio_decouple"
down_revision = "20261128_000003_marketplace_revenue_wallet"
branch_labels = None
depends_on = None

_DESCRIPTION_AFTER = """بسته حسابداری پیشرفته برای حسابداران و کسب‌وکارهای حرفه‌ای:

✅ صورت‌های مالی: تراز آزمایشی، ترازنامه، سود و زیان دوره و تجمیعی
✅ دفاتر قانونی: دفتر کل، دفتر روزنامه و خروجی دفاتر الکترونیکی
✅ مرور حساب‌ها، صورت جریان وجوه نقد و بسته گزارش‌های مالی
✅ بستن سال مالی و برگردان سال مالی
✅ تسعیر ارز، نرخ‌گذاری، تسعیر پایان دوره و گزارش تسعیر
✅ راس‌گیری چک، تسهیلات دریافتی، سن بدهی و سن بستانکاری
✅ پشتیبان‌گیری کسب‌وکار، مقصد FTP و بازیابی داخل تنظیمات

جدول حساب‌ها، اسناد، فاکتور و تراز افتتاحیه در نسخه پایه باقی می‌مانند."""
_DESCRIPTION_BEFORE = _DESCRIPTION_AFTER.replace(
    "\n\nجدول حساب‌ها", "\n✅ استودیو ساخت قالب فاکتور و اسناد\n\nجدول حساب‌ها", 1
)


def _update_default_description(previous: str, replacement: str) -> None:
    plugins = sa.table("marketplace_plugins", sa.column("code"), sa.column("description"))
    op.execute(
        plugins.update()
        .where(plugins.c.code == op.inline_literal("advanced_accounting"))
        .where(plugins.c.description == op.inline_literal(previous))
        .values(description=op.inline_literal(replacement))
    )


def upgrade() -> None:
    _update_default_description(_DESCRIPTION_BEFORE, _DESCRIPTION_AFTER)


def downgrade() -> None:
    _update_default_description(_DESCRIPTION_AFTER, _DESCRIPTION_BEFORE)
