from __future__ import annotations

from collections.abc import Mapping

from veupathdb.domain import SearchContext
from veupathdb.domain.parameters import ParamValue
from veupathdb.errors import ValidationError
from veupathdb_mcp.catalog import make_validation_callbacks, validate_parameters

from strategist.domain.refusal import Check, Problems, RefusalKey
from strategist.domain.strategy.expression_handles import StatedContext
from strategist.platform.library_refusals import library_problems
from strategist.services.experiment.variant_comparison import VariantSpec


async def judged_variant(
    about: StatedContext, spec: VariantSpec, held: Mapping[str, ParamValue]
) -> VariantSpec | Problems:
    kept = {n: v for n, v in held.items() if (n, v) in spec.parameters.items()}
    try:
        validated = await validate_parameters(
            SearchContext(about.site_id, spec.record_type, spec.search_name),
            stated={n: v for n, v in spec.parameters.items() if n not in kept},
            context=kept,
            callbacks=make_validation_callbacks(about.site_id),
            about=about,
        )
    except ValidationError as refused:
        return library_problems(
            refused, RefusalKey(check=Check.STATED_VALUE, search=spec.search_name)
        )
    return spec.model_copy(update={"parameters": {**kept, **validated.params}})


__all__ = ["judged_variant"]
