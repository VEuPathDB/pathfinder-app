from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    field_validator,
)
from veupathdb import strip_html_tags
from veupathdb.domain.parameters import VocabLookup, VocabOption
from veupathdb_mcp.catalog import ExperimentCard

from strategist.ai.agents.lookup_record import LookupRecord
from strategist.ai.agents.shown_experiment import ShownExperiment
from strategist.domain.refusal import RefusalLedger
from strategist.domain.strategy.computed_groups import HeldComparison
from strategist.domain.strategy.strategy_check import LackingCriteria
from strategist.services.strategies.measurements import TurnCounts


class ParamVocabSnapshot(BaseModel):
    """A projection of ``ParameterInfo``, captured during discovery.

    It carries a flat list of enum entries (``allowed_values``) OR a rendered
    tree string (``allowed_values_tree``) for a multi-pick vocabulary.
    Planning commits values from this snapshot verbatim and invents none.
    """

    model_config = ConfigDict(extra="ignore", validate_by_name=True)

    # The library calls the field ``type``; the prompts read ``param_type``.
    param_type: str = Field(validation_alias=AliasChoices("param_type", "type"))
    required: bool
    default: JsonValue = None
    allowed_values: list[VocabOption] | None = None
    # The count the shown list was cut from. None when the list travelled whole.
    allowed_values_total: int | None = None
    allowed_values_tree: str | None = None
    vocab_lookup: VocabLookup | None = None


class CreatedGeneSet(BaseModel):
    """A workbench gene set one turn saved, as its memory note reads it.

    The note is retrieved by what the researcher called the set, so the record
    carries the name and the size and not the id alone.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    gene_count: int
    record_type: str | None = None


class SearchOverview(BaseModel):
    search_name: str
    display_name: str
    record_type: str
    description: str
    parameter_names: list[str]

    param_vocab: dict[str, ParamVocabSnapshot] = Field(default_factory=dict)


class CatalogHit(BaseModel):
    """One search a catalog read answered, as FRAME saw it, in plain text."""

    model_config = ConfigDict(frozen=True)

    name: str
    display_name: str
    description: str = ""
    record_type: str = ""
    # The query's cosine against the search, None when nothing scored it.
    similarity: float | None = None

    @field_validator("display_name", "description", mode="after")
    @classmethod
    def _plain(cls, text: str) -> str:
        return " ".join(strip_html_tags(text).split())


class CatalogRead(BaseModel):
    """One answer of the catalog in this pass: the call, the query, the hits in order."""

    model_config = ConfigDict(frozen=True)

    tool_call_id: str
    tool: Literal["search_for_searches", "list_searches", "list_transforms"]
    query: str = ""
    record_type: str
    hits: list[CatalogHit]

    @property
    def ranked(self) -> bool:
        """Whether the read ranked its hits against a query."""
        return self.tool == "search_for_searches"

    def hit(self, name: str) -> CatalogHit | None:
        return next((h for h in self.hits if h.name == name), None)


@dataclass
class AgentToolState:
    discovered_searches: dict[str, SearchOverview] = field(default_factory=dict)
    # Every catalog answer of this pass, oldest first.
    catalog_reads: list[CatalogRead] = field(default_factory=list)
    goal: str = ""
    # The entries the lookups of each (search, parameter) matched this pass.
    looked_up: dict[tuple[str, str], LookupRecord] = field(default_factory=dict)
    # The searches the site refused to run this turn, with what it answered.
    refused_searches: dict[str, str] = field(default_factory=dict)
    builder_refusals: dict[str, str] = field(default_factory=dict)
    computed_comparisons: dict[str, HeldComparison] = field(default_factory=dict)
    answer_ledger: RefusalLedger = field(default_factory=RefusalLedger)
    # The workbench gene sets this turn created, in creation order. The list is
    # the Lead's, so a save by any agent of the turn lands in one place.
    created_gene_sets: list[CreatedGeneSet] = field(default_factory=list)
    # Other sites' experiments this pass showed, by dataset id, oldest first.
    elsewhere: dict[str, ShownExperiment] = field(default_factory=dict)
    # Every message the researcher wrote for the request, oldest first. A value
    # whose words they hold is theirs.
    request_messages: list[str] = field(default_factory=list)
    # The counts read for other readings of bound values. Every pass of the
    # turn shares it, so one configuration is read once.
    turn_counts: TurnCounts = field(default_factory=TurnCounts)
    unavailable_criteria: LackingCriteria = field(default_factory=LackingCriteria)

    def record_lookup(
        self,
        search_name: str,
        parameter_id: str,
        lookup: VocabLookup,
        options: Sequence[VocabOption],
    ) -> None:
        """Add the entries a query of the parameter matched to its lookups."""
        key = (search_name, parameter_id)
        held = self.looked_up.get(key, LookupRecord())
        self.looked_up[key] = held.merged(lookup, options)

    def register_search(self, name: str, overview: SearchOverview) -> None:
        self.discovered_searches[name] = overview

    def get_overview(self, name: str) -> SearchOverview | None:
        return self.discovered_searches.get(name)

    def record_catalog_read(self, read: CatalogRead) -> None:
        """Record what one catalog call answered, so a search tool is held to
        names the model has seen and a binding is compared with the rest."""
        self.catalog_reads.append(read)

    def record_elsewhere(
        self, cards: Iterable[ExperimentCard]
    ) -> list[ShownExperiment]:
        """Record the experiments this pass had not shown, and answer them."""
        fresh: list[ShownExperiment] = []
        for card in cards:
            if card.dataset_id in self.elsewhere:
                continue
            shown = ShownExperiment(
                site_id=card.site_id,
                dataset_id=card.dataset_id,
            )
            self.elsewhere[card.dataset_id] = shown
            fresh.append(shown)
        return fresh
