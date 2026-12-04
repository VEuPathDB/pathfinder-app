from __future__ import annotations

from strategist.ai.tools.standalone._eda_step_arguments import VolcanoCut
from strategist.ai.tools.standalone.eda_step import EXPORT_DESCRIPTION


def test_the_export_says_its_cut_is_on_the_computes_effect_size_scale() -> None:
    field = VolcanoCut.model_fields["effect_size_threshold"].description or ""

    assert "effectSizeLabel" in EXPORT_DESCRIPTION
    assert "effectSizeLabel" in field
    assert "number the researcher wrote" not in EXPORT_DESCRIPTION
