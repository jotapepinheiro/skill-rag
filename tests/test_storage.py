from app.services.storage import compute_sha256


def test_hash_is_stable():
    value = b"abc"
    assert compute_sha256(value) == compute_sha256(value)
    assert compute_sha256(value) != compute_sha256(b"abcd")
