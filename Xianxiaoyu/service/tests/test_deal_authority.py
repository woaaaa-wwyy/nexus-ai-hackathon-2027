import itertools

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import agent.deal_authority as authority
from agent.deal_authority import (
    ACTION,
    ACTOR,
    OWNER,
    AuthorityCheck,
    build_gate,
    build_request,
    may_approve,
    may_request,
)
from agent.deal_lab import (
    Choice,
    Configure,
    Entry,
    Message,
    SimulatedBoundary,
    Terms,
    evaluate,
    preset,
)
from agent.deal_port import Gateway, Refused
from core.authority_gate import ActionRequest, Approval, AuthorityGate, DecisionType, PolicyRule
from deal_routes import lab_router


async def quote(gate, text, mid="m1"):
    return await gate.apply(
        Message(action="message", text=text, message_id=mid, revision=gate.lab.read().revision)
    )


async def act(gate, action):
    return await gate.apply(Choice(action=action, revision=gate.lab.read().revision))


async def pending_request():
    gate = Gateway(SimulatedBoundary(), AuthorityCheck())
    await quote(gate, "181包邮")
    entry = (await act(gate, "review")).history[0]
    net = evaluate(entry.policy, entry.message_id, entry.terms).net_fen
    return build_gate(entry.policy), build_request(entry, net)


async def test_concession_not_price():
    core, request = await pending_request()
    # 标价 199，181 包邮扣 12 运费后到手 169，让价合计 30。
    assert request.amount == 3000
    assert core.rules[0].amount_limit == 3900
    assert may_approve(core, request, Approval(OWNER, 3000, request.scope))


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
async def test_non_finite_amounts_are_refused(bad):
    core, request = await pending_request()
    assert not may_approve(core, request, Approval(OWNER, bad, request.scope))
    # 即使规则没有金额上限，非有限申请也不能进入审批。
    unlimited = AuthorityGate((PolicyRule(ACTION, DecisionType.STRICT_REVIEW),))
    assert not may_request(unlimited, ActionRequest(ACTION, ACTOR, bad))


async def test_approval_must_match_request_exactly():
    core, request = await pending_request()
    scope = dict(request.scope)
    for approval in (
        Approval(OWNER, 3001, scope),
        Approval(OWNER, 2999, scope),
        Approval(OWNER, 3000, {}),
        Approval(OWNER, 3000, scope | {"revision": "old"}),
        Approval(OWNER, 3000, scope | {"offer_fen": 100}),
        Approval("buyer", 3000, scope),
    ):
        assert not may_approve(core, request, approval)


@pytest.mark.parametrize(
    "text,status", [("172包邮", "pending"), ("171.99包邮", "blocked"), ("300包邮", "pending")]
)
async def test_floor_boundary(text, status):
    gate = Gateway(SimulatedBoundary(), AuthorityCheck())
    await quote(gate, text)
    assert (await act(gate, "review")).status == status


def test_core_agrees_with_pricing_everywhere():
    policy = preset(False, 1)
    core = build_gate(policy)
    for amount, payer in itertools.product(range(100, 20000, 50), ("buyer", "seller")):
        terms = Terms(amount=amount, payer=payer)
        entry = Entry(
            sequence=1,
            revision="r",
            policy=policy,
            created_at=0.0,
            action="identified",
            message_id="m",
            terms=terms,
        )
        result = evaluate(policy, "m", terms)
        allowed = may_request(core, build_request(entry, result.net_fen))
        assert allowed == (result.reason == "owner_confirmation")


async def test_unworkable_floor_goes_to_clarify():
    gate = Gateway(SimulatedBoundary(), AuthorityCheck())
    await gate.apply(
        Configure(
            action="configure",
            revision=gate.lab.read().revision,
            shipping=1200,
            minimum=19900,
            fee=0,
            rate=0,
            cap=None,
        )
    )
    await quote(gate, "300包邮")
    assert (await act(gate, "review")).status == "clarify"


async def test_core_can_veto_and_takeover_still_works(monkeypatch):
    gate = Gateway(SimulatedBoundary(), AuthorityCheck())
    await quote(gate, "185包邮")
    pending = await act(gate, "review")
    monkeypatch.setattr(authority, "build_gate", lambda policy: AuthorityGate())
    with pytest.raises(Refused):
        await act(gate, "approve")
    assert gate.lab.read() == pending
    assert (await act(gate, "takeover")).status == "takeover"


def test_route_uses_core_by_default(monkeypatch):
    app = FastAPI()
    app.include_router(lab_router())
    path = "/api/pricing/lab"
    with TestClient(app) as client:

        def post(action, **extra):
            rev = client.get(path).json()["revision"]
            return client.post(path, json=dict(action=action, revision=rev, **extra))

        assert post("message", text="185包邮", message_id="m").status_code == 200
        assert post("review").json()["status"] == "pending"
        with monkeypatch.context() as patch:
            patch.setattr(authority, "build_gate", lambda policy: AuthorityGate())
            assert post("approve").status_code == 403
        assert post("approve").json()["status"] == "approved"
