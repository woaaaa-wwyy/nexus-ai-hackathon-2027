"""轻量库存：占用、放回、卖出，以及并发和重启。"""

import asyncio
import random
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from agent.deal_desk import Conflict, DealDesk, OutOfStock

DAY = 86400.0


class Clock:
    now = 1_800_000_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def desk(tmp_path: Path, clock: Clock) -> DealDesk:
    made = DealDesk(tmp_path / "desk.sqlite3", clock)
    made.save_item("keyboard", "键盘", price=19900, minimum=16000, shipping=1200, stock=1)
    return made


async def pending(desk: DealDesk, buyer: str, text: str = "175包邮") -> dict:
    deal = await desk.record(buyer, "keyboard", text)
    return await desk.request(deal["thread"], deal["revision"])


async def approve(desk: DealDesk, deal: dict) -> dict:
    return await desk.decide(deal["thread"], deal["revision"], "approve")


async def test_last_one_goes_to_one_buyer(desk: DealDesk, clock: Clock) -> None:
    first, second = await pending(desk, "甲"), await pending(desk, "乙")
    assert (await approve(desk, first))["usable"]
    with pytest.raises(OutOfStock):
        await approve(desk, second)
    waiting = desk.status(second["thread"])
    assert waiting["status"] == "pending" and not waiting["in_stock"]
    with pytest.raises(OutOfStock):
        await pending(desk, "丙")
    # 重启后占用还在。
    again = DealDesk(desk.database, clock)
    assert again.stock("keyboard") == {"on_hand": 1, "held": 1, "available": 0}
    assert again.status(first["thread"])["in_stock"]


async def test_concurrent_approvals_never_exceed_stock(desk: DealDesk) -> None:
    desk.set_stock("keyboard", 3, 1)
    deals = [await pending(desk, f"买家{n}") for n in range(8)]

    def attempt(deal: dict) -> dict:
        return asyncio.run(approve(DealDesk(desk.database, desk.clock), deal))

    results = await asyncio.gather(
        *(asyncio.to_thread(attempt, d) for d in deals), return_exceptions=True
    )
    assert sum(isinstance(r, dict) for r in results) == 3
    assert sum(isinstance(r, OutOfStock) for r in results) == 5
    assert desk.stock("keyboard") == {"on_hand": 3, "held": 3, "available": 0}


async def test_chat_keeps_the_hold_but_withdrawal_frees_it(desk: DealDesk) -> None:
    deal = await approve(desk, await pending(desk, "甲"))
    after = await desk.record("甲", "keyboard", "谢谢老板")
    assert not after["usable"] and after["hold"]["state"] == "active"
    assert desk.stock("keyboard")["available"] == 0
    await desk.record("甲", "keyboard", "我不买了")
    assert desk.status(deal["thread"])["hold"]["state"] == "released"
    assert desk.stock("keyboard")["available"] == 1


async def test_expired_approval_frees_stock_and_can_still_be_sold(
    desk: DealDesk, clock: Clock
) -> None:
    deal = await approve(desk, await pending(desk, "甲"))
    clock.now += DAY - 1
    assert desk.status(deal["thread"])["usable"]
    clock.now += 1
    late = desk.status(deal["thread"])
    assert not late["usable"] and late["hold"]["state"] == "expired"
    assert desk.stock("keyboard")["available"] == 1
    # 货其实已经卖给甲，补记后，占着最后一件的乙不能再算数。
    other = await approve(desk, await pending(desk, "乙"))
    desk.settle(deal["thread"], deal["hold"]["id"], "sold")
    assert desk.stock("keyboard")["on_hand"] == 0
    short = desk.status(other["thread"])
    assert not short["usable"] and short["hold"]["state"] == "short"


async def test_sold_counts_once(desk: DealDesk) -> None:
    desk.set_stock("keyboard", 5, 1)
    deal = await approve(desk, await pending(desk, "甲"))

    def sell() -> dict:
        return DealDesk(desk.database, desk.clock).settle(
            deal["thread"], deal["hold"]["id"], "sold"
        )

    results = await asyncio.gather(
        *(asyncio.to_thread(sell) for _ in range(6)), return_exceptions=True
    )
    assert sum(isinstance(r, dict) for r in results) == 1
    assert sum(isinstance(r, Conflict) for r in results) == 5
    assert desk.stock("keyboard") == {"on_hand": 4, "held": 0, "available": 4}
    done = desk.status(deal["thread"])
    assert done["label"] == "已卖出" and not done["usable"]
    # 同一位买家再买一件，要重新登记和批准。
    assert (await approve(desk, await pending(desk, "甲")))["usable"]


async def test_owner_cancels_or_rejects(desk: DealDesk) -> None:
    deal = await approve(desk, await pending(desk, "甲"))
    cancelled = desk.settle(deal["thread"], deal["hold"]["id"], "released")
    assert not cancelled["usable"] and desk.stock("keyboard")["available"] == 1
    # 重新谈价时只占一件，被拒绝就放回。
    await approve(desk, await pending(desk, "甲"))
    lower = await pending(desk, "甲", "173包邮")
    assert desk.stock("keyboard")["held"] == 1
    await desk.decide(lower["thread"], lower["revision"], "reject")
    assert desk.stock("keyboard")["held"] == 0


async def test_owner_edit_keeps_earlier_buyer_first(desk: DealDesk, clock: Clock) -> None:
    desk.set_stock("keyboard", 2, 1)
    first = await approve(desk, await pending(desk, "甲"))
    clock.now += 1
    second = await approve(desk, await pending(desk, "乙"))
    desk.set_stock("keyboard", 1, 2)
    assert desk.status(first["thread"])["usable"]
    assert desk.status(second["thread"])["hold"]["state"] == "short"
    with pytest.raises(Conflict):
        desk.set_stock("keyboard", 9, 2)
    desk.set_stock("keyboard", None, 1)
    assert desk.status(second["thread"])["usable"]
    assert desk.stock("keyboard")["available"] is None


async def test_price_change_keeps_stock(desk: DealDesk) -> None:
    await approve(desk, await pending(desk, "甲"))
    desk.save_item("keyboard", "键盘", price=18900, minimum=16000, shipping=1200)
    assert desk.stock("keyboard") == {"on_hand": 1, "held": 1, "available": 0}
    with pytest.raises(ValueError):
        desk.save_item("keyboard", "键盘", price=1, minimum=1, shipping=0, stock=9)


async def test_upgrade_keeps_recent_approvals(desk: DealDesk, clock: Clock) -> None:
    desk.set_stock("keyboard", None, 1)
    old = await approve(desk, await pending(desk, "甲"))
    clock.now += DAY
    recent = await approve(desk, await pending(desk, "乙"))
    talking = await approve(desk, await pending(desk, "丙"))
    await desk.record("丙", "keyboard", "谢谢")
    with closing(sqlite3.connect(desk.database)) as db, db:
        db.execute("DROP TABLE holds")
        db.execute("DROP TABLE stock")
    again = DealDesk(desk.database, clock)
    assert again.status(recent["thread"])["usable"]
    assert not again.status(old["thread"])["usable"]
    assert again.status(talking["thread"])["hold"] is None
    assert again.stock("keyboard") == {"on_hand": None, "held": 1, "available": None}


async def test_random_steps_never_promise_more_than_stock(desk: DealDesk, clock: Clock) -> None:
    """随机穿插登记、批准、拒绝、撤价、卖出、取消、改库存和等待。"""
    draw = random.Random(7)
    count = 1
    for _ in range(400):
        clock.now += draw.choice([1, 60, 4000, DAY / 3])
        again = DealDesk(desk.database, clock)  # 每步都像重启过
        buyer = draw.choice("甲乙丙丁")
        thread = again.find(buyer, "keyboard")
        now = again.status(thread) if thread else None
        move = draw.choice(["ask", "ask", "approve", "approve", "reject", "talk", "settle", "edit"])
        try:
            if move == "ask":
                await pending(again, buyer, draw.choice(["175包邮", "180包邮"]))
            elif move == "talk":
                await again.record(buyer, "keyboard", draw.choice(["在吗", "我不买了"]))
            elif move in ("approve", "reject") and now:
                await again.decide(now["thread"], now["revision"], move)
            elif move == "settle" and now and now["hold"]:
                action = draw.choice(["sold", "released"])
                again.settle(now["thread"], now["hold"]["id"], action)
                count -= action == "sold"
            elif move == "edit":
                new = draw.randrange(4)
                again.set_stock("keyboard", new, count)
                count = new
        except Conflict:
            pass
        stock = again.stock("keyboard")
        assert stock["on_hand"] == count >= 0
        assert sum(d["usable"] for d in again.overview()) <= count
