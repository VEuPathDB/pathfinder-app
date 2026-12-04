"""The parent entries of the organism trees a search draws, and the leaves
under each."""

from __future__ import annotations

from veupathdb.domain.parameters import (
    FAKE_ALL_SENTINEL,
    WDKTreeBoxVocabNode,
    collect_leaf_terms,
)
from veupathdb.wdk import WDKSearch


def _parents(node: WDKTreeBoxVocabNode) -> dict[str, frozenset[str]]:
    parent = node.children and node.data.term != FAKE_ALL_SENTINEL
    own = {node.data.term: frozenset(collect_leaf_terms(node))} if parent else {}
    for child in node.children:
        own |= _parents(child)
    return own


def organism_trees(definition: WDKSearch) -> dict[str, dict[str, frozenset[str]]]:
    """The leaves under each parent entry, by each organism parameter the search
    draws as a tree."""
    trees: dict[str, dict[str, frozenset[str]]] = {}
    for param in definition.parameters or []:
        match param.vocabulary:
            case WDKTreeBoxVocabNode() as root if param.is_organism:
                trees[param.name] = _parents(root)
            case _:
                pass
    return trees


__all__ = ["organism_trees"]
