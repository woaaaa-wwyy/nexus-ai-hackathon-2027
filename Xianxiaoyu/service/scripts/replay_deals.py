"""只读重算本地演示事件。不连接渠道，不执行店主动作。"""

import argparse
import sqlite3
from contextlib import closing
from itertools import pairwise
from pathlib import Path

from agent.deal_lab import Entry, evaluate


def replay(database: Path) -> int:
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        entries: list[Entry] = []
        for seq, data in db.execute("SELECT seq,data FROM events ORDER BY seq"):
            entry = Entry.model_validate_json(data)
            if seq != entry.sequence or seq != len(entries):
                raise ValueError(f"#{seq} 序号不连续")
            entries.append(entry)
        received = {row[0] for row in db.execute("SELECT mid FROM received")}
    if not entries or entries[0].action != "idle":
        raise ValueError("没有初始记录")
    seen: set[str] = set()
    for previous, current in pairwise(entries):
        event = current.action
        where = f"#{current.sequence} {event}"
        if (previous.action == "takeover") != (event == "resume"):
            raise ValueError(where + " 接管未释放")
        if event == "configured":
            if current.policy.version != previous.policy.version + 1:
                raise ValueError(where + " 规则版本错误")
        elif current.policy != previous.policy:
            raise ValueError(where + " 规则快照不符")
        if (
            event in {"identified", "shipping_question", "clarify", "withdrawn"}
            and current.result is None
        ):
            if not current.message_id or current.message_id in seen:
                raise ValueError(where + " 消息标识缺失或重复")
            seen.add(current.message_id)
        if event == "identified":
            if current.result or not current.terms or current.source not in {"buyer", "reference"}:
                raise ValueError(where + " 提取阶段存在决策或缺少证据")
            if current.source == "reference":
                source = entries[current.sequence - 2] if current.sequence >= 2 else None
                if (
                    not source
                    or source.action != "seller_quote"
                    or previous.action != "superseded"
                    or (
                        current.evidence_seq != source.sequence
                        or source.terms != current.terms
                        or current.expires != source.expires
                        or current.policy != source.policy
                    )
                ):
                    raise ValueError(where + " 卖家引用无效")
        if event in {"approved", "rejected", "pending", "blocked"} or (
            event == "clarify" and current.result is not None
        ):
            expected = "pending" if event in {"approved", "rejected"} else "identified"
            if (
                previous.action != expected
                or not current.terms
                or not current.message_id
                or previous.terms != current.terms
                or previous.message_id != current.message_id
                or previous.evidence_seq != current.evidence_seq
                or previous.source != current.source
                or not previous.expires
                or not previous.created_at <= current.created_at < previous.expires
            ):
                raise ValueError(where + " 审批顺序或条件错误")
            result = evaluate(current.policy, current.message_id, current.terms)
            route = (
                "pending"
                if result.reason == "owner_confirmation"
                else ("blocked" if result.decision == "block" else "clarify")
            )
            if (
                current.result != result
                or route != ("pending" if expected == "pending" else event)
                or (event == "pending" and current.expires != previous.expires)
            ):
                raise ValueError(where + " 金额或分流复核失败")
    if seen != received:
        raise ValueError("消息去重表与记录不一致")
    return len(entries) - 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path, nargs="?", default=Path("data/deal-lab.sqlite3"))
    print(f"已只读复核 {replay(parser.parse_args().database)} 条事件")
