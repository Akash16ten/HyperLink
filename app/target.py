import time
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Target:
    """What a short code leads to right now. The URL is None if the code does not exist."""

    url: str | None
    expires_at: float | None = None  # Unix timestamp
    deleted: bool = False

    @property
    def is_gone(self) -> bool:
        return self.deleted or (self.expires_at is not None and self.expires_at <= time.time())


MISSING = Target(url=None)
