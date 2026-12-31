"""店主确认页。与 MCP 服务是两个进程，共用同一个本机数据库。

每次启动生成一次性口令，只放在自动打开的网址片段里。没有口令不能读取或决定。
这能防止 MCP 客户端的模型通过工具替店主批准，但挡不住能随意操作这台电脑的程序。
"""

import argparse
import secrets
import webbrowser
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated, Any, Literal

import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi import Path as PathParam
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from agent.deal_desk import LIFETIMES, Conflict, DealDesk, NotFound, OutOfStock
from agent.deal_lab import Terms
from agent.deal_port import Refused, Unavailable
from agent.pricing import Rate
from deal_mcp import DATABASE

PORT = 18766
HOST = f"127.0.0.1:{PORT}"
PAGE = Path(__file__).with_name("deal_desk_page.html")
CSP = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
Fen = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]
Price = Annotated[int, Field(strict=True, gt=0, le=1_000_000_000)]
Count = Annotated[int, Field(strict=True, ge=0, le=99_999)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Decision(Body):
    revision: str
    action: Literal["approve", "reject", "takeover", "resume"]
    note: str = Field(default="", max_length=200)


class Counter(Body):
    revision: str
    amount: Price
    payer: Literal["buyer", "seller"]


class Item(Body):
    title: str = Field(min_length=1, max_length=60)
    price: Price
    minimum: Fen
    shipping: Fen
    fee: Fen = 0
    rate: Rate
    cap: Price | None
    stock: Count | None = None  # 只在新增商品时填写


class Stock(Body):
    count: Count | None
    was: Count | None


class Settlement(Body):
    hold: int
    action: Literal["sold", "released"]


class Lifetime(Body):
    minutes: int


def create_app(desk: DealDesk, token: str) -> FastAPI:
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def guard(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.headers.get("host") != HOST or (
            request.method != "GET" and request.headers.get("origin") != "http://" + HOST
        ):
            return Response(status_code=403)
        if request.url.path != "/" and not secrets.compare_digest(
            request.headers.get("x-owner-token", "").encode(), token.encode()
        ):
            return Response(status_code=401)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = CSP
        return response

    def failed(status: int, text: str) -> Callable[[Request, Exception], Awaitable[Response]]:
        async def handler(_request: Request, _error: Exception) -> Response:
            return JSONResponse({"detail": text}, status_code=status)

        return handler

    app.add_exception_handler(
        Conflict, failed(409, "这笔刚刚有变化或已过期，没有执行。请看最新内容再决定。")
    )
    app.add_exception_handler(
        OutOfStock, failed(409, "这件商品没有货了，没有执行。如果数量不对，请先改库存。")
    )
    app.add_exception_handler(NotFound, failed(404, "没有找到这笔议价。"))
    app.add_exception_handler(Refused, failed(403, "授权核心没有放行，没有执行。"))
    app.add_exception_handler(Unavailable, failed(503, "授权核心暂时不可用，没有执行。"))

    @app.get("/")
    def home() -> HTMLResponse:
        return HTMLResponse(PAGE.read_text(encoding="utf-8"))

    @app.get("/api/state")
    def state() -> dict[str, Any]:
        return {
            "deals": desk.overview(),
            "decisions": desk.decisions(limit=50),
            "items": [
                {"title": title, "stock": desk.stock(item_id)} | p.model_dump()
                for item_id, title, p in desk.items()
            ],
            "lifetime": desk.lifetime(),
            "lifetimes": LIFETIMES,
        }

    @app.post("/api/deals/{thread}/decision")
    async def decide(thread: int, body: Decision) -> dict[str, Any]:
        return await desk.decide(thread, body.revision, body.action, body.note)

    @app.post("/api/deals/{thread}/quote")
    async def quote(thread: int, body: Counter) -> dict[str, Any]:
        return await desk.quote(thread, body.revision, Terms(amount=body.amount, payer=body.payer))

    @app.post("/api/deals/{thread}/stock")
    def settle(thread: int, body: Settlement) -> dict[str, Any]:
        return desk.settle(thread, body.hold, body.action)

    @app.post("/api/items/{item_id}/stock")
    def set_stock(item_id: str, body: Stock) -> dict[str, bool]:
        desk.set_stock(item_id, body.count, body.was)
        return {"ok": True}

    @app.post("/api/items/{item_id}")
    def save_item(
        item_id: Annotated[str, PathParam(pattern=r"^[a-z0-9_-]{1,32}$")], body: Item
    ) -> dict[str, bool]:
        try:
            desk.save_item(
                item_id,
                body.title,
                price=body.price,
                minimum=body.minimum,
                shipping=body.shipping,
                fee=body.fee,
                rate=body.rate,
                cap=body.cap,
                stock=body.stock,
            )
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        return {"ok": True}

    @app.post("/api/lifetime")
    def lifetime(body: Lifetime) -> dict[str, bool]:
        try:
            desk.set_lifetime(body.minutes)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        return {"ok": True}

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="闲小鱼店主确认页")
    parser.add_argument("--database", type=Path, default=DATABASE)
    parser.add_argument("--no-browser", action="store_true", help="只打印网址，不自动打开")
    args = parser.parse_args()
    token = secrets.token_urlsafe(24)
    url = f"http://{HOST}/#{token}"
    print("店主确认页（网址含本次口令，不要发给别人或 AI）：\n" + url, flush=True)
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(DealDesk(args.database), token),
            host="127.0.0.1",
            port=PORT,
            access_log=False,
            log_level="warning",
        )
    )
    if not args.no_browser:
        webbrowser.open(url)
    server.run()


if __name__ == "__main__":
    main()
