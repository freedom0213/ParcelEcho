"""高德 JS API 的同源配置和安全密钥代理。"""

import json
import os
import re
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Request, Response

from app.auth.dependencies import CurrentAccount
from app.auth.service import require_role

router = APIRouter()
LOCAL_CONFIG = Path(__file__).resolve().parents[2] / ".env.amap"


def map_credentials() -> tuple[str, str]:
    """环境变量优先，支持本机演示期间从受 Git 忽略的文件读取凭证。"""
    try:
        values = json.loads(LOCAL_CONFIG.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        values = {}
    if not isinstance(values, dict):
        values = {}

    def read(name: str) -> str:
        value = os.getenv(name) or values.get(name)
        return value.strip() if isinstance(value, str) else ""

    return read("AMAP_WEB_KEY"), read("AMAP_SECURITY_CODE")


@router.get("/api/maps/config")
def map_config(user: CurrentAccount) -> dict[str, str | None]:
    """只把可公开的 Web Key 发给网页。"""
    if user.role != "buyer":
        require_role(user, "support")
    key, code = map_credentials()
    return {"key": key if key and code else None}


@router.get("/_AMapService/{path:path}", include_in_schema=False)
def amap_proxy(path: str, request: Request, user: CurrentAccount) -> Response:
    """仅转发给官方固定主机，由后端添加安全密钥。"""
    if user.role != "buyer":
        require_role(user, "support")
    key, code = map_credentials()
    if not key or not code:
        raise HTTPException(503, "高德地图尚未配置")
    if not re.fullmatch(r"[A-Za-z0-9_/-]+", path):
        raise HTTPException(404)
    if request.query_params.get("key", key) != key:
        raise HTTPException(403)
    base = "https://webapi.amap.com" if path == "v4/map/styles" else "https://restapi.amap.com"
    params = [(k, v) for k, v in request.query_params.multi_items() if k not in {"jscode", "key"}]
    try:
        result = httpx.get(f"{base}/{path}", params=[*params, ("key", key), ("jscode", code)], timeout=8)
    except httpx.RequestError:
        raise HTTPException(502, "高德地图服务暂不可用") from None
    if result.is_redirect:
        raise HTTPException(502, "高德地图服务返回了意外重定向")
    return Response(result.content, status_code=result.status_code, headers={
        "Content-Type": result.headers.get("Content-Type", "application/octet-stream"),
        "Cache-Control": "no-store",
    })
