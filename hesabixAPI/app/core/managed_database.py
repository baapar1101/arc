"""Validated direct TLS connections for an explicitly configured managed PostgreSQL."""
from sqlalchemy.engine import URL, make_url


def managed_postgres_url(value: str, *, root_cert: str) -> URL:
    # Never include a supplied DSN in an exception or log.
    try:
        url = make_url(value)
        valid = (
            url.drivername in {"postgres", "postgresql", "postgresql+psycopg2"}
            and bool(url.host and url.database and url.username and url.password)
            and not url.host.startswith("/")
            and "-pooler" not in url.host.lower()
            and set(url.query) <= {"sslmode", "channel_binding"}
            and url.query.get("sslmode", "require") in {"require", "verify-ca", "verify-full"}
            and url.query.get("channel_binding", "prefer") in {"prefer", "require"}
            and bool(root_cert)
        )
    except Exception:
        valid = False
    if not valid:
        raise ValueError("Managed database requires a direct PostgreSQL URL with credentials and TLS; check configuration.") from None
    # Explicit hostname + CA verification; never trust an arbitrary server certificate.
    return url.set(drivername="postgresql+psycopg2").update_query_dict(
        {"sslmode": "verify-full", "sslrootcert": root_cert}
    )
