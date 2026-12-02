"""The strategy's last change as a Lead turn reads it."""

from __future__ import annotations

from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.last_change import LastChange, change_since


def the_last_change(deps: LeadDeps) -> LastChange | None:
    """The change the message found, or the one this turn made since. A turn
    that recorded nothing at arrival states no change."""
    found = deps.state.turn_markers.change_at_arrival
    if found is None:
        return None
    session = deps.runtime.strategy_session
    graph = session.get_graph(None)
    sync = session.sync_state
    return change_since(
        found.tree,
        found.change,
        None if graph is None else graph.to_strategy_ast(sync_state=sync),
    )


__all__ = ["the_last_change"]
