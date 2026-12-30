import pytest
from fastapi import HTTPException

from backend.app.core.security import RateLimit, hash_password, verify_password


def test_password_hash():
    h = hash_password("correct horse")
    assert "correct" not in h and verify_password("correct horse", h) and not verify_password("wrong", h) and not verify_password("x", "")
    assert h != hash_password("correct horse")


def test_rate_limit_is_per_address():
    class R:
        def __init__(self, host):
            self.client = type("C", (), {"host": host})
    limit = RateLimit(lambda: 2)
    limit(R("1.1.1.1")), limit(R("1.1.1.1")), limit(R("2.2.2.2"))
    with pytest.raises(HTTPException) as e:
        limit(R("1.1.1.1"))
    assert e.value.status_code == 429


def test_new_passwords_use_argon2id_and_an_older_scrypt_one_still_opens():
    import base64
    import hashlib
    assert hash_password("correct horse").startswith("argon2id:")
    old = base64.b64encode(b"s" * 16 + hashlib.scrypt(b"correct horse", salt=b"s" * 16, n=2**14, r=8, p=1)).decode()
    assert verify_password("correct horse", old) and not verify_password("wrong", old)
    assert not verify_password("x", "") and not verify_password("x", "argon2id:")


def test_slow_pages_are_reported_once():
    from backend.app.core.metrics import Latency
    m = Latency()
    assert m.report() == {}
    assert not any(m.add("/fast", 20) for _ in range(100))
    alerts = [m.add("/slow", 9000) for _ in range(60)]
    assert sum(map(bool, alerts)) == 1, "one warning, not one per request"
    assert m.report()["/slow"] == {"requests": 60, "median_ms": 9000, "p95_ms": 9000} and list(m.report())[0] == "/slow"
    for i in range(1, 101):
        m.add("/spread", i)
    assert m.report()["/spread"]["p95_ms"] == 95
