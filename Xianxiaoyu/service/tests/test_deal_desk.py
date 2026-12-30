"""多买家台账：记忆、失效与并发。"""

import asyncio
from pathlib import Path

import pytest

from agent.deal_desk import Conflict, DealDesk, NotFound
from agent.deal_lab import Terms
from agent.deal_model import Answer
from scripts.deal_desk_seed import seed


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
    made.save_item("keyboard", "键盘", price=19900, minimum=16000, shipping=1200)
    made.save_item("lamp", "台灯", price=10000, minimum=7000, shipping=800)
    return made


async def pending(desk: DealDesk, buyer: str = "甲", text: str = "175包邮") -> dict:
    deal = await desk.record(buyer, "keyboard", text)
    return await desk.request(deal["thread"], deal["revision"])


async def test_buyers_and_items_are_independent(desk: DealDesk) -> None:
    first = await pending(desk)
    second = await desk.record("乙", "keyboard", "170包邮")
    third = await desk.record("甲", "lamp", "85包邮")
    assert len({first["thread"], second["thread"], third["thread"]}) == 3
    assert desk.status(first["thread"])["status"] == "pending"
    assert third["offer"] == 8500 and second["offer"] == 17000


async def test_memory_survives_restart(desk: DealDesk, clock: Clock) -> None:
    deal = await pending(desk)
    await desk.decide(deal["thread"], deal["revision"], "approve", "老客")
    clock.now += 60
    await desk.record("甲", "keyboard", "谢谢老板")

    again = DealDesk(desk.database, clock)
    [found] = again.timeline("甲")
    assert [s["text"] for s in found["steps"]] == ["175包邮", "谢谢老板"]
    assert found["steps"][0]["outcome"] == "店主已批准"
    assert found["steps"][0]["owner_note"] == "老客"
    # 买家又说话后不再显示为已批准，但上一次决定还查得到。
    assert found["status"] == "clarify"
    assert found["earlier"]["decision"] == "approved" and found["earlier"]["offer"] == 17500
    assert again.decisions()[0]["owner_note"] == "老客"
    assert again.decisions("lamp") == []


async def test_below_minimum_never_reaches_owner(desk: DealDesk) -> None:
    deal = await pending(desk, text="150包邮")
    assert deal["status"] == "blocked"
    with pytest.raises(Conflict):
        await desk.decide(deal["thread"], deal["revision"], "approve")


async def test_changed_limits_invalidate_request(desk: DealDesk) -> None:
    deal = await pending(desk)
    other = await desk.record("甲", "lamp", "85包邮")
    desk.save_item("keyboard", "键盘", price=19900, minimum=17000, shipping=1200)
    with pytest.raises(Conflict):
        await desk.decide(deal["thread"], deal["revision"], "approve")
    now = desk.status(deal["thread"])
    assert now["status"] == "configured" and now["minimum"] == 17000
    assert desk.status(other["thread"])["revision"] == other["revision"]
    # 原话重新登记后按新底线判断。
    deal = await desk.record("甲", "keyboard", "175包邮")
    assert (await desk.request(deal["thread"], deal["revision"]))["status"] == "blocked"


async def test_changed_limits_end_old_approval_and_keep_takeover(desk: DealDesk) -> None:
    deal = await pending(desk)
    await desk.decide(deal["thread"], deal["revision"], "approve")
    taken = await desk.record("乙", "keyboard", "你好")
    await desk.decide(taken["thread"], taken["revision"], "takeover")
    desk.save_item("keyboard", "键盘", price=18900, minimum=16000, shipping=1200)
    assert desk.status(deal["thread"])["status"] == "configured"
    assert desk.status(taken["thread"])["status"] == "takeover"
    with pytest.raises(Conflict):
        await desk.record("乙", "keyboard", "175包邮")


async def test_title_change_keeps_request(desk: DealDesk) -> None:
    deal = await pending(desk)
    desk.save_item("keyboard", "新名字", price=19900, minimum=16000, shipping=1200)
    assert desk.status(deal["thread"])["status"] == "pending"


async def test_expiry_and_owner_chosen_lifetime(desk: DealDesk, clock: Clock) -> None:
    deal = await pending(desk)
    clock.now += 301
    with pytest.raises(Conflict):
        await desk.decide(deal["thread"], deal["revision"], "approve")
    assert desk.status(deal["thread"])["status"] == "expired"
    desk.set_lifetime(30)
    deal = await pending(desk)
    clock.now += 1700
    done = await desk.decide(deal["thread"], deal["revision"], "approve")
    assert done["status"] == "approved"
    with pytest.raises(ValueError):
        desk.set_lifetime(100_000)


async def test_old_approval_does_not_cover_a_new_deal(desk: DealDesk, clock: Clock) -> None:
    deal = await pending(desk)
    done = await desk.decide(deal["thread"], deal["revision"], "approve")
    assert done["usable"]
    clock.now += 86400
    assert not desk.status(deal["thread"])["usable"]
    again = await pending(desk)
    assert again["status"] == "pending" and again["earlier"]["decision"] == "approved"


async def test_retry_is_harmless(desk: DealDesk) -> None:
    deal = await pending(desk)
    again = await desk.record("甲", "keyboard", "175包邮")
    assert again["already_recorded"] and again["status"] == "pending"
    first = await desk.record("乙", "keyboard", "175包邮", message_id="m1")
    await desk.record("乙", "keyboard", "170包邮", message_id="m2")
    late = await desk.record("乙", "keyboard", "175包邮", message_id="m1")
    assert late["already_recorded"] and late["offer"] == 17000 and first["offer"] == 17500
    with pytest.raises(Conflict):
        await desk.record("乙", "keyboard", "160包邮", message_id="m1")
    assert desk.status(deal["thread"])["status"] == "pending"


async def test_only_one_decision_wins(desk: DealDesk) -> None:
    deal = await pending(desk)
    results = await asyncio.gather(
        *(
            DealDesk(desk.database, desk.clock).decide(deal["thread"], deal["revision"], action)
            for action in ("approve", "reject", "approve", "reject")
        ),
        return_exceptions=True,
    )
    assert sum(isinstance(r, dict) for r in results) == 1
    assert sum(isinstance(r, Conflict) for r in results) == 3
    assert len(desk.decisions()) == 1


async def test_owner_quote_can_be_referenced(desk: DealDesk) -> None:
    deal = await desk.record("甲", "keyboard", "最低多少")
    await desk.quote(deal["thread"], deal["revision"], Terms(amount=17800, payer="seller"))
    deal = await desk.record("甲", "keyboard", "那就按你上一条说的价")
    assert deal["status"] == "identified" and deal["offer"] == 17800
    [found] = desk.timeline("甲")
    assert [s["who"] for s in found["steps"]] == ["买家", "店主还价", "买家"]


async def test_host_reading_is_checked_against_text(desk: DealDesk) -> None:
    text = "预算就一百七十五，邮费你出行不"
    answer = Answer(
        intent="offer", price="一百七十五", shipping="邮费你出", payer="seller", quantity=1,
        conditions=[],
    )  # fmt: skip
    good = await desk.record("甲", "keyboard", text, answer=answer)
    assert (good["status"], good["offer"], good["read_by"]) == ("identified", 17500, "model")
    made_up = answer.model_copy(update={"price": "190"})
    bad = await desk.record("乙", "keyboard", text, answer=made_up)
    assert (bad["status"], bad["read_by"]) == ("clarify", "model_rejected")


async def test_unknown_item_or_name(desk: DealDesk) -> None:
    with pytest.raises(NotFound):
        await desk.record("甲", "nothing", "175包邮")
    with pytest.raises(ValueError):
        await desk.record("  ", "keyboard", "175包邮")
    assert desk.overview() == []


async def test_seed_runs_once(tmp_path: Path) -> None:
    path = tmp_path / "seed.sqlite3"
    assert await seed(path)
    assert not await seed(path)
    desk = DealDesk(path)
    assert [d["decision"] for d in desk.decisions("keyboard")].count("approved") == 1
    assert len(desk.decisions()) == 5
