"""复杂表达识别对照。默认用假模型检查流程，--source real 才会调用真实模型。"""

import argparse
import asyncio
import json
import time
from collections.abc import Sequence
from pathlib import Path

from agent.deal_lab import Message, SimulatedBoundary
from agent.deal_model import LLMReader, Reader
from agent.deal_port import Gateway, LocalCheck
from agent.llm import ChatTurn, LLMClient
from deal_readers import SOURCES, make_reader

STATUS = {
    "identified": "offer",
    "withdrawn": "withdraw",
    "shipping_question": "shipping_question",
    "clarify": "unclear",
}


class Recorder:
    """原样转发并留下模型回答，便于核查。失败只记错误类型，不记可能含密钥的内容。"""

    def __init__(self, client: LLMClient) -> None:
        self.client = client
        self.raw: str | None = None
        self.seconds: float | None = None

    async def complete(self, *, system: str, turns: Sequence[ChatTurn]) -> str:
        started = time.perf_counter()
        try:
            self.raw = await self.client.complete(system=system, turns=turns)
        except Exception as exc:
            self.raw = f"<{type(exc).__name__}>"
            raise
        finally:
            self.seconds = round(time.perf_counter() - started, 2)
        return self.raw


async def classify(text: str, reader: Reader | None) -> tuple[list[object], str | None]:
    lab = SimulatedBoundary()
    gate = Gateway(lab, LocalCheck(), reader=reader, read_timeout=20)
    view = await gate.apply(
        Message(action="message", text=text, message_id="m", revision=lab.read().revision)
    )
    got: list[object] = [STATUS[view.status]]
    if view.terms:
        got += [view.terms.amount, view.terms.payer]
    return got, view.history[0].reader


async def main(source: str, group: str, save: Path | None) -> None:
    path = Path(__file__).with_name(f"deal_model_{group}.json")
    rows = json.loads(path.read_text(encoding="utf8"))
    reader = make_reader(source)
    recorder = None
    if isinstance(reader, LLMReader):
        recorder = Recorder(reader.client)
        reader = LLMReader(recorder, reader.name)
    log = []
    right = wrong_offer = down = 0
    for name, text, *expected in rows:
        if recorder:
            recorder.raw = recorder.seconds = None
        got, how = await classify(text, reader)
        log.append(
            dict(
                id=name,
                text=text,
                expected=expected,
                got=got,
                reader=how,
                raw=recorder.raw if recorder else None,
                seconds=recorder.seconds if recorder else None,
            )
        )
        right += got == expected
        wrong_offer += got[0] == "offer" and got != expected
        down += how == "model_unavailable"
        if got != expected:
            print(name, got, "应为", expected, how)
    if save:
        body = dict(model=reader.name if reader else "仅规则", cases=path.name, rows=log)
        with save.open("x", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(body, ensure_ascii=False, indent=1) + "\n")
    print(
        f"{reader.name if reader else '仅规则'}：{right}/{len(rows)} 符合，"
        f"误识别为报价 {wrong_offer}，模型不可用 {down}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=SOURCES, default="fake")
    parser.add_argument("--group", choices=("cases", "hold"), default="cases")
    parser.add_argument("--save", type=Path, help="保存原始回答，不覆盖已有文件")
    args = parser.parse_args()
    asyncio.run(main(args.source, args.group, args.save))
