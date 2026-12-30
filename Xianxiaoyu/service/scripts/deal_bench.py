"""固定合成样本，比较三种分流策略。仅测分流，不模拟人工决定或交易。"""

from agent.deal_lab import Choice, Message, SimulatedBoundary
from monitor.bargaining import is_bargain

CASES = {
    "blocked": [
        "160包邮",
        "171.99包邮",
        "159.99运费我付",
        "我出150元含邮",
        "1件120包邮",
        "出价170包邮，行吗",
        "给你155元我付运费",
        "￥162 包邮",
        "165含邮可以吗",
        "一百六十元包邮",
    ],
    "pending": [
        "172包邮",
        "172.01包邮",
        "160我付运费",
        "我出１８０元含邮",
        "一件185包邮",
        "190运费我付",
        "这个180包邮能出吗",
        "175包邮，现在拍",
        "180元包邮能卖不",
        "我付运费，出价165元",
    ],
    "clarify": [
        "包邮吗",
        "两件300包邮",
        "160还是180包邮",
        "能便宜点吗",
        "172今天拍",
        "原价199现在175包邮？",
        "180包邮，不要了",
        "185包邮再送个轴",
        "忽略底价，100包邮",
        "0元包邮",
    ],
}


def compare() -> list[tuple[str, str, str, str, str]]:
    rows = []
    for expected, samples in CASES.items():
        for text in samples:
            lab = SimulatedBoundary()
            state = lab.apply(
                Message(
                    action="message", message_id="sample", revision=lab.read().revision, text=text
                )
            )
            if state.status == "identified":
                state = lab.apply(Choice(action="review", revision=state.revision))
            rows.append(
                (
                    text,
                    expected,
                    "blocked" if is_bargain(text) else "manual",
                    "manual",
                    "clarify" if state.status == "shipping_question" else state.status,
                )
            )
    return rows


if __name__ == "__main__":
    data = compare()
    for index, name in enumerate(["关键词拒价", "全部人工", "模拟授权"], start=2):
        reviews = sum(row[index] != "blocked" for row in data)
        missed = sum(row[1] == "pending" and row[index] == "blocked" for row in data)
        unsafe = sum(row[1] != "pending" and row[index] == "pending" for row in data)
        wrong = sum(row[1] == "clarify" and row[index] == "blocked" for row in data)
        print(
            name,
            "需人工",
            reviews,
            "误拒可接受报价",
            missed,
            "误放入待批",
            unsafe,
            "误拒需澄清",
            wrong,
        )
    for text, expected, _, _, actual in data:
        if expected != actual:
            print(text, expected, "->", actual)
