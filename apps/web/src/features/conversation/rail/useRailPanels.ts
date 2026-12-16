import { FlaskConical, Workflow, type LucideIcon } from "lucide-react";

import { countStrategySteps } from "@/lib/strategy/stepCount";
import {
  lastSeenFor,
  useRightRailStore,
  type RightRailPanel,
} from "@/state/useRightRailStore";

import { useChatHelpers } from "../runtime/chatHelpersContext";
import { computeRailActivity } from "./railActivity";
import type { RailSource } from "./railSource";

export interface RailPanelButton {
  id: RightRailPanel;
  icon: LucideIcon;
  label: string;
  open: boolean;
  hasUpdate: boolean;
  toggle: () => void;
}

const PANELS: { id: RightRailPanel; icon: LucideIcon; label: string }[] = [
  { id: "strategy", icon: Workflow, label: "Strategy" },
  { id: "study", icon: FlaskConical, label: "Study" },
];

export function useRailPanels(source: RailSource): RailPanelButton[] {
  const openPanel = useRightRailStore((s) => s.openPanel);
  const lastSeen = lastSeenFor(
    useRightRailStore((s) => s.lastSeen),
    source.key,
  );
  const togglePanel = useRightRailStore((s) => s.togglePanel);
  const studyOpen = source.study !== null;
  const activity = computeRailActivity(useChatHelpers().messages);
  const strategyStepCount = countStrategySteps(source.strategy?.steps ?? []);
  const hasUpdate: Record<RightRailPanel, boolean> = {
    strategy:
      lastSeen.strategyStepCount !== strategyStepCount ||
      lastSeen.strategyActivityCount !== activity.strategyActivityCount,
    study: lastSeen.studyCount !== activity.studyCount,
  };
  const markers: Record<RightRailPanel, Partial<typeof lastSeen>> = {
    strategy: {
      strategyStepCount,
      strategyActivityCount: activity.strategyActivityCount,
    },
    study: { studyCount: activity.studyCount },
  };
  return PANELS.filter(
    ({ id }) =>
      id !== "study" || studyOpen || activity.studyCount > 0 || openPanel === "study",
  ).map(({ id, icon, label }) => ({
    id,
    icon,
    label,
    open: openPanel === id,
    hasUpdate: hasUpdate[id],
    toggle: () => togglePanel(source.key, id, markers[id]),
  }));
}
