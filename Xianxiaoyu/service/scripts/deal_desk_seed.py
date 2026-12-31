"""写入虚构的商品、买家和历史，方便第一次试用。已有商品时不做任何改动。"""

import asyncio
import time
from pathlib import Path

from agent.deal_desk import DealDesk
from deal_mcp import DATABASE

DAY = 86400.0


async def seed(database: Path, now: float | None = None) -> bool:
    moment = [now if now is not None else time.time()]
    today = moment[0]
    desk = DealDesk(database, clock=lambda: moment[0])
    if desk.items():
        return False
    desk.save_item(
        "keyboard", "无线机械键盘 青轴（示例）", price=19900, minimum=16000, shipping=1200
    )
    desk.save_item("lamp", "护眼台灯（示例）", price=10000, minimum=7000, shipping=800)
    history = (
        (9.0, "示例买家-阿树", "keyboard", "173包邮", "reject", "再加一点"),
        (8.9, "示例买家-阿树", "keyboard", "175包邮", "approve", "老客，可以"),
        (6.0, "示例买家-小满", "lamp", "80包邮", "reject", "旺季，先不降"),
        (5.0, "示例买家-小满", "lamp", "85包邮", "approve", ""),
        (2.0, "示例买家-北岛", "keyboard", "174包邮", "reject", "新买家，先不降"),
    )
    for days, buyer, item, text, action, note in history:
        moment[0] = today - days * DAY
        deal = await desk.record(buyer, item, text)
        moment[0] += 5
        deal = await desk.request(deal["thread"], deal["revision"])
        if deal["status"] == "pending":
            moment[0] += 40
            done = await desk.decide(
                deal["thread"],
                deal["revision"],
                "approve" if action == "approve" else "reject",
                note,
            )
            if done["hold"]:
                desk.settle(done["thread"], done["hold"]["id"], "sold")
    desk.set_stock("keyboard", 1, None)
    desk.set_stock("lamp", 3, None)
    return True


if __name__ == "__main__":
    print("已写入示例数据" if asyncio.run(seed(DATABASE)) else "已有商品，没有改动")
