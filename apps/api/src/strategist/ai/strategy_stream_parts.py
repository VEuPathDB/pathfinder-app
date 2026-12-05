"""Stream parts Strategist emits: graph, strategy, gene sets, control tests,
comparisons, a separation run's result, the route a turn took, the strategy
change a turn made, the facts beside a reply, the links a reply may show, the
recalled memories, the follow-up rows under a reply, the first genes of a
result, and the usage of the agent that ran the turn."""

from assistant_core.conversation.stream_parts.agent_topology import LeadUsagePayload
from assistant_core.conversation.stream_parts.registry import (
    StreamPartRegistry,
)

from strategist.ai.graph.stream_events import (
    RecalledMemoriesPayload,
    TurnRoutePayload,
)
from strategist.ai.stream_part_payloads import (
    ControlTestResults,
    GeneSet,
    GraphCleared,
    GraphSnapshot,
    ListedGeneSets,
    StrategyLink,
    StrategyMeta,
)
from strategist.domain.follow_ups import FOLLOW_UPS_PART, FollowUpRows
from strategist.domain.gene_preview import GENE_PREVIEW_PART, GenePreview
from strategist.domain.reply_links import ReplyLinks
from strategist.domain.separation import SeparationReport
from strategist.domain.strategy_change import STRATEGY_CHANGE_PART, StrategyChange
from strategist.domain.turn_facts import TurnFacts
from strategist.domain.work_lines import WORK_LINES_PART, WorkLines
from strategist.services.experiment.column_tally import ColumnTally
from strategist.services.experiment.scored_comparison import ScoredComparison
from strategist.services.experiment.variant_comparison import VariantComparison


def register_strategy_stream_parts(registry: StreamPartRegistry) -> None:
    registry.register("data-graph-snapshot", GraphSnapshot)
    registry.register("data-graph-cleared", GraphCleared)
    registry.register("data-strategy-meta", StrategyMeta)
    registry.register("data-strategy-link", StrategyLink)
    registry.register(STRATEGY_CHANGE_PART, StrategyChange)
    registry.register("data-gene-set", GeneSet)
    registry.register("data-gene-set-list", ListedGeneSets)
    registry.register("data-control-test-results", ControlTestResults)
    registry.register("data-separation-result", SeparationReport)
    registry.register("data-variant-comparison", VariantComparison)
    registry.register("data-column-tally", ColumnTally)
    registry.register("data-scored-comparison", ScoredComparison)
    registry.register("data-facts", TurnFacts)
    registry.register("data-memory-retrieved", RecalledMemoriesPayload)
    registry.register("data-turn-route", TurnRoutePayload)
    registry.register("data-reply-links", ReplyLinks)
    registry.register(FOLLOW_UPS_PART, FollowUpRows)
    registry.register(WORK_LINES_PART, WorkLines)
    registry.register(GENE_PREVIEW_PART, GenePreview)
    registry.register("data-lead-usage", LeadUsagePayload)
