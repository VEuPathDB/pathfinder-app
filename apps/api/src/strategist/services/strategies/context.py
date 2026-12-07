"""Narrow context for strategy-mutation services.

The strategy build/commit/persist services need only a strategy session,
a site id, and (for persistence) a conversation id + DB session factory,
not the full AI ``AgentDeps`` container. Depending on this narrow context
keeps the service layer free of any AI-layer import.
"""

from dataclasses import dataclass, field
from uuid import UUID

from assistant_core.platform.db import DBSessionFactory
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.domain.strategy.session import StrategySession
from strategist.domain.strategy.step_words import StepWords
from strategist.services.eda.analysis_document import AnalysisDocument


@dataclass(frozen=True)
class StrategyMutationContext:
    site_id: str
    strategy_session: StrategySession
    conversation_id: UUID | None = None
    db_session_factory: DBSessionFactory | None = None
    step_words: StepWords = field(default_factory=StepWords)
    """What the batch notes on each step it writes, keyed by step id: the
    researcher's words and the search choice the spec states, and which plugin
    reads the analysis document of an EDA step."""
    vouched_documents: frozenset[AnalysisDocument] = frozenset()
    user_prompt: str = ""
    """The request the thread answers. A strategy with no name yet takes it."""
    locked_session: AsyncSession | None = None
    """A session that already owns the thread's strategy lock.

    The caller that read the AST holds the lock across the whole edit, so the
    persist step joins that transaction instead of opening one of its own.
    """
