from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from adapters.db.session import get_db
from app.core.auth_dependency import AuthContext, get_current_user
from app.core.plugin_license import QUICK_SALES_PLUGIN_CODE, is_plugin_active
from app.core.responses import ApiError


def ensure_quick_sales_plugin_active(db: Session, business_id: int) -> None:
    if not is_plugin_active(db, business_id, QUICK_SALES_PLUGIN_CODE):
        raise ApiError(
            "QUICK_SALES_PLUGIN_NOT_ACTIVE",
            "QUICK_SALES_PLUGIN_NOT_ACTIVE",
            http_status=403,
            details={"plugin_code": QUICK_SALES_PLUGIN_CODE},
        )


def require_quick_sales_plugin_active(
    business_id: int,
    ctx: Annotated[AuthContext, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    if not ctx.can_access_business(business_id):
        raise ApiError("FORBIDDEN", "FORBIDDEN", http_status=403)
    ensure_quick_sales_plugin_active(db, business_id)
