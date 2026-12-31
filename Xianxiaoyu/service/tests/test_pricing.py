import json
import random
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from agent.guard import check_reply
from agent.pricing import Offer, Policy, decide

offer = Offer(
    item_id="i",
    session_id="s",
    message_id="m",
    state="auto",
    offer_fen=17200,
    quantity=1,
    shipping_paid_by="seller",
)
policy = Policy(
    item_id="i",
    version=1,
    mode="review",
    list_fen=19900,
    min_net_fen=16000,
    shipping_fen=1200,
    fee_fen=0,
)


@pytest.mark.parametrize("amount", [16000, 17199, 17200, 17201])
def test_threshold(amount):
    result = decide(offer.model_copy(update={"offer_fen": amount}), policy)
    assert result.decision == ("block" if amount < 17200 else "review")
    assert result.counter_floor_fen == 17200
    assert result.net_fen == amount - 1200
    assert result.reply_preview is None


def test_buyer_shipping_and_fee():
    event = offer.model_copy(update={"shipping_paid_by": "buyer"})
    result = decide(event, policy.model_copy(update={"fee_fen": 200, "shipping_fen": None}))
    assert result.net_fen == 17000
    assert result.counter_floor_fen == 16200


@pytest.mark.parametrize("field", ["shipping_fen", "min_net_fen", "fee_fen"])
def test_missing(field):
    assert decide(offer, policy.model_copy(update={field: None})).reason == "check_costs"


@pytest.mark.parametrize(
    "change", [{"quantity": 2}, {"offer_fen": None}, {"shipping_paid_by": None}]
)
def test_terms(change):
    assert decide(offer.model_copy(update=change), policy).reason == "check_terms"


@pytest.mark.parametrize("invalid", [-1, 0, True, 12.5, "17200"])
def test_invalid(invalid):
    with pytest.raises(ValidationError):
        Offer.model_validate({**offer.model_dump(), "offer_fen": invalid})


def test_fixed():
    result = decide(offer, policy.model_copy(update={"mode": "fixed"}))
    assert result.decision == "allow_decline"
    assert result.reply_preview and check_reply(result.reply_preview).ok


@pytest.mark.parametrize("change", [{"state": "paused"}, {"state": "closed"}, {"item_id": "x"}])
def test_skip(change):
    assert decide(offer.model_copy(update=change), policy).decision == "skip"


CASES = json.loads(Path(__file__).with_name("fee_cases.json").read_text(encoding="utf-8"))


def priced(offer_fen, payer, **change):
    event = offer.model_copy(update={"offer_fen": offer_fen, "shipping_paid_by": payer})
    return decide(event, Policy.model_validate(policy.model_dump() | change))


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_platform_fee_cases(case):
    result = priced(
        case["offer"],
        case["payer"],
        list_fen=case["list"],
        min_net_fen=case["min"],
        shipping_fen=case["shipping"],
        fee_fen=case["fixed"],
        rate_bp=case["rate"],
        cap_fen=case["cap"],
    )
    assert result.platform_fee_fen == case["fee"]
    assert result.net_fen == case["net"]
    assert result.counter_floor_fen == case["floor"]
    assert (result.decision == "block") == (case["offer"] < case["floor"])


def expected_net(price, payer, shipping, fixed, rate, cap):
    turnover = price + (shipping if payer == "buyer" else 0)
    fee = int((Decimal(turnover) * rate / 10000).quantize(Decimal(1), ROUND_HALF_UP))
    fee = fee if cap is None else min(fee, cap)
    return price - fee - fixed - (shipping if payer == "seller" else 0)


def test_floor_is_the_lowest_price_that_reaches_minimum():
    """用 Decimal 独立算一遍，确认最低报价够数，少一分就不够。"""
    draw = random.Random(20261231)
    for _ in range(3000):
        rate, cap = draw.choice([1, 60, 160, 999, 3000]), draw.choice([None, 1, 6000])
        shipping, fixed = draw.randrange(3000), draw.randrange(500)
        minimum, payer = draw.randrange(1, 2_000_000), draw.choice(["seller", "buyer"])

        result = priced(
            draw.randrange(1, 3_000_000),
            payer,
            list_fen=900_000_000,
            min_net_fen=minimum,
            shipping_fen=shipping,
            fee_fen=fixed,
            rate_bp=rate,
            cap_fen=cap,
        )
        floor = result.counter_floor_fen
        terms = (payer, shipping, fixed, rate, cap)
        assert expected_net(floor, *terms) >= minimum > expected_net(floor - 1, *terms)


def test_percentage_fee_needs_shipping_cost_when_buyer_pays():
    assert priced(17000, "buyer", shipping_fen=None).reason == "owner_confirmation"
    assert priced(17000, "buyer", shipping_fen=None, rate_bp=160).reason == "check_costs"


@pytest.mark.parametrize(
    "change", [{"rate_bp": -1}, {"rate_bp": 3001}, {"rate_bp": 1.6}, {"cap_fen": 0}]
)
def test_invalid_rate(change):
    with pytest.raises(ValidationError):
        Policy.model_validate(policy.model_dump() | change)


def test_records_made_before_platform_fee_still_match():
    old = {k: v for k, v in policy.model_dump().items() if k not in ("rate_bp", "cap_fen")}
    assert Policy.model_validate(old) == policy
    assert decide(offer, policy).platform_fee_fen is None
