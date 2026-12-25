from typing import Annotated, Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.config import Settings
from app.database import CLICK_RETENTION_DAYS
from app.dependencies import AnalyticsDep, LinkServiceDep, OwnedLinkDep, SettingsDep
from app.links import AliasTakenError
from app.rate_limit import RateLimit
from app.schemas import LinkAnalytics, LinkCreate, LinkCreated, LinkOut
from app.url_safety import UnsafeURLError, check_url

router = APIRouter(prefix="/api/v1/links", tags=["links"])

create_limit = Depends(RateLimit("create", "create_limit"))
manage_limit = Depends(RateLimit("manage", "manage_limit"))


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[create_limit])
async def create_link(
    body: LinkCreate, links: LinkServiceDep, settings: SettingsDep
) -> LinkCreated:
    """Shorten a URL."""
    try:
        check_url(
            body.url,
            own_host=urlsplit(settings.base_url).hostname,
            blocked_domains=settings.blocked_domain_set,
        )
    except UnsafeURLError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None

    try:
        link, token = await links.create(body.url, alias=body.alias, expires_at=body.expires_at)
    except AliasTakenError:
        raise HTTPException(status.HTTP_409_CONFLICT, "This alias is already taken") from None
    return LinkCreated(**_public_fields(link, settings), manage_token=token)


@router.get("/{code}", dependencies=[manage_limit])
async def get_link(link: OwnedLinkDep, settings: SettingsDep) -> LinkOut:
    """Show a link's details."""
    return LinkOut(**_public_fields(link, settings))


@router.delete("/{code}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[manage_limit])
async def delete_link(link: OwnedLinkDep, links: LinkServiceDep) -> None:
    """Permanently disable a link."""
    await links.delete(link)


@router.get("/{code}/analytics", dependencies=[manage_limit])
async def get_analytics(
    link: OwnedLinkDep,
    analytics: AnalyticsDep,
    days: Annotated[int, Query(ge=1, le=CLICK_RETENTION_DAYS)] = 30,
) -> LinkAnalytics:
    """Summarize a link's clicks over the last `days` days."""
    summary = await analytics.summarize(link["code"], days)
    return LinkAnalytics(code=link["code"], total_clicks=link["click_count"], days=days, **summary)


def _public_fields(link: dict[str, Any], settings: Settings) -> dict[str, Any]:
    return {
        "code": link["code"],
        "short_url": f"{settings.base_url}/{link['code']}",
        "url": link["url"],
        "created_at": link["created_at"],
        "expires_at": link["expires_at"],
    }
