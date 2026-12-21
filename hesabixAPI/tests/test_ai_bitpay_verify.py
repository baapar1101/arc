from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.ai.ai_payment_gateway import _verify_bitpay


def _session():
    return SimpleNamespace(external_ref="40276379", amount=2500000)


def _gateway():
    return SimpleNamespace(is_sandbox=False)


def test_bitpay_verify_accepts_paid_status():
    response = MagicMock()
    response.content = b'{"status":1}'
    response.json.return_value = {"status": 1}
    client = MagicMock()
    client.__enter__.return_value = client
    client.post.return_value = response

    with patch("app.services.ai.ai_payment_gateway._gateway_verify_http_client", return_value=client):
        success, external_ref, ref_id, payload = _verify_bitpay(
            _session(),
            _gateway(),
            {"api": "test-key"},
            {"trans_id": "40282555", "id_get": "40276379"},
        )

    assert success is True
    assert external_ref == "40276379"
    assert ref_id == "40282555"
    assert payload["verify"]["status"] == 1
    client.post.assert_called_once()
    assert client.post.call_args.kwargs["data"]["trans_id"] == "40282555"


def test_bitpay_verify_accepts_already_verified_status():
    response = MagicMock()
    response.content = b'{"status":11}'
    response.json.return_value = {"status": 11}
    client = MagicMock()
    client.__enter__.return_value = client
    client.post.return_value = response

    with patch("app.services.ai.ai_payment_gateway._gateway_verify_http_client", return_value=client):
        success, _, _, payload = _verify_bitpay(
            _session(),
            _gateway(),
            {"api": "test-key"},
            {"trans_id": "40282555", "id_get": "40276379"},
        )

    assert success is True
    assert payload["verify"]["status"] == 11


def test_gateway_verify_http_client_ignores_process_proxy():
    from app.services.ai.ai_payment_gateway import _gateway_verify_http_client

    client = _gateway_verify_http_client()
    try:
        assert client.trust_env is False
    finally:
        client.close()


def test_gateway_initiate_http_client_keeps_process_proxy():
    from app.services.ai.ai_payment_gateway import _gateway_http_client

    client = _gateway_http_client()
    try:
        assert client.trust_env is True
    finally:
        client.close()
