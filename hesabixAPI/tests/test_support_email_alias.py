"""ایمیل support@hesabix.ir باید به حساب پشتیبانی پلتفرم نگاشت شود."""
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from adapters.db.models.user import User
from adapters.api.v1.business_users import find_user_by_email_or_phone


def test_support_alias_resolves_to_noreply_account():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(CreateTable(User.__table__, include_foreign_key_constraints=[]))
    with Session(engine) as db:
        db.add(
            User(
                id=1,
                email="noreply@hesabix.ir",
                first_name="پشتیبانی",
                last_name="حسابیکس",
                password_hash="x",
                referral_code="support1",
            )
        )
        db.commit()
        found = find_user_by_email_or_phone(db, "support@hesabix.ir")
        assert found is not None
        assert found.id == 1
        assert find_user_by_email_or_phone(db, "SUPPORT@hesabix.com").id == 1
        assert find_user_by_email_or_phone(db, "missing@hesabix.ir") is None
    engine.dispose()
