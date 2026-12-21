"""تطبیق شخص ووکامرس با ایمیل واقعی یا موبایل هم‌ارز."""
from sqlalchemy import Integer, MetaData, create_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from adapters.db import models
from adapters.db.models.business import BusinessField, BusinessType
from app.services.person_service import (
    find_person_id_by_email_or_mobile,
    is_woocommerce_placeholder_email,
)


def test_placeholder_woocommerce_email_is_not_an_identity():
    assert is_woocommerce_placeholder_email("wc-12@woocommerce-placeholder.local") is True
    assert is_woocommerce_placeholder_email("guest-3@woocommerce-placeholder.local") is True
    assert is_woocommerce_placeholder_email("real@shop.com") is False
    assert is_woocommerce_placeholder_email("") is False
    assert is_woocommerce_placeholder_email(None) is False


def _person_db():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        for name in ("businesses", "persons"):
            table = models.Base.metadata.tables[name].to_metadata(MetaData())
            for column in table.primary_key:
                if column.type.__class__.__name__ == "BigInteger":
                    column.type = Integer()
            connection.execute(CreateTable(table, include_foreign_key_constraints=[]))
    return engine


def test_find_person_matches_email_and_skips_placeholder():
    engine = _person_db()
    with Session(engine, autoflush=False, expire_on_commit=False) as db:
        db.add(
            models.Business(
                id=1,
                name="1",
                owner_id=1,
                business_type=BusinessType.SHOP,
                business_field=BusinessField.TRADING,
            )
        )
        db.add(
            models.Person(
                id=11,
                business_id=1,
                alias_name="A",
                person_types='["مشتری"]',
                email="wc-9@woocommerce-placeholder.local",
                mobile="+989121234567",
                mobile_normalized="+989121234567",
            )
        )
        db.add(
            models.Person(
                id=12,
                business_id=1,
                alias_name="B",
                person_types='["مشتری"]',
                email="real@shop.com",
                mobile="09120000000",
                mobile_normalized="+989120000000",
            )
        )
        db.commit()

        assert (
            find_person_id_by_email_or_mobile(
                db, 1, "wc-9@woocommerce-placeholder.local", None
            )
            is None
        )
        assert find_person_id_by_email_or_mobile(db, 1, "real@shop.com", None) == 12
        assert find_person_id_by_email_or_mobile(db, 1, None, "09121234567") == 11
        assert find_person_id_by_email_or_mobile(db, 1, "ignored@x.com", "+98 912 123 4567") == 11
    engine.dispose()
