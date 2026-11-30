import pytest

from backend.app.services.password_service import hash_password, verify_password


def test_password_hash_verifies_correct_password() -> None:
    password_hash = hash_password("correct horse battery staple")

    assert password_hash.startswith("$argon2id$")
    assert verify_password("correct horse battery staple", password_hash)


def test_password_hash_rejects_incorrect_password() -> None:
    password_hash = hash_password("correct password")

    assert not verify_password("incorrect password", password_hash)


def test_different_password_hashes_use_different_salts() -> None:
    first_hash = hash_password("same password")
    second_hash = hash_password("same password")

    assert first_hash != second_hash
    assert verify_password("same password", first_hash)
    assert verify_password("same password", second_hash)


@pytest.mark.parametrize(
    "malformed_hash",
    ["", "not-an-argon2-hash", "$argon2id$broken"],
)
def test_malformed_hash_fails_safely(malformed_hash: str) -> None:
    assert not verify_password("password", malformed_hash)


def test_hash_password_rejects_empty_password() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        hash_password("")
