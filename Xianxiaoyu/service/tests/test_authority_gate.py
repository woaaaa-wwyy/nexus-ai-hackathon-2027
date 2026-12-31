from core.authority_gate import ActionRequest, Approval, AuthorityGate, DecisionType, PolicyRule


def gate():
    return AuthorityGate(
        (
            PolicyRule(
                "refund",
                DecisionType.BOUNDED_AUTONOMY,
                amount_limit=200,
                notify=("owner",),
                name="small-refund",
            ),
            PolicyRule(
                "refund",
                DecisionType.STRICT_REVIEW,
                amount_limit=1000,
                notify=("owner",),
                failure_notify=("accounting",),
                name="large-refund",
            ),
        )
    )


def test_bounded_autonomy_allows_small_refund():
    d = gate().check(ActionRequest("refund", "after-sales", 100))
    assert d.allowed and not d.requires_approval


def test_unknown_or_over_limit_fails_closed():
    assert not gate().check(ActionRequest("purchase", "buyer", 10)).allowed
    assert not gate().check(ActionRequest("refund", "after-sales", 1200)).allowed


def test_approval_cannot_expand_request():
    r = ActionRequest("refund", "after-sales", 500)
    assert gate().approve(r, Approval("owner", 501)).reason == "approval_exceeds_request"
    assert gate().approve(r, Approval("owner", 400)).reason == "approved"


def test_failure_escalation_deduplicates_prior_notifications():
    assert gate().failure_recipients(ActionRequest("refund", "after-sales", 500), ("owner",)) == (
        "accounting",
    )
