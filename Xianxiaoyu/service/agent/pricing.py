"""离线议价实验。输入为结构化单件报价，输出仅供店主查看。"""

from bisect import bisect_left
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt, PositiveInt

from agent.guard import FIXED_PHRASES, check_reply

RATE_MAX = 3000
Rate = Annotated[int, Field(ge=0, le=RATE_MAX)]  # 万分比，160 即 1.6%


class Snapshot(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid", str_min_length=1)


class Offer(Snapshot):
    item_id: str
    session_id: str
    message_id: str
    offer_fen: PositiveInt | None = None
    shipping_paid_by: Literal["seller", "buyer"] | None = None
    quantity: PositiveInt | None = None
    state: Literal["auto", "paused", "closed"]


class Policy(Snapshot):
    item_id: str
    version: PositiveInt
    mode: Literal["fixed", "review"] = "fixed"
    list_fen: PositiveInt
    min_net_fen: PositiveInt | None = None
    shipping_fen: NonNegativeInt | None = None
    fee_fen: NonNegativeInt | None = None
    # 平台按成交额收取的服务费，由店主填写。默认 0 使旧记录的金额保持不变。
    rate_bp: Rate = 0
    cap_fen: PositiveInt | None = None


class Result(Snapshot):
    decision: Literal["allow_decline", "review", "block", "skip"]
    reason: str
    net_fen: int | None = None
    counter_floor_fen: int | None = None
    platform_fee_fen: int | None = None  # 费率为 0 时留空，与旧记录一致
    reply_preview: str | None = None


def platform_fee(turnover_fen: int, policy: Policy) -> int:
    """按成交额计算平台服务费，四舍五入到分，再受单笔封顶限制。"""
    fee = (turnover_fen * policy.rate_bp + 5000) // 10000
    return fee if policy.cap_fen is None else min(fee, policy.cap_fen)


def decide(event: Offer, policy: Policy) -> Result:
    """仅处理已识别的议价请求。allow_decline 只允许预览固定拒价话术。"""
    if event.state != "auto" or event.item_id != policy.item_id:
        return Result(decision="skip", reason="inactive_or_mismatch")
    if policy.mode == "fixed":
        reply = FIXED_PHRASES[0]
        if check_reply(reply).ok:
            return Result(decision="allow_decline", reason="fixed_price", reply_preview=reply)
        return Result(decision="review", reason="guard_blocked")
    if event.quantity != 1 or event.offer_fen is None or event.shipping_paid_by is None:
        return Result(decision="review", reason="check_terms")
    buyer_pays = event.shipping_paid_by == "buyer"
    shipping = 0 if buyer_pays and not policy.rate_bp else policy.shipping_fen
    if shipping is None or policy.fee_fen is None or policy.min_net_fen is None:
        return Result(decision="review", reason="check_costs")
    # 成交额含运费。买家付运费时假设运费随订单支付且等于运费成本，宁可略高估服务费。
    carried = shipping if buyer_pays else 0
    costs = policy.fee_fen + (0 if buyer_pays else shipping)

    def net_of(price: int) -> int:
        return price - costs - platform_fee(price + carried, policy)

    net = net_of(event.offer_fen)
    charged = platform_fee(event.offer_fen + carried, policy) if policy.rate_bp else None
    # 报价每加一分，服务费最多加一分，到手价不会下降，因此可以二分出最低报价。
    start = policy.min_net_fen + costs
    span = (start + carried) * policy.rate_bp // (10000 - policy.rate_bp) + 2
    floor = start + bisect_left(
        range(span), policy.min_net_fen, key=lambda extra: net_of(start + extra)
    )
    if floor > policy.list_fen:
        return Result(
            decision="review", reason="check_list_price", net_fen=net, platform_fee_fen=charged
        )
    below = net < policy.min_net_fen
    return Result(
        decision="block" if below else "review",
        reason="below_min_net" if below else "owner_confirmation",
        net_fen=net,
        counter_floor_fen=floor,
        platform_fee_fen=charged,
    )
