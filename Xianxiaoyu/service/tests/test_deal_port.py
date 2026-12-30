import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from agent.deal_lab import Choice, Conflict, Message, SimulatedBoundary
from agent.deal_port import Gateway, LocalCheck, Receipt, Refused, Unavailable
from deal_routes import lab_router
from scripts.deal_acceptance import failures


class Fake:
    def __init__(self, mode):
        self.mode = mode
        self.saved = None

    async def check(self, request):
        if self.mode == "slow":
            await asyncio.sleep(1)
        if self.mode == "broken":
            raise RuntimeError("offline")
        if self.mode == "stale" and self.saved:
            return self.saved
        if self.mode == "wrong_action":
            request = request.model_copy(update={"operation": "review"})
        if self.mode == "higher":
            terms = request.snapshot.terms.model_copy(update={"amount": 19900})
            request = request.model_copy(
                update={"snapshot": request.snapshot.model_copy(update={"terms": terms})}
            )
        self.saved = Receipt(
            request=request, verdict="deny" if self.mode == "deny" else "consistent"
        )
        return self.saved


async def prepare(lab):
    gate = Gateway(lab, LocalCheck())
    quote = await gate.apply(
        Message(action="message", text="181包邮", message_id="first", revision=lab.read().revision)
    )
    pending = await gate.apply(Choice(action="review", revision=quote.revision))
    return pending, Choice(action="approve", revision=pending.revision)


@pytest.mark.parametrize(
    "mode,error",
    [
        ("higher", Refused),
        ("wrong_action", Refused),
        ("deny", Refused),
        ("slow", Unavailable),
        ("broken", Unavailable),
    ],
)
async def test_veto(mode, error):
    lab = SimulatedBoundary()
    pending, command = await prepare(lab)
    gate = Gateway(lab, Fake(mode), timeout=0.02)
    with pytest.raises(error):
        await gate.apply(command)
    assert lab.read() == pending
    assert (
        await gate.apply(Choice(action="takeover", revision=pending.revision))
    ).status == "takeover"


async def test_old_receipt_for_same_pending():
    lab = SimulatedBoundary()
    pending, command = await prepare(lab)
    fake = Fake("deny")
    gate = Gateway(lab, fake)
    with pytest.raises(Refused):
        await gate.apply(command)
    fake.saved = fake.saved.model_copy(update={"verdict": "consistent"})
    fake.mode = "stale"
    with pytest.raises(Refused):
        await gate.apply(command)
    assert lab.read() == pending


@pytest.mark.parametrize("change", ["expiry", "takeover", "replace"])
async def test_race(change):
    now = [100.0]
    lab = SimulatedBoundary(clock=lambda: now[0])
    pending, command = await prepare(lab)

    class Late:
        async def check(self, request):
            if change == "expiry":
                now[0] += 300
            elif change == "takeover":
                lab.apply(Choice(action="takeover", revision=pending.revision))
            else:
                lab.apply(
                    Message(
                        action="message",
                        text="179含邮",
                        message_id="next",
                        revision=pending.revision,
                    )
                )
            return Receipt(request=request, verdict="consistent")

    with pytest.raises(Conflict):
        await Gateway(lab, Late()).apply(command)
    assert all(e.action != "approved" for e in lab.read().history)


def test_adapter_wiring():
    app = FastAPI()
    app.include_router(lab_router(port=Fake("deny")))
    path = "/api/pricing/lab"
    with TestClient(app) as client:
        rev = client.get(path).json()["revision"]
        identified = client.post(
            path, json=dict(action="message", text="190含邮", message_id="m", revision=rev)
        ).json()
        assert (
            client.post(
                path, json=dict(action="review", revision=identified["revision"])
            ).status_code
            == 403
        )
        assert client.get(path).json() == identified


def test_frozen_dev():
    assert failures("dev") == []
