from starlette.requests import Request

from app.core.payment_response import render_ai_payment_result


def _request(lang: str = "fa") -> Request:
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/ai/payments/callback/bitpay",
            "headers": [(b"accept-language", lang.encode("ascii"))],
            "query_string": b"",
        }
    )


def test_ai_payment_result_page_is_public_html_without_login():
    response = render_ai_payment_result(
        _request("fa"),
        success=True,
        session_id=6,
        amount=2500000,
        external_ref="40276885",
        app_name="حسابیکس",
    )
    html = response.body.decode("utf-8")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "40276885" in html
    assert "250,000" in html
    assert "/login" not in html
    assert "arc.hesabix.ir/user/profile" not in html
    assert "آیون" in html


def test_ai_payment_result_failed_page_does_not_require_dashboard():
    response = render_ai_payment_result(
        _request("en"),
        success=False,
        session_id=6,
        amount=2500000,
        external_ref="40276885",
        app_name="Hesabix",
    )
    html = response.body.decode("utf-8")
    assert response.status_code == 200
    assert "Ion" in html
    assert "/user/profile/dashboard" not in html
