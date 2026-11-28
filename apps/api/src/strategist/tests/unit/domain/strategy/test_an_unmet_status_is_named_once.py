from strategist.domain.strategy.constraints import ConstraintStatus


def test_a_substituted_or_ungroundable_requirement_is_unmet() -> None:
    assert {status: status.unmet for status in ConstraintStatus} == {
        ConstraintStatus.PROVISIONAL: False,
        ConstraintStatus.GROUNDED: False,
        ConstraintStatus.SUBSTITUTED: True,
        ConstraintStatus.UNGROUNDABLE: True,
        ConstraintStatus.NOT_VERIFIED: False,
    }
