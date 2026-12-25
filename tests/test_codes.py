import pytest

from app.codes import CODE_LENGTH, generate_code, is_reserved, is_valid_code


def test_generated_codes_are_valid_and_distinct() -> None:
    codes = {generate_code() for _ in range(1000)}

    assert len(codes) == 1000
    assert all(len(code) == CODE_LENGTH and is_valid_code(code) for code in codes)


@pytest.mark.parametrize("code", ["abcd", "my-link_1", "a" * 32])
def test_valid_codes(code: str) -> None:
    assert is_valid_code(code)


@pytest.mark.parametrize(
    "code", ["", "abc", "a" * 33, "has space", "a/b/c", "favicon.ico", "abcd\n"]
)
def test_invalid_codes(code: str) -> None:
    assert not is_valid_code(code)


def test_reserved_codes_ignore_case() -> None:
    assert is_reserved("docs")
    assert is_reserved("Health")
    assert not is_reserved("my-docs")
