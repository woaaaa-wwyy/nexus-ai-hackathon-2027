"""面向业务动作的 fail-closed 授权门控。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class DecisionType(StrEnum):
    OWNER_ONLY = "owner_only"
    STRICT_REVIEW = "strict_review"
    BOUNDED_AUTONOMY = "bounded_autonomy"


@dataclass(frozen=True, slots=True)
class ActionRequest:
    action: str
    actor: str
    amount: float = 0.0
    scope: Mapping[str, Any] = field(default_factory=dict)
    request_id: str = ""

    def normalized(self) -> ActionRequest:
        amount = float(self.amount)
        if amount < 0:
            raise ValueError("动作金额不能为负数")
        return ActionRequest(
            self.action.strip().lower(),
            self.actor.strip(),
            amount,
            dict(self.scope),
            self.request_id.strip(),
        )


@dataclass(frozen=True, slots=True)
class PolicyRule:
    action: str
    decision: DecisionType
    amount_limit: float | None = None
    allowed_actors: frozenset[str] = frozenset()
    notify: tuple[str, ...] = ()
    failure_notify: tuple[str, ...] = ()
    name: str = ""

    def matches(self, request: ActionRequest) -> bool:
        return (
            self.action.strip().lower() == request.action
            and (not self.allowed_actors or request.actor in self.allowed_actors)
            and (self.amount_limit is None or request.amount <= self.amount_limit)
        )


@dataclass(frozen=True, slots=True)
class GateDecision:
    allowed: bool
    decision: DecisionType | None
    reason: str
    required_approvers: tuple[str, ...] = ()
    notify: tuple[str, ...] = ()
    rule_name: str = ""

    @property
    def requires_approval(self) -> bool:
        return self.allowed and self.decision is DecisionType.STRICT_REVIEW

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "decision": self.decision.value if self.decision else None,
            "reason": self.reason,
            "required_approvers": list(self.required_approvers),
            "notify": list(self.notify),
            "rule_name": self.rule_name,
        }


@dataclass(frozen=True, slots=True)
class Approval:
    approver: str
    amount: float
    scope: Mapping[str, Any] = field(default_factory=dict)


class AuthorityGate:
    """店主确认后的规则集合；没有匹配规则时默认拒绝。

    业务工具应在执行写操作前调用 :meth:`check`，并将返回的 ``to_dict`` 放入
    现有 ``AuditEntry.extra``；本类本身不吞审计异常，也不连接外部通道。
    """

    def __init__(self, rules: tuple[PolicyRule, ...] = ()) -> None:
        self._rules = tuple(rules)

    @property
    def rules(self) -> tuple[PolicyRule, ...]:
        return self._rules

    def check(self, request: ActionRequest) -> GateDecision:
        try:
            normalized = request.normalized()
        except (TypeError, ValueError) as exc:
            return GateDecision(False, None, f"invalid_request:{exc}")
        if not normalized.action or not normalized.actor:
            return GateDecision(False, None, "missing_action_or_actor")
        rule = next((item for item in self._rules if item.matches(normalized)), None)
        if rule is None:
            return GateDecision(False, None, "no_matching_rule")
        if rule.decision is DecisionType.OWNER_ONLY:
            return GateDecision(
                False, rule.decision, "owner_only", rule.notify, rule.notify, rule.name
            )
        if rule.decision is DecisionType.STRICT_REVIEW:
            return GateDecision(
                True,
                rule.decision,
                "approval_required",
                rule.notify or ("owner",),
                rule.notify,
                rule.name,
            )
        return GateDecision(True, rule.decision, "bounded_autonomy", (), rule.notify, rule.name)

    def approve(self, request: ActionRequest, approval: Approval) -> GateDecision:
        checked = self.check(request)
        if not checked.allowed or not checked.requires_approval:
            return GateDecision(
                False,
                checked.decision,
                "approval_not_required_or_denied",
                rule_name=checked.rule_name,
            )
        if approval.approver not in checked.required_approvers:
            return GateDecision(
                False, checked.decision, "approver_not_authorized", rule_name=checked.rule_name
            )
        try:
            requested, approved_amount = request.normalized(), float(approval.amount)
        except (TypeError, ValueError):
            return GateDecision(
                False, checked.decision, "invalid_approval", rule_name=checked.rule_name
            )
        if approved_amount < 0 or approved_amount > requested.amount:
            return GateDecision(
                False, checked.decision, "approval_exceeds_request", rule_name=checked.rule_name
            )
        if any(
            key not in requested.scope or requested.scope[key] != value
            for key, value in approval.scope.items()
        ):
            return GateDecision(
                False,
                checked.decision,
                "approval_scope_exceeds_request",
                rule_name=checked.rule_name,
            )
        return GateDecision(
            True, checked.decision, "approved", (), checked.notify, checked.rule_name
        )

    def failure_recipients(
        self, request: ActionRequest, already_notified: tuple[str, ...] = ()
    ) -> tuple[str, ...]:
        checked = self.check(request)
        rule = next((item for item in self._rules if item.name == checked.rule_name), None)
        seen = set(already_notified)
        result: list[str] = []
        for item in (rule.failure_notify if rule else ()) + checked.notify:
            if item and item not in seen:
                seen.add(item)
                result.append(item)
        return tuple(result)
