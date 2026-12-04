from __future__ import annotations

import pytest
from veupathdb.errors import WDKError

from strategist.services.strategies import _tree_write, organism_params
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests.unit.ai.tools._strategy_edit_stubs import combine, leaf

_MARKS = {"GenesWithSignalPeptide": "organism"}


@pytest.mark.asyncio
async def test_a_dataset_read_that_fails_after_the_marks_leaves_the_marks_held(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _marks(*_args: object) -> dict[str, str]:
        return dict(_MARKS)

    async def _fails(*_args: object) -> dict[str, frozenset[str]]:
        msg = "the site did not answer"
        raise WDKError(msg)

    monkeypatch.setattr(_tree_write, "tree_organism_parameters", _marks)
    monkeypatch.setattr(organism_params, "tree_dataset_organisms", _fails)
    state = WDKSyncState(organism_params={"Old": "organism"})
    root = combine("step_join", leaf("step_a"), leaf("step_b"))

    with pytest.raises(WDKError):
        await _tree_write._validate_the_tree("plasmodb", root, "transcript", state)

    assert state.organism_params == _MARKS
