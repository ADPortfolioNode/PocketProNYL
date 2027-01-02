"""Recursive endpoint spider route: GET /api/spider?path=&depth="""
from fastapi import APIRouter, HTTPException, Query

from services.endpoint_spider import expand

router = APIRouter()


@router.get("/api/spider")
async def spider(path: str = Query("", description="Node path; any child can be a parent"),
                 depth: int = Query(2, description="Walk depth, clamped by the spider")):
    try:
        return expand(path=path, depth=depth)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
