import pytest

from app.core.security import DecryptionError, decrypt, derive_key, encrypt


def test_key_depends_on_password_and_salt():
    salt = b"s" * 16
    key = derive_key("senha-mestra-123", salt)

    assert len(key) == 32
    assert derive_key("senha-mestra-123", salt) == key
    assert derive_key("outra-senha-123", salt) != key
    assert derive_key("senha-mestra-123", b"t" * 16) != key


def test_encrypt_round_trip_hides_the_content():
    key = derive_key("senha-mestra-123", b"s" * 16)
    data = {"password": "segredo-super-secreto"}

    nonce, ciphertext = encrypt(key, data, b"user:credential")

    assert b"segredo-super-secreto" not in ciphertext
    assert decrypt(key, nonce, ciphertext, b"user:credential") == data


def test_each_encryption_uses_a_new_nonce():
    key = derive_key("senha-mestra-123", b"s" * 16)

    first, _ = encrypt(key, {"a": 1}, b"x")
    second, _ = encrypt(key, {"a": 1}, b"x")

    assert first != second


@pytest.mark.parametrize("wrong", ["key", "associated_data", "ciphertext"])
def test_tampering_is_detected(wrong):
    key = derive_key("senha-mestra-123", b"s" * 16)
    nonce, ciphertext = encrypt(key, {"a": 1}, b"user:credential")
    other_key = derive_key("outra-senha-123", b"s" * 16)

    args = {
        "key": (other_key, nonce, ciphertext, b"user:credential"),
        "associated_data": (key, nonce, ciphertext, b"user:other"),
        "ciphertext": (key, nonce, ciphertext[:-1] + bytes([ciphertext[-1] ^ 1]), b"user:credential"),
    }[wrong]

    with pytest.raises(DecryptionError):
        decrypt(*args)
