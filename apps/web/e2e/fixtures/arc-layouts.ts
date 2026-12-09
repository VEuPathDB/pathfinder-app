/**
 * The step layout each build arc leaves, as its UAT flow's Expect column names
 * it. The searches are the site's own; the organism, the ids and the counts are
 * read from the site at run time, never from here.
 */

import { COMBINE_SEARCH_NAME, type AstNode } from "./ast";

export const TAXON = "GenesByTaxon";
export const SIGNAL_PEPTIDE = "GenesWithSignalPeptide";

/** A tree's shape: its step count, its searches and its combine operators, sorted. */
export interface Layout {
  steps: number;
  searches: string[];
  operators: string[];
}

export const LAYOUTS = {
  singleBuild: { steps: 1, searches: [TAXON], operators: [] },
  singleSignal: { steps: 1, searches: [SIGNAL_PEPTIDE], operators: [] },
  singleUnion: { steps: 3, searches: [TAXON, TAXON], operators: ["UNION"] },
  singleIntersect: { steps: 3, searches: [TAXON, TAXON], operators: ["INTERSECT"] },
} satisfies Record<string, Layout>;

/** The shape of a stored tree, in the form `LAYOUTS` states it. */
export function layoutOf(nodes: readonly AstNode[]): Layout {
  return {
    steps: nodes.length,
    searches: nodes
      .filter((node) => node.searchName !== COMBINE_SEARCH_NAME)
      .map((node) => node.searchName ?? "")
      .sort(),
    operators: nodes
      .filter((node) => node.searchName === COMBINE_SEARCH_NAME)
      .map((node) => node.operator ?? "")
      .sort(),
  };
}
