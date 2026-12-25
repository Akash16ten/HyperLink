from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse

from app.codes import is_valid_code
from app.dependencies import LinkServiceDep
from app.rate_limit import RateLimit

router = APIRouter(
    tags=["redirect"], dependencies=[Depends(RateLimit("redirect", "redirect_limit"))]
)


@router.head("/{code}", include_in_schema=False)
@router.get(
    "/{code}",
    status_code=status.HTTP_302_FOUND,
    response_class=RedirectResponse,
    responses={404: {"description": "Unknown code"}, 410: {"description": "Expired or deleted"}},
)
async def follow_link(code: str, links: LinkServiceDep) -> RedirectResponse:
    """Redirect to the original URL."""
    # Skip the lookup for anything that cannot be a code, such as /favicon.ico.
    if not is_valid_code(code):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")

    target = await links.resolve(code)
    if target.url is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")
    if target.is_gone:
        raise HTTPException(status.HTTP_410_GONE, "This link is no longer available")

    # no-store makes browsers come back each time, so deletion takes effect and clicks count.
    return RedirectResponse(
        target.url, status.HTTP_302_FOUND, headers={"Cache-Control": "no-store"}
    )
