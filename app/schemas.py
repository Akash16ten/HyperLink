from datetime import UTC, datetime
from typing import Annotated

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    UrlConstraints,
)

from app.codes import CODE_PATTERN, is_reserved


def _check_alias(alias: str) -> str:
    if CODE_PATTERN.fullmatch(alias) is None:
        raise ValueError("must be 4-32 characters: letters, digits, '-' or '_'")
    if is_reserved(alias):
        raise ValueError("this alias is reserved")
    return alias


def _check_future(value: datetime) -> datetime:
    try:
        value = value.astimezone(UTC)
    except OverflowError:
        raise ValueError("is out of range") from None
    if value <= datetime.now(UTC):
        raise ValueError("must be in the future")
    return value


class LinkCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"url": "https://example.com/a/very/long/path", "alias": "my-link"}]
        },
    )

    url: Annotated[HttpUrl, UrlConstraints(max_length=2048)]
    alias: Annotated[str, AfterValidator(_check_alias)] | None = Field(
        default=None, description="Custom short code. A random one is generated if omitted."
    )
    expires_at: Annotated[AwareDatetime, AfterValidator(_check_future)] | None = Field(
        default=None, description="When the link stops working, with a UTC offset."
    )


class LinkOut(BaseModel):
    code: str
    short_url: str
    url: str
    created_at: datetime
    expires_at: datetime | None


class LinkCreated(LinkOut):
    manage_token: str = Field(
        description="Needed to view, delete or see analytics for the link. Shown only once."
    )


class LinkAnalytics(BaseModel):
    code: str
    total_clicks: int = Field(description="All clicks since the link was created.")
    days: int = Field(description="Size of the window that the fields below cover.")
    clicks: int
    unique_visitors: int
    clicks_by_day: dict[str, int] = Field(description="Clicks per UTC date. Omits empty days.")
    referrers: dict[str, int] = Field(description="The top 10 referring hosts.")
    devices: dict[str, int]
    browsers: dict[str, int]
