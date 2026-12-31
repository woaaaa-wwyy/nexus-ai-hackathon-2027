"""把议价审批接到 core.authority_gate。只能否决，不产生或执行商家决定。

授权核心规定「批准金额不得超过申请金额」。议价时成交价越低风险越大，
因此传入让价总额（标价减预计到手），不能传成交价。金额一律为整数分。
"""

import math
from typing import Any

from agent.deal_lab import Entry, evaluate
from agent.deal_port import Check, LocalCheck, Receipt
from agent.pricing import Policy
from core.authority_gate import (
    ActionRequest,
    Approval,
    AuthorityGate,
    DecisionType,
    PolicyRule,
)

ACTION = "accept_offer"
ACTOR = "pricing_assistant"
OWNER = "owner"


def build_gate(policy: Policy) -> AuthorityGate:
    """店主底价换算为让价上限。没有底价时不生成规则，核心默认拒绝。"""
    if policy.min_net_fen is None:
        return AuthorityGate()
    return AuthorityGate(
        (
            PolicyRule(
                ACTION,
                DecisionType.STRICT_REVIEW,
                amount_limit=policy.list_fen - policy.min_net_fen,
                allowed_actors=frozenset({ACTOR}),
                notify=(OWNER,),
                name=f"{policy.item_id}:v{policy.version}",
            ),
        )
    )


def build_request(entry: Entry, net_fen: int) -> ActionRequest:
    assert entry.terms is not None
    scope: dict[str, Any] = {
        "item_id": entry.policy.item_id,
        "policy_version": entry.policy.version,
        "message_id": entry.message_id,
        "revision": entry.revision,
        "offer_fen": entry.terms.amount,
        "shipping_paid_by": entry.terms.payer,
    }
    return ActionRequest(
        ACTION, ACTOR, max(0, entry.policy.list_fen - net_fen), scope, entry.revision
    )


def may_request(gate: AuthorityGate, request: ActionRequest) -> bool:
    """能否提交店主审批。核心的大小比较挡不住 NaN，先在这里拒绝非有限金额。"""
    return math.isfinite(request.amount) and gate.check(request).requires_approval


def may_approve(gate: AuthorityGate, request: ActionRequest, approval: Approval) -> bool:
    """批准必须与申请逐项一致。核心允许省略范围或批较小金额，议价单不允许。"""
    return (
        may_request(gate, request)
        and math.isfinite(approval.amount)
        and approval.amount == request.amount
        and dict(approval.scope) == dict(request.scope)
        and gate.approve(request, approval).allowed
    )


class AuthorityCheck(LocalCheck):
    """本地复核通过后，把同一核价结果交给授权核心判定，两者不一致即否决。"""

    async def check(self, request: Check) -> Receipt:
        receipt = await super().check(request)
        if receipt.verdict != "consistent" or self._agrees(request):
            return receipt
        return Receipt(request=request, verdict="deny")

    def _agrees(self, check: Check) -> bool:
        entry = check.snapshot
        if entry.terms is None or entry.message_id is None:
            return False
        result = evaluate(entry.policy, entry.message_id, entry.terms)
        if result.net_fen is None or result.reason not in ("owner_confirmation", "below_min_net"):
            # 条件不足的申请只会转为澄清，不授予任何权限。
            return check.operation == "review"
        gate = build_gate(entry.policy)
        action = build_request(entry, result.net_fen)
        if check.operation == "review":
            return may_request(gate, action) == (result.reason == "owner_confirmation")
        return may_approve(gate, action, Approval(OWNER, action.amount, action.scope))
