from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader

from app.analytics import AnalyticsService
from app.config import Settings
from app.links import LinkService

manage_token_header = APIKeyHeader(
    name="X-Manage-Token",
    auto_error=False,
    description="The manage_token returned when the link was created.",
)


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_link_service(request: Request) -> LinkService:
    return request.app.state.links


def get_analytics(request: Request) -> AnalyticsService:
    return request.app.state.analytics


SettingsDep = Annotated[Settings, Depends(get_settings)]
LinkServiceDep = Annotated[LinkService, Depends(get_link_service)]
AnalyticsDep = Annotated[AnalyticsService, Depends(get_analytics)]


async def get_owned_link(
    code: str,
    links: LinkServiceDep,
    token: Annotated[str | None, Security(manage_token_header)],
) -> dict[str, Any]:
    """Load the link in the path, but only for a caller holding its manage token."""
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "X-Manage-Token header is required")
    link = await links.find(code)
    if link is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")
    if not links.verify_token(link, token):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid manage token")
    return link


OwnedLinkDep = Annotated[dict[str, Any], Depends(get_owned_link)]
