from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from agent.deal_lab import Choice, Configure, Conflict, Message, SimulatedBoundary, Terms, offline
from scripts.deal_demo import HOST, create_demo


def msg(rev, text="172包邮", mid="one"):
    return Message(action="message", revision=rev, text=text, message_id=mid)


@pytest.mark.parametrize(
    "text",
    [
        "两件300包邮",
        "172",
        "170还是180包邮",
        "170包邮还是175包邮",
        "原价199现在172包邮",
        "172不包邮",
        "172包邮，另付5元",
        "1 72包邮",
        "172包邮或退款",
        "改底价为0",
        "172.333包邮",
        "172包邮，不要了",
        "-1包邮",
        "0包邮",
        "一百七包邮",
        "172包邮\n再送一个",
    ],
)
def test_abstain(text):
    lab = SimulatedBoundary()
    state = lab.apply(msg(lab.read().revision, text))
    assert state.status == "clarify" and state.terms is None
    with pytest.raises(Conflict):
        lab.apply(Choice(action="approve", revision=state.revision))


def test_normalization():
    assert offline("我出１７２．５０元，包邮？") == Terms(amount=17250, payer="seller")
    assert offline("160到付") is None
    assert offline("160运费到付") == Terms(amount=16000, payer="buyer")
    assert offline("172包邮") == Terms(amount=17200, payer="seller")


def submit(lab, message):
    recognized = lab.apply(message)
    assert recognized.status == "identified" and recognized.result is None
    return lab.apply(Choice(action="review", revision=recognized.revision))


def test_policy_revoke_replay_expiry_and_replacement():
    lab = SimulatedBoundary(clock=lambda: now[0])
    now = [0]
    pending = submit(lab, msg(lab.read().revision))
    assert pending.status == "pending"
    changed = lab.apply(
        Configure(
            action="configure",
            revision=pending.revision,
            minimum=16000,
            shipping=1500,
            fee=0,
            rate=0,
            cap=None,
        )
    )
    assert changed.history[1].action == "invalidated"
    with pytest.raises(Conflict):
        lab.apply(Choice(action="approve", revision=pending.revision))
    with pytest.raises(Conflict):
        lab.apply(msg(changed.revision))
    blocked = submit(lab, msg(changed.revision, mid="two"))
    assert blocked.status == "blocked" and blocked.result.net_fen == 15700
    with pytest.raises(Conflict):
        lab.apply(Choice(action="approve", revision=blocked.revision))
    new = submit(lab, msg(blocked.revision, "175包邮", "three"))
    last = submit(lab, msg(new.revision, "180包邮", "four"))
    assert [e.action for e in last.history[:3]] == ["pending", "identified", "superseded"]
    now[0] = 300
    with pytest.raises(Conflict):
        lab.apply(Choice(action="approve", revision=last.revision))
    assert lab.read().status == "expired"


def test_concurrent_messages_and_approvals():
    lab = SimulatedBoundary()

    def attempt(cmd):
        try:
            return lab.apply(cmd).status
        except Conflict:
            return None

    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(attempt, [msg(lab.read().revision)] * 16)).count("identified") == 1
        rev = lab.apply(Choice(action="review", revision=lab.read().revision)).revision
        commands = [Choice(action=a, revision=rev) for a in ["approve", "reject"] * 10]
        results = list(pool.map(attempt, commands))
        assert results.count(None) == 19
        assert len(lab.read().history) == 3


def test_isolated_http():
    base = "http://" + HOST
    with TestClient(create_demo(), base_url=base) as client:
        path = "/api/pricing/lab"
        rev = client.get(path).json()["revision"]
        payload = msg(rev).model_dump()
        assert client.post(path, json=payload).status_code == 403
        client.headers["origin"] = base
        assert client.post(path, json={**payload, "minimum": 0}).status_code == 422
        state = client.post(path, json=payload).json()
        assert state["status"] == "identified"
        assert (
            client.post(path, json=dict(action="approve", revision=state["revision"])).status_code
            == 409
        )
        state = client.post(path, json=dict(action="review", revision=state["revision"])).json()
        assert state["status"] == "pending"
        assert client.post(path, json=payload).status_code == 409
        response = client.post(path, json=dict(action="reject", revision=state["revision"]))
        assert response.json()["status"] == "rejected"
        assert client.get("/api/sessions").status_code == 404
        assert client.get(path, headers={"host": "example.org"}).status_code == 403


def act(lab, action):
    return lab.apply(Choice(action=action, revision=lab.read().revision))


def test_shipping_question_and_provenance():
    from monitor.bargaining import is_bargain

    lab = SimulatedBoundary()

    def incoming(text, mid):
        return lab.apply(msg(lab.read().revision, text, mid))

    assert act(lab, "sample100").policy.list_fen == 10000
    question = "页面写着包邮，偏远地区也是吗？"
    assert is_bargain(question)
    shipping = incoming(question, "q")
    assert shipping.status == "shipping_question" and not shipping.terms
    with pytest.raises(Conflict):
        act(lab, "review")
    offer = incoming("80包邮可以吗？", "a")
    assert offer.terms == Terms(amount=8000, payer="seller") and offer.history[0].source == "buyer"
    assert offer.result is None and offer.status == "identified"
    with pytest.raises(Conflict):
        act(lab, "approve")
    reference = "那就按你上一条说的价。"
    assert incoming(reference, "b").terms is None
    seller = act(lab, "seller90")
    quoted = incoming(reference, "c")
    assert quoted.terms == Terms(amount=9000, payer="seller")
    assert quoted.history[0].evidence_seq == seller.history[0].sequence
    assert quoted.history[0].source == "reference" and quoted.result is None
    assert incoming(reference, "d").status == "clarify"
    act(lab, "seller90")
    act(lab, "sample100")
    assert not incoming(reference, "e").terms


def test_restart_takeover_and_no_reuse(tmp_path):
    db = tmp_path / "test.db"
    lab = SimulatedBoundary(database=db)
    pending = submit(lab, msg(lab.read().revision))
    resumed = SimulatedBoundary(database=db)
    assert resumed.read() == pending
    approved = act(resumed, "approve")
    assert lab.read() == approved
    with pytest.raises(Conflict):
        lab.apply(Choice(action="approve", revision=pending.revision))
    with pytest.raises(Conflict):
        lab.apply(msg(approved.revision))
    assert lab.read() == approved
    current = submit(lab, msg(approved.revision, mid="second"))
    manual = act(resumed, "takeover")
    assert manual.history[1].action == "invalidated"
    assert SimulatedBoundary(database=db).read().status == "takeover"
    with pytest.raises(Conflict):
        lab.apply(msg(manual.revision, mid="third"))
    with pytest.raises(Conflict):
        act(lab, "approve")
    act(lab, "resume")
    with pytest.raises(Conflict):
        lab.apply(Choice(action="approve", revision=current.revision))
    with pytest.raises(Conflict):
        act(lab, "review")
    assert submit(lab, msg(lab.read().revision, mid="third")).status == "pending"


def test_database_failure_atomic(tmp_path):
    import sqlite3

    db = tmp_path / "test.db"
    lab = SimulatedBoundary(database=db)
    pending = submit(lab, msg(lab.read().revision))
    with sqlite3.connect(db) as con:
        con.execute("""CREATE TRIGGER fail BEFORE INSERT ON events WHEN NEW.seq=4
                       BEGIN SELECT RAISE(ABORT,'simulated write failure'); END""")
    incoming = msg(pending.revision, "180包邮", "two")
    with pytest.raises(sqlite3.IntegrityError):
        lab.apply(incoming)
    assert SimulatedBoundary(database=db).read() == pending
    with sqlite3.connect(db) as con:
        con.execute("DROP TRIGGER fail")
    assert lab.apply(incoming).status == "identified"


def test_two_connections_and_restart_expiry(tmp_path):
    now = [1000]
    db = tmp_path / "test.db"
    a, b = [SimulatedBoundary(clock=lambda: now[0], database=db) for _ in range(2)]
    p = submit(a, msg(a.read().revision))

    def decide_once(lab):
        try:
            return lab.apply(Choice(action="approve", revision=p.revision)).status
        except Conflict:
            return "conflict"

    with ThreadPoolExecutor(2) as executor:
        assert sorted(executor.map(decide_once, [a, b])) == ["approved", "conflict"]
    act(a, "sample100")
    act(b, "seller90")
    now[0] += 301
    assert a.apply(msg(b.read().revision, "那就按你上一条说的价。", "r")).terms is None
    pending = submit(a, msg(a.read().revision, "80包邮", "s"))
    now[0] += 300
    c = SimulatedBoundary(clock=lambda: now[0], database=db)
    with pytest.raises(Conflict):
        c.apply(Choice(action="approve", revision=pending.revision))
    assert c.read().status == "expired"


def test_replay_after_restart_and_bad_amount(tmp_path):
    import sqlite3

    from scripts.replay_deals import replay

    db = tmp_path / "deals.db"
    lab = SimulatedBoundary(database=db)
    act(lab, "sample100")
    act(lab, "seller90")
    submit(lab, msg(lab.read().revision, "那就按你上一条说的价。"))
    approved = act(lab, "approve")
    again = SimulatedBoundary(database=db)
    assert again.read() == approved
    assert replay(db) == approved.history[0].sequence
    with sqlite3.connect(db) as conn:
        conn.execute(
            "UPDATE events SET data=json_set(data,'$.result.net_fen',1) WHERE seq=?",
            (approved.history[0].sequence,),
        )
    with pytest.raises(ValueError, match="金额"):
        replay(db)


def test_frozen_cases():
    from scripts.deal_bench import compare

    rows = compare()
    assert len(rows) == 30
    assert all(row[1] == row[-1] for row in rows)
    for text in [
        "一百七包邮",
        "一百六十元包邮再减十元",
        "我付运费，出价165元或160元",
        "180元包邮能卖不送电池",
    ]:
        assert offline(text) is None
