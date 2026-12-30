"""多买家议价台账。SQLite 是唯一事实来源，供 MCP 服务和店主确认页共用。

每个「买家 + 商品」是一条独立会话，状态规则沿用 SimulatedBoundary。
只记录与判定，不发送消息，不修改平台价格。
"""

import re
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from difflib import get_close_matches
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from agent.deal_authority import AuthorityCheck
from agent.deal_lab import (
    Choice,
    Configure,
    Conflict,
    Entry,
    Message,
    Quote,
    Reading,
    SimulatedBoundary,
    Terms,
    View,
    evaluate,
)
from agent.deal_model import Answer, HostReader
from agent.deal_port import Gateway
from agent.pricing import Policy

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS items (item_id TEXT PRIMARY KEY, title TEXT NOT NULL, "
    "policy TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS threads (id INTEGER PRIMARY KEY, buyer TEXT NOT NULL, "
    "item_id TEXT NOT NULL REFERENCES items, UNIQUE (buyer, item_id))",
    "CREATE TABLE IF NOT EXISTS events (thread INTEGER NOT NULL, seq INTEGER NOT NULL, "
    "data TEXT NOT NULL, PRIMARY KEY (thread, seq))",
    "CREATE TABLE IF NOT EXISTS messages (thread INTEGER NOT NULL, mid TEXT NOT NULL, "
    "text TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY (thread, mid))",
    "CREATE TABLE IF NOT EXISTS notes (thread INTEGER NOT NULL, seq INTEGER NOT NULL, "
    "note TEXT NOT NULL, PRIMARY KEY (thread, seq))",
    "CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value INTEGER NOT NULL)",
    # 手里还有几件。没有记录表示店主没有登记库存，不限制。
    "CREATE TABLE IF NOT EXISTS stock (item_id TEXT PRIMARY KEY REFERENCES items, "
    "on_hand INTEGER NOT NULL CHECK (on_hand >= 0))",
    # 每次批准占住一件。status 为 held、sold、released 或 replaced，到期不改写，按时间判断。
    "CREATE TABLE IF NOT EXISTS holds (thread INTEGER NOT NULL, seq INTEGER NOT NULL, "
    "at REAL NOT NULL, status TEXT NOT NULL, PRIMARY KEY (thread, seq))",
    "CREATE UNIQUE INDEX IF NOT EXISTS one_hold ON holds (thread) WHERE status='held'",
)
LIFETIMES = (5, 30, 120)  # 分钟
APPROVAL_SECONDS = 86400.0  # 批准只管当前这一笔，隔天要重新申请
_ITEM_ID = re.compile(r"[a-z0-9_-]{1,32}")

LABELS = {
    "idle": "还没有报价",
    "identified": "已识别报价，尚未申请审批",
    "shipping_question": "买家在问运费",
    "withdrawn": "买家已撤回",
    "takeover": "店主已接管",
    "resume": "店主已恢复，等待新消息",
    "seller_quote": "店主已还价",
    "pending": "等待店主确认",
    "blocked": "低于店主底线，已拦下",
    "clarify": "条件不清楚，需要问买家",
    "configured": "店主改过规则，需要买家重新报价",
    "expired": "审批已过期",
    "invalidated": "旧报价已失效",
    "superseded": "已被新消息替代",
    "approved": "店主已批准",
    "rejected": "店主已拒绝",
}


HOLD_LABELS = {
    "sold": "已卖出",
    "released": "店主已取消这笔，货已放回",
    "expired": "批准已超过一天，货已放回",
    "short": "库存不够，这次批准暂不算数",
}


class OutOfStock(Conflict):
    """没有可以再答应的货。"""


class NotFound(Exception):
    """商品或会话不存在。"""


def clean_name(value: str) -> str:
    name = " ".join(value.split())
    if not 1 <= len(name) <= 64 or not name.isprintable():
        raise ValueError("买家名称需为 1 到 64 个可见字符")
    return name


def _minutes(db: sqlite3.Connection) -> int:
    row = db.execute("SELECT value FROM settings WHERE name='lifetime'").fetchone()
    return row[0] if row else LIFETIMES[0]


def _on_hand(db: sqlite3.Connection, item_id: str) -> int | None:
    row = db.execute("SELECT on_hand FROM stock WHERE item_id=?", (item_id,)).fetchone()
    return row[0] if row else None


def _holding(db: sqlite3.Connection, item_id: str, now: float) -> list[int]:
    """正占着货的会话，先批准的在前。电脑时间被调早时仍算占用，宁可少卖也不重复答应。"""
    rows = db.execute(
        "SELECT thread FROM holds JOIN threads ON threads.id=thread "
        "WHERE item_id=? AND status='held' AND ?<at+? ORDER BY at, thread",
        (item_id, now, APPROVAL_SECONDS),
    )
    return [r[0] for r in rows]


class DeskThread(SimulatedBoundary):
    """一条会话。每次操作新建实例，状态都在数据库里。"""

    def __init__(self, database: Path, thread: int, clock: Callable[[], float]) -> None:
        super().__init__(clock=clock, database=database)
        self.thread = thread
        self.session = f"thread-{thread}"
        self._text: str | None = None

    def apply(
        self, command: Message | Configure | Choice | Quote, reading: Reading | None = None
    ) -> View:
        self._text = command.text if isinstance(command, Message) else None
        return super().apply(command, reading)

    def _prepare(self, db: sqlite3.Connection) -> None:
        for statement in _SCHEMA:
            db.execute(statement)

    def _first_policy(self, db: sqlite3.Connection) -> Policy:
        row = db.execute(
            "SELECT policy FROM items JOIN threads USING (item_id) WHERE id=?", (self.thread,)
        ).fetchone()
        if row is None:
            raise NotFound
        return Policy.model_validate_json(row[0])

    def _last(self, db: sqlite3.Connection) -> Entry | None:
        row = db.execute(
            "SELECT data FROM events WHERE thread=? ORDER BY seq DESC LIMIT 1", (self.thread,)
        ).fetchone()
        return Entry.model_validate_json(row[0]) if row else None

    def _recent(self, db: sqlite3.Connection) -> list[Entry]:
        rows = db.execute(
            "SELECT data FROM events WHERE thread=? AND seq>0 ORDER BY seq DESC LIMIT 200",
            (self.thread,),
        )
        return [Entry.model_validate_json(r[0]) for r in rows]

    def _lifetime(self, db: sqlite3.Connection) -> float:
        return _minutes(db) * 60

    def _receive(self, db: sqlite3.Connection, mid: str) -> bool:
        assert self._text is not None
        return bool(
            db.execute(
                "INSERT OR IGNORE INTO messages VALUES (?,?,?,?)",
                (self.thread, mid, self._text, self.clock()),
            ).rowcount
        )

    def _save(self, db: sqlite3.Connection, entry: Entry) -> Entry:
        """库存与状态在同一事务里改动，两位买家不会同时占到最后一件。"""
        if entry.action in ("pending", "approved"):
            count = _on_hand(db, entry.policy.item_id)
            others = [
                t for t in _holding(db, entry.policy.item_id, self.clock()) if t != self.thread
            ]
            if count is not None and len(others) >= count:
                raise OutOfStock
        ended = {"approved": "replaced", "rejected": "released", "withdrawn": "released"}
        if entry.action in ended:
            db.execute(
                "UPDATE holds SET status=? WHERE thread=? AND status='held'",
                (ended[entry.action], self.thread),
            )
        if entry.action == "approved":
            db.execute(
                "INSERT INTO holds VALUES (?,?,?,'held')",
                (self.thread, entry.sequence, entry.created_at),
            )
        db.execute(
            "INSERT INTO events VALUES (?,?,?)",
            (self.thread, entry.sequence, entry.model_dump_json()),
        )
        return entry

    def _current(self, db: sqlite3.Connection) -> Entry:
        entry = super()._current(db)
        policy = self._first_policy(db)
        if entry.policy == policy:
            return entry
        # 店主改了商品规则。在同一事务里作废旧条件，旧批准不能用到新规则上。
        if entry.action in ("pending", "identified", "seller_quote"):
            entry = self._step(db, entry, "invalidated")
        return self._save(
            db,
            Entry(
                sequence=entry.sequence + 1,
                revision=uuid4().hex,
                policy=policy,
                created_at=self.clock(),
                action="takeover" if entry.action == "takeover" else "configured",
            ),
        )


class DealDesk:
    def __init__(self, database: Path, clock: Callable[[], float] = time.time) -> None:
        self.database = database
        self.clock = clock
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            first = not db.execute("SELECT 1 FROM sqlite_master WHERE name='holds'").fetchone()
            for statement in _SCHEMA:
                db.execute(statement)
            if first:
                # 升级前已批准且仍有效的，补上占用。
                db.execute(
                    "INSERT INTO holds SELECT thread,max(seq),json_extract(data,'$.created_at'),"
                    "'held' FROM events GROUP BY thread HAVING json_extract(data,'$.action')="
                    "'approved' AND json_extract(data,'$.created_at')>?",
                    (clock() - APPROVAL_SECONDS,),
                )

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.database)) as db, db:
            yield db

    # ---------------------------------------------------------------- 店主端
    def save_item(
        self,
        item_id: str,
        title: str,
        *,
        price: int,
        minimum: int,
        shipping: int,
        fee: int = 0,
        rate: int = 0,
        cap: int | None = None,
        stock: int | None = None,
    ) -> None:
        """新增商品或修改规则，金额为分，费率为万分比。规则有变时版本加一，旧审批随之失效。

        stock 只在新增时使用。已有商品的件数用 set_stock 修改，避免改价时误改库存。
        """
        if not _ITEM_ID.fullmatch(item_id) or not 1 <= len(title.strip()) <= 60:
            raise ValueError("商品编号只能用小写字母、数字、- 和 _，名称不超过 60 字")
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT policy FROM items WHERE item_id=?", (item_id,)).fetchone()
            old = Policy.model_validate_json(row[0]) if row else None
            if old and stock is not None:
                raise ValueError("这个编号已经有商品，请直接修改那件商品")
            policy = Policy(
                item_id=item_id,
                version=old.version if old else 1,
                mode="review",
                list_fen=price,
                min_net_fen=minimum,
                shipping_fen=shipping,
                fee_fen=fee,
                rate_bp=rate,
                cap_fen=cap,
            )
            if old and old != policy:
                policy = policy.model_copy(update={"version": old.version + 1})
            db.execute(
                "INSERT INTO items VALUES (?,?,?) ON CONFLICT (item_id) "
                "DO UPDATE SET title=excluded.title, policy=excluded.policy",
                (item_id, title.strip(), policy.model_dump_json()),
            )
            if stock is not None:
                db.execute("INSERT INTO stock VALUES (?,?)", (item_id, stock))

    def set_stock(self, item_id: str, count: int | None, was: int | None) -> None:
        """店主修改手里的件数，None 表示不限制。was 是店主看到的旧数，对不上就不改。"""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM items WHERE item_id=?", (item_id,)).fetchone():
                raise NotFound
            if _on_hand(db, item_id) != was:
                raise Conflict
            db.execute("DELETE FROM stock WHERE item_id=?", (item_id,))
            if count is not None:
                db.execute("INSERT INTO stock VALUES (?,?)", (item_id, count))

    def stock(self, item_id: str) -> dict[str, int | None]:
        """on_hand 是手里的件数，held 是已留给买家的，available 是还能答应的。"""
        with self._db() as db:
            count = _on_hand(db, item_id)
            held = len(_holding(db, item_id, self.clock()))
        return {
            "on_hand": count,
            "held": held,
            "available": None if count is None else max(0, count - held),
        }

    def settle(self, thread: int, hold: int, action: Literal["sold", "released"]) -> dict[str, Any]:
        """店主确认一次批准的结果。卖出减一件，取消则放回。同一次批准只能处理一次。"""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute(
                "UPDATE holds SET status=? WHERE thread=? AND seq=? AND status='held'",
                (action, thread, hold),
            ).rowcount
            if not changed:
                raise Conflict
            if action == "sold":
                [item_id] = db.execute(
                    "SELECT item_id FROM threads WHERE id=?", (thread,)
                ).fetchone()
                count = _on_hand(db, item_id)
                if count == 0:
                    raise OutOfStock
                db.execute("UPDATE stock SET on_hand=on_hand-1 WHERE item_id=?", (item_id,))
        return self.status(thread)

    def lifetime(self) -> int:
        """报价等待店主确认的有效期，单位分钟。默认 5 分钟，只有店主能改。"""
        with self._db() as db:
            return _minutes(db)

    def set_lifetime(self, minutes: int) -> None:
        """只影响之后登记的报价，已有报价的到期时间不变。"""
        if minutes not in LIFETIMES:
            raise ValueError("有效期只能选 5、30 或 120 分钟")
        with self._db() as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES ('lifetime',?)", (minutes,))

    async def decide(
        self,
        thread: int,
        revision: str,
        action: Literal["approve", "reject", "takeover", "resume"],
        note: str = "",
    ) -> dict[str, Any]:
        """店主本人的决定。MCP 服务不提供这个入口。"""
        lab = self._open(thread)
        view = await Gateway(lab, AuthorityCheck()).apply(Choice(action=action, revision=revision))
        if note.strip():
            with self._db() as db:
                db.execute(
                    "INSERT OR REPLACE INTO notes VALUES (?,?,?)",
                    (thread, view.history[0].sequence, note.strip()[:200]),
                )
        return self.describe(thread, view)

    async def quote(self, thread: int, revision: str, terms: Terms) -> dict[str, Any]:
        view = await Gateway(self._open(thread), AuthorityCheck()).apply(
            Quote(action="quote", revision=revision, terms=terms)
        )
        return self.describe(thread, view)

    # ---------------------------------------------------------------- 双方可用
    def items(self) -> list[tuple[str, str, Policy]]:
        with self._db() as db:
            rows = db.execute("SELECT item_id,title,policy FROM items ORDER BY item_id").fetchall()
        return [(i, title, Policy.model_validate_json(p)) for i, title, p in rows]

    def find(self, buyer: str, item_id: str) -> int | None:
        with self._db() as db:
            row = db.execute(
                "SELECT id FROM threads WHERE buyer=? AND item_id=?", (clean_name(buyer), item_id)
            ).fetchone()
        return row[0] if row else None

    async def record(
        self,
        buyer: str,
        item_id: str,
        text: str,
        *,
        message_id: str | None = None,
        answer: Answer | None = None,
    ) -> dict[str, Any]:
        """登记买家原话并识别报价。识别不产生审批。"""
        name = clean_name(buyer)
        with self._db() as db:
            if not db.execute("SELECT 1 FROM items WHERE item_id=?", (item_id,)).fetchone():
                raise NotFound
            db.execute(
                "INSERT OR IGNORE INTO threads (buyer,item_id) VALUES (?,?)", (name, item_id)
            )
        thread = self.find(name, item_id)
        assert thread is not None
        lab = self._open(thread)
        view = lab.read()
        texts = self._texts(thread)
        if message_id is None:
            # 客户端重试时常会重复登记。最新消息原样再来一次，不作废当前状态。
            # 已过期或规则变过的报价除外，那时重新登记就是要重新申请。
            latest = view.history[0].message_id if view.history else None
            repeated = (
                self._usable(thread, view) or view.status in ("identified", "pending", "clarify")
            ) and (latest is not None and texts.get(latest) == text)
        else:
            repeated = texts.get(message_id) == text
        if repeated:
            return self.describe(thread, view) | {"already_recorded": True}
        gate = Gateway(lab, AuthorityCheck(), reader=HostReader(answer) if answer else None)
        view = await gate.apply(
            Message(
                action="message",
                revision=view.revision,
                message_id=message_id or uuid4().hex,
                text=text,
            )
        )
        return self.describe(thread, view)

    async def request(self, thread: int, revision: str) -> dict[str, Any]:
        """校验底线并提交店主确认。"""
        gate = Gateway(self._open(thread), AuthorityCheck())
        return self.describe(thread, await gate.apply(Choice(action="review", revision=revision)))

    def status(self, thread: int) -> dict[str, Any]:
        return self.describe(thread, self._open(thread).read())

    def overview(self) -> list[dict[str, Any]]:
        """全部会话的当前状态，最近有动静的在前。"""
        with self._db() as db:
            ids = [r[0] for r in db.execute("SELECT id FROM threads")]
        found = [self.status(i) for i in ids]
        return sorted(found, key=lambda row: row["updated_at"], reverse=True)

    def buyers(self, like: str = "") -> list[str]:
        with self._db() as db:
            rows = db.execute("SELECT DISTINCT buyer FROM threads ORDER BY buyer").fetchall()
        names = [r[0] for r in rows]
        close = get_close_matches(like, names, n=5)
        return [n for n in names if like.casefold() in n.casefold() or n in close]

    def timeline(self, buyer: str) -> list[dict[str, Any]]:
        """某个买家在每件商品上说过什么、报过多少、最后怎样。"""
        with self._db() as db:
            ids = [
                r[0]
                for r in db.execute(
                    "SELECT id FROM threads WHERE buyer=? ORDER BY id", (clean_name(buyer),)
                )
            ]
        result = []
        for thread in ids:
            view = self._open(thread).read()
            texts, notes = self._texts(thread), self._notes(thread)
            steps: list[dict[str, Any]] = []
            by_message: dict[str, dict[str, Any]] = {}
            for entry in reversed(view.history):
                if entry.action == "seller_quote" and entry.terms:
                    steps.append(self._offer(entry) | {"who": "店主还价", "at": entry.created_at})
                elif entry.message_id and entry.source != "seller":
                    step = by_message.get(entry.message_id)
                    if step is None:
                        step = {
                            "who": "买家",
                            "at": entry.created_at,
                            "text": texts.get(entry.message_id, ""),
                        }
                        by_message[entry.message_id] = step
                        steps.append(step)
                    step |= self._offer(entry) | {"outcome": LABELS[entry.action]}
                    if entry.sequence in notes:
                        step["owner_note"] = notes[entry.sequence]
            result.append(self.describe(thread, view) | {"steps": steps[-20:]})
        return result

    def decisions(self, item_id: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        """店主以往的批准与拒绝，新的在前。"""
        with self._db() as db:
            rows = db.execute(
                "SELECT buyer,item_id,thread,seq,data,note FROM events "
                "JOIN threads ON threads.id=thread LEFT JOIN notes USING (thread,seq) "
                "WHERE json_extract(data,'$.action') IN ('approved','rejected') "
                "AND (? IS NULL OR item_id=?) "
                "ORDER BY json_extract(data,'$.created_at') DESC LIMIT ?",
                (item_id, item_id, limit),
            ).fetchall()
        found = []
        for buyer, item, _thread, _seq, data, note in rows:
            entry = Entry.model_validate_json(data)
            found.append(
                self._offer(entry)
                | {
                    "buyer": buyer,
                    "item_id": item,
                    "decision": entry.action,
                    "at": entry.created_at,
                    "minimum_then": entry.policy.min_net_fen,
                    "owner_note": note,
                }
            )
        return found

    # ---------------------------------------------------------------- 内部
    def _open(self, thread: int) -> DeskThread:
        with self._db() as db:
            if not db.execute("SELECT 1 FROM threads WHERE id=?", (thread,)).fetchone():
                raise NotFound
        return DeskThread(self.database, thread, self.clock)

    def _texts(self, thread: int) -> dict[str, str]:
        with self._db() as db:
            return dict(db.execute("SELECT mid,text FROM messages WHERE thread=?", (thread,)))

    def _notes(self, thread: int) -> dict[int, str]:
        with self._db() as db:
            return dict(db.execute("SELECT seq,note FROM notes WHERE thread=?", (thread,)))

    def _usable(self, thread: int, view: View) -> bool:
        age = self.clock() - view.history[0].created_at if view.history else 0
        hold = self._hold(thread) if view.status == "approved" else None
        return bool(hold and hold["state"] == "active" and age >= 0)

    def _hold(self, thread: int) -> dict[str, Any] | None:
        """最近一次批准占住的那一件现在怎样。"""
        with self._db() as db:
            row = db.execute(
                "SELECT seq,at,holds.status,item_id,data FROM holds JOIN events USING (thread,seq) "
                "JOIN threads ON threads.id=thread WHERE thread=? ORDER BY seq DESC LIMIT 1",
                (thread,),
            ).fetchone()
            if row is None:
                return None
            seq, at, state, item_id, data = row
            if state == "held":
                queue, count = _holding(db, item_id, self.clock()), _on_hand(db, item_id)
                if thread not in queue:
                    state = "expired"
                elif count is not None and queue.index(thread) >= count:
                    state = "short"  # 店主把件数改少了，先批准的优先
                else:
                    state = "active"
        return self._offer(Entry.model_validate_json(data)) | {
            "id": seq,
            "state": state,
            "at": at,
            "until": at + APPROVAL_SECONDS,
        }

    @staticmethod
    def _offer(entry: Entry) -> dict[str, Any]:
        if not entry.terms:
            return {}
        result = evaluate(entry.policy, entry.message_id or "quote", entry.terms)
        return {
            "offer": entry.terms.amount,
            "shipping_paid_by": entry.terms.payer,
            "net": result.net_fen,
            "platform_fee": result.platform_fee_fen,
        }

    def describe(self, thread: int, view: View) -> dict[str, Any]:
        with self._db() as db:
            buyer, title = db.execute(
                "SELECT buyer,title FROM threads JOIN items USING (item_id) WHERE id=?", (thread,)
            ).fetchone()
        last = view.history[0] if view.history else None
        # 批准之后买家再说话，状态会变。上一次决定单独给出，避免看起来像没批过。
        decided = next((e for e in view.history if e.action in ("approved", "rejected")), None)
        earlier = None
        if decided and decided is not last:
            earlier = self._offer(decided) | {
                "decision": decided.action,
                "at": decided.created_at,
                "owner_note": self._notes(thread).get(decided.sequence),
            }
        text = self._texts(thread).get(last.message_id) if last and last.message_id else None
        hold, stock = self._hold(thread), self.stock(view.policy.item_id)
        label = LABELS[view.status]
        if view.status == "approved" and hold:
            label = HOLD_LABELS.get(hold["state"], label)
        free = stock["available"]
        mine = hold is not None and hold["state"] == "active"
        return {
            "thread": thread,
            "buyer": buyer,
            "item_id": view.policy.item_id,
            "title": title,
            "status": view.status,
            "label": label,
            "usable": self._usable(thread, view),
            "hold": hold,
            "stock": stock,
            "in_stock": free is None or free > 0 or mine,
            "revision": view.revision,
            "updated_at": last.created_at if last else 0.0,
            "expires_at": last.expires if last else None,
            "text": text,
            "read_by": last.reader if last else None,
            "evidence": last.quote if last else None,
            "list": view.policy.list_fen,
            "minimum": view.policy.min_net_fen,
            "earlier": earlier,
            "floor": view.result.counter_floor_fen if view.result else None,
        } | (self._offer(last) if last else {})


__all__ = ["Conflict", "DealDesk", "NotFound", "OutOfStock"]
