"""单店、单件、本地模拟。无发送、账户或平台依赖。"""

import re
import sqlite3
import time
import unicodedata
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Literal
from uuid import uuid4

from pydantic import Field

from agent.pricing import Offer, Policy, Rate, Result, Snapshot, decide


class Terms(Snapshot):
    amount: int = Field(gt=0, le=999999999)
    payer: Literal["buyer", "seller"]


class Reading(Snapshot):
    """规则之外的识别结果。只描述买家意图，不含任何审批信息。"""

    intent: Literal["offer", "shipping_question", "withdraw", "unclear"]
    reader: Literal["model", "model_rejected", "model_unavailable"]
    terms: Terms | None = None
    quote: str | None = None


_QUOTE = re.compile(
    r"(?:这个)?(?:我出|出价|出|给你)?(?:一件|一个|1件)?[¥￥]?"
    r"([1-9][0-9]{0,6}|0)(?:\.([0-9]{1,2}))?元?[,，]?"
    r"(包邮|含邮|运费我付|我付运费|运费到付)(?:,?(?:现在拍|今天拍|可以吗|行吗|能出吗|能卖不))?[?。!]*"
)


def fold(text: str) -> str:
    """只折叠全角 ASCII。兼容归一化会把 18² 等不明确表达拼成金额。"""
    return "".join(chr(ord(c) - 0xFEE0) if "！" <= c <= "～" else c for c in text).strip()


def offline(text: str) -> Terms | None:
    """只识别完整匹配的单件报价。拒绝数字拼接、多个金额、否定句及缺失条件。"""
    normalized = fold(text)
    if re.search(r"[\d.]\s+[\d.]", normalized):
        return None
    compact = re.sub(r"[ \t]+", "", normalized)
    # 仅接受有明确单位、位数完整的中文百元报价，拒绝「一百七」等省略表达。
    cn = re.fullmatch(r"([一二三四五六七八九])百([一二三四五六七八九])十元(包邮|含邮)", compact)
    if cn:
        digits = "零一二三四五六七八九"
        return Terms(
            amount=digits.index(cn[1]) * 10000 + digits.index(cn[2]) * 1000, payer="seller"
        )
    front = re.fullmatch(r"我付运费,出价([0-9]+(?:\.[0-9]{1,2})?元?)", compact)
    if front:
        compact = front[1] + "我付运费"
    match = _QUOTE.fullmatch(compact)
    if not match:
        return None
    whole, fraction, shipping = match.groups()
    amount = int(whole) * 100 + int((fraction or "").ljust(2, "0"))
    if not amount:
        return None
    return Terms(amount=amount, payer="seller" if shipping in ("包邮", "含邮") else "buyer")


def rule_intent(text: str) -> Literal["reference", "withdraw", "shipping_question"] | None:
    """固定说法。命中后不需要模型。"""
    text = unicodedata.normalize("NFKC", text).strip()
    if text.rstrip("。!") == "那就按你上一条说的价":
        return "reference"
    if text.rstrip("。!") in ("我撤销出价", "撤回报价", "取消出价", "我不买了"):
        return "withdraw"
    if text.rstrip("?。") in (
        "页面写着包邮,偏远地区也是吗",
        "包邮吗",
        "偏远地区包邮吗",
    ) or re.fullmatch(r"(?:新疆|西藏|海南|内蒙古|偏远地区)也?包邮吗[?。]?", text):
        return "shipping_question"
    return None


class Message(Snapshot):
    action: Literal["message"]
    revision: str
    message_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    text: str = Field(max_length=300)


class Configure(Snapshot):
    action: Literal["configure"]
    revision: str
    shipping: int = Field(ge=0, le=999999999)
    minimum: int = Field(gt=0, le=999999999)
    fee: int = Field(ge=0, le=999999999)
    rate: Rate  # 必填，避免漏传时把费率悄悄清零
    cap: int | None = Field(gt=0, le=999999999)


class Choice(Snapshot):
    action: Literal[
        "review", "approve", "reject", "takeover", "resume", "sample100", "keyboard", "seller90"
    ]
    revision: str


class Quote(Snapshot):
    """店主还价。只有店主端可以提交，买家说「按你上一条说的价」时引用。"""

    action: Literal["quote"]
    revision: str
    terms: Terms


class Entry(Snapshot):
    sequence: int
    revision: str
    policy: Policy
    created_at: float
    action: str
    message_id: str | None = None
    terms: Terms | None = None
    result: Result | None = None
    source: Literal["buyer", "seller", "reference", "none"] = "none"
    evidence_seq: int | None = None
    expires: float | None = None
    reader: Literal["rule", "model", "model_rejected", "model_unavailable"] | None = None
    quote: str | None = None


class View(Snapshot):
    revision: str
    policy: Policy
    status: str
    terms: Terms | None
    result: Result | None
    history: list[Entry]
    model: str | None = None


class Conflict(Exception):
    pass


def preset(sample: bool, version: int) -> Policy:
    return Policy(
        item_id="sample100" if sample else "keyboard",
        version=version,
        mode="review",
        list_fen=10000 if sample else 19900,
        min_net_fen=7000 if sample else 16000,
        shipping_fen=800 if sample else 1200,
        fee_fen=0,
    )


def evaluate(policy: Policy, mid: str, terms: Terms) -> Result:
    return decide(
        Offer(
            item_id=policy.item_id,
            session_id="demo",
            message_id=mid,
            state="auto",
            quantity=1,
            offer_fen=terms.amount,
            shipping_paid_by=terms.payer,
        ),
        policy,
    )


class SimulatedBoundary:
    """服务端事件日志是唯一状态源。同一数据库下用事务串行化版本比较与追加。

    子类可替换存储方法，状态规则保持一份。
    """

    session = "demo"

    def __init__(
        self,
        clock: Callable[[], float] = time.time,
        database: Path | None = None,
    ) -> None:
        self.clock = clock
        self.database = database
        self.lock = Lock()
        self.memory = None if database else sqlite3.connect(":memory:", check_same_thread=False)

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self.lock:
            if self.database:
                self.database.parent.mkdir(parents=True, exist_ok=True)
                db = sqlite3.connect(self.database)
            else:
                assert self.memory is not None
                db = self.memory
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    self._prepare(db)
                    if self._last(db) is None:
                        self._save(
                            db,
                            Entry(
                                sequence=0,
                                revision=uuid4().hex,
                                policy=self._first_policy(db),
                                created_at=self.clock(),
                                action="idle",
                            ),
                        )
                    yield db
            finally:
                if self.database:
                    db.close()

    def _prepare(self, db: sqlite3.Connection) -> None:
        db.execute(
            "CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, data TEXT NOT NULL)"
        )
        db.execute("CREATE TABLE IF NOT EXISTS received (mid TEXT PRIMARY KEY)")

    def _first_policy(self, db: sqlite3.Connection) -> Policy:
        return preset(False, 1)

    def _last(self, db: sqlite3.Connection) -> Entry | None:
        row = db.execute("SELECT data FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        return Entry.model_validate_json(row[0]) if row else None

    def _recent(self, db: sqlite3.Connection) -> list[Entry]:
        rows = db.execute("SELECT data FROM events WHERE seq>0 ORDER BY seq DESC LIMIT 20")
        return [Entry.model_validate_json(r[0]) for r in rows]

    def _lifetime(self, db: sqlite3.Connection) -> float:
        """报价识别后多久失效，单位秒。"""
        return 300

    def _receive(self, db: sqlite3.Connection, mid: str) -> bool:
        """登记消息标识，重复时返回 False。"""
        return bool(db.execute("INSERT OR IGNORE INTO received VALUES (?)", (mid,)).rowcount)

    def _save(self, db: sqlite3.Connection, entry: Entry) -> Entry:
        db.execute("INSERT INTO events VALUES (?,?)", (entry.sequence, entry.model_dump_json()))
        return entry

    def _current(self, db: sqlite3.Connection) -> Entry:
        entry = self._last(db)
        assert entry is not None
        if entry.expires is not None and not entry.created_at <= self.clock() < entry.expires:
            return self._step(db, entry, "expired")
        return entry

    def _step(
        self, db: sqlite3.Connection, prev: Entry, status: str, *, result: Result | None = None
    ) -> Entry:
        now = self.clock()
        return self._save(
            db,
            prev.model_copy(
                update=dict(
                    sequence=prev.sequence + 1,
                    revision=uuid4().hex,
                    created_at=now,
                    action=status,
                    result=result or prev.result,
                    expires=prev.expires if status == "pending" else None,
                )
            ),
        )

    def _view(self, db: sqlite3.Connection, last: Entry) -> View:
        return View(
            revision=last.revision,
            policy=last.policy,
            status=last.action,
            terms=last.terms,
            result=last.result,
            history=self._recent(db),
        )

    def read(self) -> View:
        with self._transaction() as db:
            return self._view(db, self._current(db))

    def apply(
        self, command: Message | Configure | Choice | Quote, reading: Reading | None = None
    ) -> View:
        terms = offline(command.text) if isinstance(command, Message) else None
        # 提取在锁外。对已经过期的请求保留过期事件，但不提交其他失败的修改。
        with self._transaction() as db:
            old = self._current(db)
            if command.revision == old.revision:
                new = self._advance(db, old, command, terms, reading)
                return self._view(db, new)
        raise Conflict

    def _advance(
        self,
        db: sqlite3.Connection,
        old: Entry,
        cmd: Message | Configure | Choice | Quote,
        terms: Terms | None,
        reading: Reading | None,
    ) -> Entry:
        action = cmd.action
        if (old.action == "takeover") != (action == "resume"):
            raise Conflict
        if action in ("review", "approve", "reject"):
            if not old.terms or not old.message_id:
                raise Conflict
            result = evaluate(old.policy, old.message_id, old.terms)
            if action == "review" and old.action == "identified":
                status = (
                    "pending"
                    if result.reason == "owner_confirmation"
                    else "blocked"
                    if result.decision == "block"
                    else "clarify"
                )
                return self._step(db, old, status, result=result)
            if (
                action in ("approve", "reject")
                and old.action == "pending"
                and old.result == result
                and result.reason == "owner_confirmation"
            ):
                return self._step(db, old, "approved" if action == "approve" else "rejected")
            raise Conflict

        policy = old.policy
        previous_seller = old if old.action == "seller_quote" else None
        if old.action in ("pending", "identified", "seller_quote"):
            old = self._step(db, old, "superseded" if isinstance(cmd, Message) else "invalidated")
        now = self.clock()

        def fresh(status: str) -> Entry:
            return Entry(
                sequence=old.sequence + 1,
                revision=uuid4().hex,
                policy=policy,
                created_at=now,
                action=status,
            )

        if isinstance(cmd, Message):
            if not self._receive(db, cmd.message_id):
                raise Conflict
            intent: str | None = rule_intent(cmd.text)
            evidence = None
            source = "buyer"
            reader: str | None = "rule" if terms or intent else None
            quote = None
            if not reader and reading:
                # 规则认不出时才采用模型结果，规则结论始终优先。
                terms, intent = reading.terms, reading.intent
                reader, quote = reading.reader, reading.quote
            if intent == "reference" and previous_seller:
                evidence = previous_seller.sequence
                terms = previous_seller.terms
                source = "reference"
            if terms:
                state = fresh("identified").model_copy(
                    update=dict(
                        terms=terms,
                        source=source,
                        evidence_seq=evidence,
                        expires=previous_seller.expires
                        if evidence and previous_seller
                        else now + self._lifetime(db),
                    )
                )
            elif intent == "withdraw":
                state = fresh("withdrawn")
            elif intent == "shipping_question":
                state = fresh("shipping_question")
            else:
                state = fresh("clarify")
            return self._save(
                db,
                state.model_copy(
                    update=dict(message_id=cmd.message_id, reader=reader, quote=quote)
                ),
            )
        if isinstance(cmd, Quote):
            return self._save(
                db,
                fresh("seller_quote").model_copy(
                    update=dict(terms=cmd.terms, source="seller", expires=now + self._lifetime(db))
                ),
            )
        if isinstance(cmd, Configure):
            policy = policy.model_copy(
                update=dict(
                    version=policy.version + 1,
                    shipping_fen=cmd.shipping,
                    min_net_fen=cmd.minimum,
                    fee_fen=cmd.fee,
                    rate_bp=cmd.rate,
                    cap_fen=cmd.cap,
                )
            )
            return self._save(db, fresh("configured"))
        if action in ("sample100", "keyboard"):
            policy = preset(action == "sample100", policy.version + 1)
            return self._save(db, fresh("configured"))
        if action == "seller90" and policy.item_id == "sample100":
            return self._save(
                db,
                fresh("seller_quote").model_copy(
                    update=dict(
                        terms=Terms(amount=9000, payer="seller"),
                        source="seller",
                        expires=now + self._lifetime(db),
                    )
                ),
            )
        if action in ("takeover", "resume"):
            return self._save(db, fresh(action))
        raise Conflict
