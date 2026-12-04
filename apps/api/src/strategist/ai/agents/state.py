from collections.abc import Collection, Iterable, Sequence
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
from veupathdb.domain.parameters import ParamValue, VocabLookup, VocabOption
from veupathdb.domain.strategy import CombineOp
from veupathdb_mcp.catalog import ExperimentCard, ParameterInfo, SheetEntry

from strategist.ai.agents.lookup_record import LookupRecord
from strategist.ai.agents.shown_experiment import ShownExperiment
from strategist.ai.agents.unserved import UnservedSearch
from strategist.domain.refusal import RefusalLedger
from strategist.domain.strategy.computed_groups import HeldComparison
from strategist.domain.strategy.constraints import Constraint
from strategist.domain.strategy.expression_handles import BuiltPattern, held_expressions
from strategist.domain.strategy.named_combine import NamedCombine
from strategist.domain.strategy.named_groups import GroupScope
from strategist.domain.strategy.operational_spec import (
    OperationalSpec,
    SpecStructure,
    structure_criteria,
)
from strategist.domain.strategy.organism_remedy import (
    OrthologyReach,
    carried_by_orthology,
)
from strategist.domain.strategy.orthology_request import OrthologyRequest
from strategist.domain.strategy.readings import ReadValues
from strategist.domain.strategy.site_set_reads import site_set_names
from strategist.domain.strategy.spec_reconciliation import spec_without_steps
from strategist.domain.strategy.strategy_check import LackingCriteria
from strategist.domain.strategy.value_choice import spec_judged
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
    help: str = ""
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
    required_params: list[str]

    param_vocab: dict[str, ParamVocabSnapshot] = Field(default_factory=dict)


class PinnedSheet(BaseModel):
    """What FRAME holds open for one criterion until the criterion is decided.

    The model copies values out of it several calls after it opened, so it is
    rendered in the instructions rather than left in the tool return. It is the
    whole parameter sheet only when ``opened`` is true; otherwise it carries the
    vocabularies a dependent re-read produced, which name no template.
    """

    search_name: str
    opened: bool
    # The search's name on the site and what it finds, shown where it is bound.
    what_runs: str = ""
    entries: list[SheetEntry] = Field(default_factory=list)
    # Params whose vocabulary changed once the parents were bound, in sheet order.
    redecide: list[str] = Field(default_factory=list)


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
    accepting: frozenset[str] | None = None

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
    # The entries the lookups of each (search, parameter) matched this pass.
    looked_up: dict[tuple[str, str], LookupRecord] = field(default_factory=dict)
    operational_spec_draft: OperationalSpec = field(default_factory=OperationalSpec)
    # The organisms this investigation states. A capped vocabulary renders the
    # branches that match them first.
    organism_hints: list[str] = field(default_factory=list)
    # The combine this turn's message names by its place, and the tree the
    # dispatch found. A tree that moves another combine is refused.
    named_combine: NamedCombine | None = None
    held_structure: SpecStructure | None = None
    # The combine operators the reader read in this turn's message.
    stated_operators: frozenset[CombineOp] = frozenset()
    # The operators the researcher's words read as for the combines the
    # dispatch found.
    read_operators: frozenset[CombineOp] = frozenset()
    # The requirements the thread states. A dropped criterion holds open the one
    # its text restates.
    stated_requirements: list[Constraint] = field(default_factory=list)
    held_group_scopes: dict[str, GroupScope] = field(default_factory=dict)
    # The searches the site refused to run this turn, with what it answered.
    refused_searches: dict[str, str] = field(default_factory=dict)
    builder_refusals: dict[str, str] = field(default_factory=dict)
    unserved_searches: dict[str, UnservedSearch] = field(default_factory=dict)
    id_list_datasets: dict[tuple[str, str, tuple[str, ...]], str] = field(
        default_factory=dict
    )
    built_expressions: dict[str, BuiltPattern] = field(default_factory=dict)
    computed_comparisons: dict[str, HeldComparison] = field(default_factory=dict)
    answer_ledger: RefusalLedger = field(default_factory=RefusalLedger)
    # Params already handed back for a fresh decision, by criterion and search.
    # Searches share parameter names, so the search is part of the key.
    redecided_params: set[tuple[str, str, str]] = field(default_factory=set)
    # The sheets open right now, by criterion, oldest first.
    open_sheets: dict[str, PinnedSheet] = field(default_factory=dict)
    infos_read_this_pass: dict[str, list[ParameterInfo]] = field(default_factory=dict)
    # The workbench gene sets this turn created, in creation order. The list is
    # the Lead's, so a save by any agent of the turn lands in one place.
    created_gene_sets: list[CreatedGeneSet] = field(default_factory=list)
    # Other sites' experiments this pass showed, by dataset id, oldest first.
    elsewhere: dict[str, ShownExperiment] = field(default_factory=dict)
    # The sentence that sends a request only the portal answers there, once a
    # refusal of this pass wrote it.
    portal_route: str = ""
    # Every message the researcher wrote for the request, oldest first. A value
    # whose words they hold is theirs.
    request_messages: list[str] = field(default_factory=list)
    offered_alternatives: list[str] = field(default_factory=list)
    named_gene_ids: list[str] = field(default_factory=list)
    named_terms: list[str] = field(default_factory=list)
    wants_obsolete_terms: bool = False
    # The counts read for other readings of bound values. Every pass of the
    # turn shares it, so one configuration is read once.
    turn_counts: TurnCounts = field(default_factory=TurnCounts)
    offered_readings: list[ReadValues] = field(default_factory=list)
    orthology_reach: OrthologyReach = field(default_factory=OrthologyReach)
    unavailable_criteria: LackingCriteria = field(default_factory=LackingCriteria)

    def record_read(self, search_name: str, infos: Iterable[ParameterInfo]) -> None:
        self.infos_read_this_pass[search_name] = list(infos)

    def held_expressions(self) -> dict[str, str]:
        return held_expressions(self.built_expressions, self.operational_spec_draft)

    def sets_the_site(self, search_name: str, param: str) -> bool:
        """Whether a sheet read this pass names the parameter as set by the site."""
        return param in site_set_names(self.infos_read_this_pass.get(search_name, []))

    def _derive_the_draft(self) -> None:
        spec = carried_by_orthology(
            self.operational_spec_draft,
            self.orthology_reach,
            self.stated_requirements,
        )
        self.operational_spec_draft = spec_judged(spec, self.stated_requirements)

    @property
    def held_criteria(self) -> frozenset[str]:
        """The criteria the tree the dispatch found states a step for."""
        return structure_criteria(self.held_structure)

    @property
    def orthology_request(self) -> OrthologyRequest | None:
        return OrthologyRequest.of(self.stated_requirements)

    def drop_criteria_for_steps(self, step_ids: Collection[str]) -> None:
        """Forget the criteria the removed steps answered.

        A criterion the graph no longer holds addresses nothing, so the spec
        and the graph stay in one address space.
        """
        self.operational_spec_draft = spec_without_steps(
            self.operational_spec_draft, step_ids
        )
        self._derive_the_draft()

    def resolved_params_for(self, search_name: str) -> dict[str, ParamValue]:
        """Params the draft spec has already bound on ``search_name``.

        A dependent vocabulary is only valid under its parent values, and WDK
        answers with the search defaults when no context is supplied.
        """
        if not search_name:
            return {}
        merged: dict[str, ParamValue] = {}
        for criterion in self.operational_spec_draft.criteria:
            if criterion.search_name == search_name:
                merged.update(criterion.param_values)
        return merged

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
        self, cards: Iterable[ExperimentCard], own_searches: Collection[str]
    ) -> list[ShownExperiment]:
        """Record the experiments this pass had not shown, and answer them.

        ``own_searches`` are the searches the thread's own site publishes.
        """
        fresh: list[ShownExperiment] = []
        for card in cards:
            if card.dataset_id in self.elsewhere:
                continue
            shown = ShownExperiment(
                site_id=card.site_id,
                dataset_id=card.dataset_id,
                searches_only_there=[
                    name for name in card.searches if name not in own_searches
                ],
            )
            self.elsewhere[card.dataset_id] = shown
            fresh.append(shown)
        return fresh
