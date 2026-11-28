"""What the site says a criterion runs on: the type of the upload it reads, the
assay the site's dataset record names for its study or its search, the species
tree of a phylogenetic profile and the organism tree of its organism parameter."""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import ConfigDict, Field
from veupathdb.domain.parameters import PhyleticTree, to_wire
from veupathdb.model import CamelModel
from veupathdb.wdk import EDA_USER_DATASET_PREFIX

from strategist.domain.strategy.operational_spec import Criterion
from strategist.domain.strategy.organism_scope import SiteTaxa
from strategist.domain.unread import Unread

_NOT_READ = Unread(reason="the site's marks were not read for this search")


def bound_upload_ids(
    criterion: Criterion, upload_params: Mapping[str, str]
) -> list[str]:
    study = None if criterion.analysis is None else criterion.analysis.dataset_id
    ids = [study] if study and study.startswith(EDA_USER_DATASET_PREFIX) else []
    param = upload_params.get(criterion.search_name)
    held = None if param is None else criterion.resolved_params.get(param)
    if held is not None:
        ids.append(to_wire(held.value))
    return ids


class DataMarks(CamelModel):
    """The data the criteria of a spec run on, as read from the site.

    ``uploads`` holds the type of each upload a criterion reads, by upload id,
    and ``upload_params`` the parameter each user-dataset search picks it in.
    ``studies`` and ``searches`` hold the assay a dataset record names, by the
    record's id and by the one search it names, or why the read failed.
    ``read_for`` holds the search names the marks were read for. ``trees``
    holds the species tree of each phylogenetic-profile search whose sheet was
    read, and ``organisms_under`` the organisms under each entry of the organism
    trees.
    """

    model_config = ConfigDict(frozen=True)

    uploads: dict[str, str | Unread] = Field(default_factory=dict)
    upload_params: dict[str, str] = Field(default_factory=dict)
    studies: dict[str, str | Unread] = Field(default_factory=dict)
    searches: dict[str, str | Unread] = Field(default_factory=dict)
    read_for: frozenset[str] = frozenset()
    trees: dict[str, PhyleticTree] = Field(default_factory=dict)
    organisms_under: dict[str, frozenset[str]] = Field(default_factory=dict)

    @property
    def taxa(self) -> SiteTaxa:
        return SiteTaxa(under=self.organisms_under)

    def run_on(self, criterion: Criterion) -> str | Unread | None:
        """The data the criterion runs on: its upload's type, else its study's
        assay, else its search's assay. None when the site marks none, and
        Unread when its search was not read or its read failed."""
        for upload_id in bound_upload_ids(criterion, self.upload_params):
            if upload_id in self.uploads:
                return self.uploads[upload_id]
        study = None if criterion.analysis is None else criterion.analysis.dataset_id
        if study is not None and study in self.studies:
            return self.studies[study]
        if criterion.search_name not in self.read_for:
            return _NOT_READ
        return self.searches.get(criterion.search_name)
