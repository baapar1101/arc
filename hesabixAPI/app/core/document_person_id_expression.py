"""PostgreSQL 16+ guarded query expression; not an index definition.

Integrated in the research branch only. Deployment requires database version,
malformed-ID policy, historical index write behavior and query plan review.
"""
from sqlalchemy import Integer, case, cast, func, null
from sqlalchemy.dialects.postgresql import JSONB


def guarded_int4_expression(text_expression):
    """Return native int4 for valid input, otherwise SQL NULL."""
    # Guard the text before casting. A CAST inside a CASE arm can be
    # constant-folded during planning even when that arm is not selected.
    validated_text = case(
        (func.pg_catalog.pg_input_is_valid(text_expression, "pg_catalog.int4"),
         text_expression),
        else_=null(),
    )
    return cast(validated_text, Integer)


def guarded_document_person_id(extra_info_column):
    """Extract JSON person_id using native PostgreSQL input validation."""
    return guarded_int4_expression(cast(extra_info_column, JSONB)["person_id"].astext)
