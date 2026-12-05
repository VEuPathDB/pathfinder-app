"""The tool that stores a model's verdict on a gene model, citing only reads its turn made."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated

from assistant_core.graph.tool_summary import with_summary
from pydantic import Field
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn

from strategist.ai.audit.deps import FINDINGS_PER_CALL, AuditDeps
from strategist.domain.audit.verdicts import GeneModelVerdict
from strategist.services.audit.verdicts import record_verdict


def unheld_cites_message(unheld: Sequence[str]) -> str:
    return (
        f"These cites name no read of this turn: {', '.join(unheld)}. Cite only "
        "the reads the tools of this turn made, or run the read first. Nothing "
        "was stored."
    )


def unheld_genomes_message(misplaced: Sequence[str]) -> str:
    return (
        f"These verdicts name a genome the reads do not hold: {'; '.join(misplaced)}. "
        "model_genome is the genome of a gene the verdict judges, as the read of "
        "that gene names it. Nothing was stored."
    )


def unheld_genomes(deps: AuditDeps, verdicts: Sequence[GeneModelVerdict]) -> list[str]:
    found = (deps.misplaced_genome(verdict) for verdict in verdicts)
    return list(dict.fromkeys(m for m in found if m is not None))


async def record_gene_model_verdicts(
    ctx: RunContext[AuditDeps],
    verdicts: Annotated[
        list[GeneModelVerdict], Field(min_length=1, max_length=FINDINGS_PER_CALL)
    ],
) -> ToolReturn[list[int]]:
    """Store your verdicts on gene models, each with the reads of this turn it rests on.

    Give one verdict for each gene model you judged, many in one call.
    verdict is error, no_error or undecided. An error names its error type and
    certainty. cause states why in one or two sentences. cites lists the reads
    of this turn the verdict rests on, as the judging rules write them. Nothing
    is stored when one verdict cites a read this turn did not make.
    Returns the id of each stored verdict, in order.
    """
    held = ctx.deps.held_reads()
    unheld = [cite for verdict in verdicts for cite in verdict.unheld_cites(held)]
    if unheld:
        raise ModelRetry(unheld_cites_message(unheld))
    genomes = unheld_genomes(ctx.deps, verdicts)
    if genomes:
        raise ModelRetry(unheld_genomes_message(genomes))
    stored: list[int] = []
    for verdict in verdicts:
        stored.append(
            await record_verdict(
                caller=ctx.deps.caller,
                origin=ctx.deps.origin,
                verdict=verdict,
                model_id=ctx.model.model_name,
            )
        )
        ctx.deps.recorded.append(stored[-1])
    said = "; ".join(f"{', '.join(v.genes)}: {v.verdict}" for v in verdicts)
    return with_summary(
        stored,
        action="Recorded gene-model verdicts",
        result=said,
        ctx=ctx,
    )
