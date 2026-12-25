from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse

from app.codes import is_valid_code
from app.dependencies import AnalyticsDep, LinkServiceDep
from app.rate_limit import RateLimit, client_key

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
async def follow_link(
    code: str,
    request: Request,
    background: BackgroundTasks,
    links: LinkServiceDep,
    analytics: AnalyticsDep,
) -> RedirectResponse:
    """Redirect to the original URL."""
    # Skip the lookup for anything that cannot be a code, such as /favicon.ico.
    if not is_valid_code(code):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")

    target = await links.resolve(code)
    if target.url is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")
    if target.is_gone:
        raise HTTPException(status.HTTP_410_GONE, "This link is no longer available")

    if request.method == "GET":
        # Recorded after the response is sent, so tracking never slows a redirect down.
        background.add_task(
            analytics.record_click,
            code,
            client=client_key(request),
            user_agent=request.headers.get("user-agent", ""),
            referrer=request.headers.get("referer"),
        )

    # no-store makes browsers come back each time, so deletion takes effect and clicks count.
    return RedirectResponse(
        target.url, status.HTTP_302_FOUND, headers={"Cache-Control": "no-store"}
    )
