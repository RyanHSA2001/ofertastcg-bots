import hashlib

from ofertastcg_bot.stores.shopee import build_shopee_auth_header


def test_shopee_sha256_authorization_header() -> None:
    app_id = "123456"
    secret = "super-secret"
    payload = '{"query":"{test}"}'
    ts = 1700000000

    expected_sig = hashlib.sha256(f"{app_id}{ts}{payload}{secret}".encode("utf-8")).hexdigest()
    header = build_shopee_auth_header(app_id=app_id, secret=secret, payload_json=payload, timestamp=ts)

    assert header == f"SHA256 Credential=123456, Timestamp=1700000000, Signature={expected_sig}"
