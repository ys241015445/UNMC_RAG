import pytest

from app.auth.policy import SchoolEmailPolicy


def test_accepts_any_user_id() -> None:
    policy = SchoolEmailPolicy()

    assert policy.normalize_and_validate(" P001 ") == "p001"
    assert policy.normalize_and_validate("Student@Gmail.com") == "student@gmail.com"
    assert policy.normalize_and_validate("not-an-email") == "not-an-email"


@pytest.mark.parametrize("user_id", ["", "   ", "x" * 121])
def test_rejects_blank_or_oversized_user_id(user_id: str) -> None:
    policy = SchoolEmailPolicy()

    with pytest.raises(ValueError, match="user ID"):
        policy.normalize_and_validate(user_id)
