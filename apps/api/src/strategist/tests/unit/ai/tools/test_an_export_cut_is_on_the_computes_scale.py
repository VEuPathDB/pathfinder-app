from __future__ import annotations

from strategist.ai.tools.standalone.eda_step import EXPORT_DE_DESCRIPTION
from strategist.domain.eda_parts import VolcanoCut


def test_the_export_says_its_cut_is_on_the_computes_effect_size_scale() -> None:
    field = VolcanoCut.model_fields["effect_size_threshold"].description or ""

    assert "effectSizeLabel" in EXPORT_DE_DESCRIPTION
    assert "effectSizeLabel" in field
    assert "number the researcher wrote" not in EXPORT_DE_DESCRIPTION
