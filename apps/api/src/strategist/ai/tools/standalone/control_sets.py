"""The Lead's tools that save, attach, list and read control sets and source their ids.

The Lead validates the researcher's ids against WDK and saves a control set.
"""

from __future__ import annotations

from assistant_core.graph.tool_summary import with_summary
from assistant_core.platform.pydantic_base import CamelModel
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from pydantic_ai.tools import ToolDefinition

from strategist.ai.graph.turn_records import CreatedControlSet
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._id_arguments import ControlSetId
from strategist.ai.tools.standalone.saved_control_sets import (
    ControlSetSummary,
    control_set_summary,
    listed_control_sets,
)
from strategist.domain.evidence import NamedControlSet
from strategist.domain.gene_homes import gene_record_class
from strategist.services.evidence.control_sets import (
    UnknownControlSetError,
    create_control_set,
    get_control_set,
    new_control_set,
    saved_control_set,
    saved_control_sets,
    validate_control_ids,
)
from strategist.services.gene_sets.homes import site_kind


class BuiltControlSet(CamelModel):
    control_set_id: str
    name: str
    positive_count: int
    negative_count: int
    unresolved_positive: list[str]
    unresolved_negative: list[str]


async def build_control_set(
    ctx: RunContext[LeadDeps],
    name: str,
    positive_ids: list[str],
    negative_ids: list[str] | None = None,
) -> ToolReturn[BuiltControlSet]:
    """Validate gene IDs against WDK and save them as a reusable control set
    for scored runs. Pass the positive controls (genes that SHOULD be
    found) and optional negative controls (genes that should NOT). IDs that
    WDK doesn't recognize are dropped and reported back so you can tell the
    user about typos. Requires at least one recognized positive control. The
    saved set is attached to this conversation.
    """
    runtime = ctx.deps.runtime
    record_type = gene_record_class(site_kind(runtime.site_id))

    pos = await validate_control_ids(
        runtime.site_id, positive_ids, record_type=record_type
    )
    neg = await validate_control_ids(
        runtime.site_id, negative_ids or [], record_type=record_type
    )
    if not pos.valid_ids:
        msg = (
            "No positive control IDs were recognized by WDK "
            f"(unresolved: {pos.unresolved_ids}). Check the IDs and retry."
        )
        raise ModelRetry(msg)

    async with runtime.db_session_factory() as session:
        created = await create_control_set(
            session,
            new_control_set(
                name=name,
                site_id=runtime.site_id,
                record_type=record_type,
                positive_ids=pos.valid_ids,
                negative_ids=neg.valid_ids,
                source="chat",
            ),
            user_id=runtime.user_id,
            conversation_id=ctx.deps.conversation_id,
        )
        await session.commit()

    ctx.deps.state.turn_markers.record_control_set(
        CreatedControlSet(id=created.id, name=created.name),
    )
    ctx.deps.state.domain.attach_control_set(
        NamedControlSet(id=created.id, name=created.name)
    )
    return with_summary(
        BuiltControlSet(
            control_set_id=created.id,
            name=created.name,
            positive_count=len(pos.valid_ids),
            negative_count=len(neg.valid_ids),
            unresolved_positive=pos.unresolved_ids,
            unresolved_negative=neg.unresolved_ids,
        ),
        action=f"Built the control set {created.name}",
        result=f"{len(pos.valid_ids)} positive, {len(neg.valid_ids)} negative",
        ctx=ctx,
    )


async def list_control_sets(
    ctx: RunContext[LeadDeps],
) -> ToolReturn[list[ControlSetSummary]]:
    """List every control set the user saved on this site, attached to this
    conversation or not, so you can find the one the researcher names. The
    sets this conversation saved come first, marked ``savedHere``."""
    runtime = ctx.deps.runtime
    sets = await saved_control_sets(
        runtime.db_session_factory, site_id=runtime.site_id, user_id=runtime.user_id
    )
    return listed_control_sets(ctx, sets, ctx.deps.conversation_id)


async def use_control_set(
    ctx: RunContext[LeadDeps],
    control_set_id: str,
) -> ToolReturn[ControlSetSummary]:
    """Attach a saved control set the researcher names to this conversation.

    Call it when the researcher names a saved set (by id from the saved control
    sets list). A control test, sweep, or scored comparison runs only on a set
    attached to the conversation.
    """
    runtime = ctx.deps.runtime
    try:
        saved = await saved_control_set(
            runtime.db_session_factory,
            control_set_id,
            site_id=runtime.site_id,
            user_id=runtime.user_id,
        )
    except UnknownControlSetError as exc:
        msg = f"{exc.detail} list_control_sets names every saved set."
        raise ModelRetry(msg) from None
    ctx.deps.state.domain.attach_control_set(
        NamedControlSet(id=saved.control_set_id, name=saved.name)
    )
    summary = control_set_summary(saved, ctx.deps.conversation_id)
    return with_summary(
        summary,
        action="Used a control set",
        result=f"{summary.positive_count} positive, {summary.negative_count} negative",
        ctx=ctx,
    )


class ControlSetIds(CamelModel):
    """The ids a saved control set holds."""

    control_set_id: str
    name: str
    positive_ids: list[str]
    negative_ids: list[str]


async def read_control_set(
    ctx: RunContext[LeadDeps],
    control_set_id: ControlSetId,
) -> ToolReturn[ControlSetIds]:
    """Return the positive and negative ids of any saved control set, to name them.

    It reads a set attached to this conversation or not, and attaches nothing.
    A control test and a sweep run only on an attached set, by its
    ``control_set_id``. This saves nothing.
    """
    runtime = ctx.deps.runtime
    async with runtime.db_session_factory() as session:
        held = await get_control_set(session, control_set_id, runtime.user_id)
    return with_summary(
        ControlSetIds(
            control_set_id=held.id,
            name=held.name,
            positive_ids=held.positive_ids,
            negative_ids=held.negative_ids,
        ),
        action="Read a control set",
        result=f"{len(held.positive_ids)} positive, {len(held.negative_ids)} negative",
        ctx=ctx,
    )


async def offered_where_control_set_attached(
    ctx: RunContext[LeadDeps], tool_def: ToolDefinition
) -> ToolDefinition | None:
    """Offer scoring/sweep tools only when a control set is attached."""
    pending = ctx.deps.state.pending_durable_call
    if pending is not None and pending.tool_name == tool_def.name:
        return tool_def
    return tool_def if ctx.deps.state.domain.control_sets else None
