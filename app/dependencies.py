from typing import Annotated

from fastapi import Depends, Request

from app.config import Settings
from app.links import LinkService


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_link_service(request: Request) -> LinkService:
    return request.app.state.links


SettingsDep = Annotated[Settings, Depends(get_settings)]
LinkServiceDep = Annotated[LinkService, Depends(get_link_service)]
