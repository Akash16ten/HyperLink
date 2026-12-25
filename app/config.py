from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration read from environment variables or a local .env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Keys the hash that anonymises visitor IPs. Required, so no weak default can ship.
    secret_key: SecretStr = Field(min_length=16)

    # Public address that short links are built from.
    base_url: str = "http://localhost:8000"

    mongo_url: str = "mongodb://localhost:27017"
    mongo_db: str = "hyperlink"
    redis_url: str = "redis://localhost:6379/0"

    # Requests allowed per client per minute.
    create_limit: int = Field(default=10, ge=1)
    manage_limit: int = Field(default=60, ge=1)
    redirect_limit: int = Field(default=120, ge=1)

    # Comma-separated domains that may not be shortened. Subdomains are blocked too.
    blocked_domains: str = ""

    @field_validator("base_url")
    @classmethod
    def strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @property
    def blocked_domain_set(self) -> frozenset[str]:
        domains = (domain.strip().lower() for domain in self.blocked_domains.split(","))
        return frozenset(domain for domain in domains if domain)
