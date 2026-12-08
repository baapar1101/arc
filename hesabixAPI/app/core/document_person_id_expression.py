"""Research-only PostgreSQL 16+ query expression; not an index definition.

Do not wire into application routes until the database version, malformed-ID
policy, historical index write behavior and query plans are reviewed.
"""
from sqlalchemy import Integer, case, cast, func, null
from sqlalchemy.dialects.postgresql import JSONB


def guarded_int4_expression(text_expression):
    """Return native int4 for valid input, otherwise SQL NULL."""
    return case(
        (func.pg_catalog.pg_input_is_valid(text_expression, "pg_catalog.int4"),
         cast(text_expression, Integer)),
        else_=null(),
    )


def guarded_document_person_id(extra_info_column):
    """Extract JSON person_id using native PostgreSQL input validation."""
    return guarded_int4_expression(cast(extra_info_column, JSONB)["person_id"].astext)
