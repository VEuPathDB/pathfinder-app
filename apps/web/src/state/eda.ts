import { useState } from "react";
import type { EdaAnalysisState, EdaEntityCount, EdaViz } from "@strategist/shared";
import type { EdaComputeSummary } from "@strategist/shared/generated/types/EdaComputeSummary";

import type { VolcanoThresholds } from "@/lib/components/charts/types";

import { createStore } from "./middleware";

interface EdaBinding {
  siteId: string;
  datasetId: string;
  analysisId: string;
}

export interface EdaAnalysisSnapshot {
  analysisId: string;
  revision: number | null;
  siteId: string;
  datasetId: string;
  studyId: string;
  studyDisplayName: string;
  displayName: string;
  numFilters: number;
  numComputations: number;
  filterSummaries: string[];
  entityCounts: EdaEntityCount[];
  canExportRows: boolean;
  analysisUrl: string | null;
  compute: EdaComputeSummary | null;
}

const DEFAULT_THRESHOLDS: VolcanoThresholds = {
  effectSizeThreshold: 1,
  significanceThreshold: 0.05,
  direction: "upAndDown",
};

interface EdaSlice {
  binding: EdaBinding | null;
  analysis: EdaAnalysisSnapshot | null;
  viz: Record<string, EdaViz>;
  vizHistory: EdaViz[];
  activeVizIndex: number;
  volcanoThresholds: VolcanoThresholds;
}

export interface EdaState extends EdaSlice {
  applyAnalysisState: (payload: EdaAnalysisState) => void;
  applyViz: (payload: EdaViz) => void;
  selectViz: (index: number) => void;
  reset: () => void;
}

const INITIAL: EdaSlice = {
  binding: null,
  analysis: null,
  viz: {},
  vizHistory: [],
  activeVizIndex: 0,
  volcanoThresholds: DEFAULT_THRESHOLDS,
};

function thresholdsFromViz(payload: EdaViz): VolcanoThresholds | null {
  const effectSize = payload.effectSizeThreshold ?? null;
  const significance = payload.significanceThreshold ?? null;
  const direction = payload.effectDirection ?? null;
  if (effectSize === null || significance === null || direction === null) return null;
  return {
    effectSizeThreshold: effectSize,
    significanceThreshold: significance,
    direction,
    useAdjustedPValue: payload.useAdjustedPValue === true,
  };
}

function vizIdentityKey(payload: EdaViz): string {
  if (payload.artifactId != null && payload.artifactId !== "") {
    return `artifact:${payload.artifactId}`;
  }
  const a = payload.comparison?.groupA.join("|") ?? "";
  const b = payload.comparison?.groupB.join("|") ?? "";
  return `${payload.analysisId}:${payload.chart}:${a}::${b}:${payload.caption ?? ""}`;
}

function upsertVizHistory(
  history: readonly EdaViz[],
  payload: EdaViz,
): {
  next: EdaViz[];
  insertedIndex: number | null;
} {
  const key = vizIdentityKey(payload);
  const existing = history.findIndex((item) => vizIdentityKey(item) === key);
  if (existing < 0) {
    const next = [...history, payload];
    return { next, insertedIndex: next.length - 1 };
  }
  const prev = history[existing]!;
  // Keep loaded points/ids if a hydrated copy updates or a compact copy replays.
  const merged =
    prev.points.length > 0 && payload.points.length === 0
      ? {
          ...payload,
          points: prev.points,
          retainedUpIds: prev.retainedUpIds,
          retainedDownIds: prev.retainedDownIds,
        }
      : payload;
  const next = history.map((item, idx) => (idx === existing ? merged : item));
  return { next, insertedIndex: null };
}

/** A part supersedes the state it holds unless it names an older revision of
 * the same analysis. */
function supersedes(
  current: EdaAnalysisSnapshot | null,
  payload: EdaAnalysisState,
): boolean {
  if (current === null) return true;
  if (current.analysisId !== payload.analysisId) return true;
  if (current.revision === null || payload.revision === null) return true;
  return payload.revision >= current.revision;
}

export function analysisSnapshotOf(payload: EdaAnalysisState): EdaAnalysisSnapshot {
  return {
    analysisId: payload.analysisId,
    revision: payload.revision,
    siteId: payload.siteId,
    datasetId: payload.datasetId,
    studyId: payload.studyId,
    studyDisplayName: payload.studyDisplayName,
    displayName: payload.displayName,
    numFilters: payload.numFilters,
    numComputations: payload.numComputations,
    filterSummaries: payload.filterSummaries,
    entityCounts: payload.entityCounts,
    canExportRows: payload.canExportRows,
    analysisUrl: payload.analysisUrl ?? null,
    compute: payload.compute ?? null,
  };
}

export const useEdaStore = createStore<EdaState>("EdaStore", (set) => ({
  ...INITIAL,

  applyAnalysisState: (payload) =>
    set((s) => {
      if (!supersedes(s.analysis, payload)) return s;
      const switched = s.analysis?.analysisId !== payload.analysisId;
      return {
        binding: {
          siteId: payload.siteId,
          datasetId: payload.datasetId,
          analysisId: payload.analysisId,
        },
        analysis: analysisSnapshotOf(payload),
        ...(switched
          ? {
              viz: {},
              vizHistory: [],
              activeVizIndex: 0,
              volcanoThresholds: DEFAULT_THRESHOLDS,
            }
          : {}),
      };
    }),

  applyViz: (payload) =>
    set((s) => {
      if (s.analysis?.analysisId !== payload.analysisId) return s;
      const { next, insertedIndex } = upsertVizHistory(s.vizHistory, payload);
      const nextIndex = insertedIndex ?? s.activeVizIndex;
      const active = next[nextIndex] ?? payload;
      const thresholds = thresholdsFromViz(active);
      return {
        viz: { ...s.viz, [active.chart]: active },
        vizHistory: next,
        activeVizIndex: nextIndex,
        ...(thresholds !== null ? { volcanoThresholds: thresholds } : {}),
      };
    }),

  selectViz: (index) =>
    set((s) => {
      if (index < 0 || index >= s.vizHistory.length) return s;
      const selected = s.vizHistory[index];
      if (selected === undefined) return s;
      const thresholds = thresholdsFromViz(selected);
      return {
        activeVizIndex: index,
        viz: { ...s.viz, [selected.chart]: selected },
        ...(thresholds !== null ? { volcanoThresholds: thresholds } : {}),
      };
    }),

  reset: () => set({ ...INITIAL }),
}));

type EdaHydratablePart =
  { kind: "analysis-state"; data: EdaAnalysisState } | { kind: "viz"; data: EdaViz };

/** Feed one rendered data part into the store so the tab and the thread show
 * the same analysis. */
export function useHydrateEdaPart(part: EdaHydratablePart): void {
  const [appliedData, setAppliedData] = useState<unknown>(null);
  if (appliedData !== part.data) {
    setAppliedData(part.data);
    queueMicrotask(() => {
      const store = useEdaStore.getState();
      if (part.kind === "analysis-state") store.applyAnalysisState(part.data);
      else store.applyViz(part.data);
    });
  }
}
