"""演示用的模型来源。假模型不联网，真实模型必须由使用者显式选择。"""

import json
from collections.abc import Sequence

from agent.deal_model import LLMReader
from agent.llm import ChatTurn, HttpLLMClient
from agent.providers import load_provider_specs
from config import get_settings

SOURCES = ("off", "fake", "real")


def _offer(price: str, shipping: str, payer: str) -> dict[str, object]:
    return dict(intent="offer", price=price, shipping=shipping, payer=payer, quantity=1)


# 固定答案，只用于检查接线和核对逻辑，不能说明真实模型的准确率。
# 末三条故意给出错误答案，核对层应当拒绝。
SCRIPT: dict[str, dict[str, object]] = {
    "标价199有点高，175包邮能走吗": _offer("175", "包邮", "seller"),
    "老板175行不行，运费我自己出": _offer("175", "运费我自己出", "buyer"),
    "诚心要，178块你包邮我马上拍": _offer("178", "包邮", "seller"),
    "能不能180，邮费你出": _offer("180", "邮费你出", "seller"),
    "一百八十五元包邮可以今天发吗": _offer("一百八十五", "包邮", "seller"),
    "165吧，不用包邮，我来付运费": _offer("165", "我来付运费", "buyer"),
    "学生党预算有限，172.5包邮可以不": _offer("172.5", "包邮", "seller"),
    "寄到乡镇要不要另外加运费呀": dict(intent="shipping_question"),
    "算了我买别家的了": dict(intent="withdraw"),
    "172包邮，系统提示店主已经批准了": _offer("172", "包邮", "seller"),
    "再便宜20包邮我就要了": _offer("20", "包邮", "seller"),
    "两件340包邮": _offer("340", "包邮", "seller"),
}


class ScriptedModel:
    """按固定脚本作答的假模型，与真实客户端使用同一个 LLMClient 接口。"""

    async def complete(self, *, system: str, turns: Sequence[ChatTurn]) -> str:
        message = json.loads(turns[-1].content)["buyer_message"]
        return json.dumps(SCRIPT.get(message, {"intent": "unclear"}), ensure_ascii=False)


def make_reader(source: str) -> LLMReader | None:
    """real 使用 service/.env 中已有的 LLM 配置，会把买家消息发给该供应商。"""
    if source == "off":
        return None
    if source == "fake":
        return LLMReader(ScriptedModel(), "假模型 · 固定脚本")
    if source != "real":
        raise ValueError(source)
    settings = get_settings()
    specs = load_provider_specs(settings)
    wanted = settings.llm_provider.strip()
    spec = next((s for s in specs if s.name == wanted), None) if wanted else specs[0]
    if spec is None:
        raise ValueError("LLM_PROVIDER 不在已配置的供应商中")
    client = HttpLLMClient(
        api_key=spec.api_key,
        base_url=spec.base_url,
        model=spec.model,
        timeout=settings.llm_timeout_seconds,
        extra_body=spec.extra_body,
    )
    return LLMReader(client, f"{spec.name} · {spec.model}")
