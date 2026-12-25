import re
import secrets
import string

ALPHABET = string.ascii_letters + string.digits
CODE_LENGTH = 7  # 62^7 is about 3.5 trillion combinations

CODE_PATTERN = re.compile(r"[A-Za-z0-9_-]{4,32}")

# Paths served by the app itself, which an alias must not shadow.
RESERVED = frozenset({"docs", "health", "redoc"})


def generate_code() -> str:
    """Return a random code. Random rather than sequential, so links cannot be enumerated."""
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def is_valid_code(code: str) -> bool:
    return CODE_PATTERN.fullmatch(code) is not None


def is_reserved(code: str) -> bool:
    return code.lower() in RESERVED
