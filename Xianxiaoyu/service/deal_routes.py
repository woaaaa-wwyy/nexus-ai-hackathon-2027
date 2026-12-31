"""用于议价实验的隔离路由。不会调用真实适配器。"""

from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, Body, HTTPException

from agent.deal_authority import AuthorityCheck
from agent.deal_lab import Choice, Configure, Conflict, Message, SimulatedBoundary, View
from agent.deal_port import Gateway, Port, Refused, Unavailable

if TYPE_CHECKING:
    from agent.deal_model import Reader


def lab_router(
    database: Path | None = None, *, port: Port | None = None, reader: "Reader | None" = None
) -> APIRouter:
    router = APIRouter(prefix="/api/pricing/lab")
    adapter = SimulatedBoundary(database=database)
    gateway = Gateway(adapter, AuthorityCheck() if port is None else port, reader=reader)

    @router.get("")
    async def read() -> View:
        return await gateway.read()

    @router.post("")
    async def update(
        command: Annotated[Message | Configure | Choice, Body(discriminator="action")],
    ) -> View:
        try:
            return await gateway.apply(command)
        except Refused as error:
            raise HTTPException(403, "复核未通过") from error
        except Unavailable as error:
            raise HTTPException(503, "复核不可用") from error
        except Conflict as error:
            raise HTTPException(409, "报价已变更、过期或重复") from error

    return router
