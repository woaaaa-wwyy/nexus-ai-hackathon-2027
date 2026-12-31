"""内部模拟契约。适配器只读复核，不能产生或执行商家决定。"""

import asyncio
from typing import TYPE_CHECKING, Literal, Protocol
from uuid import uuid4

from agent.deal_lab import (
    Choice,
    Configure,
    Conflict,
    Entry,
    Message,
    Quote,
    Reading,
    SimulatedBoundary,
    View,
    evaluate,
    offline,
    rule_intent,
)
from agent.pricing import Snapshot

if TYPE_CHECKING:
    # 只用于类型标注，离线便携包因此不带模型和联网代码。
    from agent.deal_model import Reader


class Check(Snapshot):
    attempt: str
    session: str
    operation: Literal["review", "approve"]
    snapshot: Entry


class Receipt(Snapshot):
    request: Check
    verdict: Literal["consistent", "deny"]


class Port(Protocol):
    async def check(self, request: Check) -> Receipt: ...


class LocalCheck:
    async def check(self, request: Check) -> Receipt:
        entry = request.snapshot
        ok = False
        if entry.terms and entry.message_id:
            result = evaluate(entry.policy, entry.message_id, entry.terms)
            ok = (request.operation == "review" and entry.action == "identified") or (
                request.operation == "approve"
                and entry.action == "pending"
                and result == entry.result
                and result.reason == "owner_confirmation"
            )
        return Receipt(request=request, verdict="consistent" if ok else "deny")


class Refused(Exception):
    pass


class Unavailable(Exception):
    pass


class Gateway:
    """适配器只允许否决。最终状态变更必须由 SQLite 内的版本与策略检查完成。"""

    def __init__(
        self,
        lab: SimulatedBoundary,
        port: Port,
        timeout: float = 1.0,
        reader: "Reader | None" = None,
        read_timeout: float = 5.0,
    ):
        self.lab = lab
        self.port = port
        self.timeout = timeout
        self.reader = reader
        self.read_timeout = read_timeout

    def label(self, view: View) -> View:
        """标明接入的模型，避免把规则或假模型误当成真实模型。"""
        return view.model_copy(update={"model": self.reader.name}) if self.reader else view

    async def read(self) -> View:
        return self.label(await asyncio.to_thread(self.lab.read))

    async def _understand(self, command: Message) -> Reading | None:
        if self.reader is None or offline(command.text) or rule_intent(command.text):
            return None
        view = await asyncio.to_thread(self.lab.read)
        if view.revision != command.revision or view.status == "takeover":
            raise Conflict  # 过期页面和人工接管期间不调用模型
        try:
            async with asyncio.timeout(self.read_timeout):
                return await self.reader.read(command.text, view.policy.list_fen)
        except Exception:
            # 模型故障只影响识别，消息转为澄清，不自动重试也不采用猜测。
            return Reading(intent="unclear", reader="model_unavailable")

    async def apply(self, command: Message | Configure | Choice | Quote) -> View:
        reading = await self._understand(command) if isinstance(command, Message) else None
        if command.action in ("review", "approve"):
            view = await asyncio.to_thread(self.lab.read)
            expected = "pending" if command.action == "approve" else "identified"
            if view.revision != command.revision or view.status != expected:
                raise Conflict
            request = Check(
                attempt=uuid4().hex,
                session=self.lab.session,
                operation=command.action,
                snapshot=view.history[0],
            )
            # 留下独立快照，防止有问题的适配器原地改写输入后回传。
            original = request.model_dump_json()
            try:
                loop = asyncio.get_running_loop()
                deadline = loop.time() + self.timeout
                async with asyncio.timeout(self.timeout) as limit:
                    receipt = await self.port.check(request)
                if limit.expired() or loop.time() >= deadline or type(receipt) is not Receipt:
                    raise Unavailable
                reply = Receipt.model_validate_json(receipt.model_dump_json())
            except Exception as exc:
                raise Unavailable from exc
            if reply.request.model_dump_json() != original or reply.verdict != "consistent":
                raise Refused
        return self.label(await asyncio.to_thread(self.lab.apply, command, reading))
