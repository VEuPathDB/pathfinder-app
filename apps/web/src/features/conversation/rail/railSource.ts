import type { Strategy } from "@strategist/shared";

import type { EdaAnalysisSnapshot } from "@/state/eda";

export interface StrategyActions {
  refresh: { run: () => void; pending: boolean };
  removeSteps: (stepIds: string[]) => void;
}

export interface OwnerRail {
  conversationId: string;
  strategy: StrategyActions;
  openStudy: () => void;
}

export interface RailSource {
  key: string;
  siteId: string;
  strategy: Strategy | null;
  study: EdaAnalysisSnapshot | null;
  owner: OwnerRail | null;
}
