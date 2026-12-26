import { FlaskConical, NotebookText, Workflow, type LucideIcon } from "lucide-react";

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
  iconOnly: boolean;
  open: boolean;
  hasUpdate: boolean;
  toggle: () => void;
}

const PANELS: {
  id: RightRailPanel;
  icon: LucideIcon;
  label: string;
  iconOnly: boolean;
}[] = [
  { id: "strategy", icon: Workflow, label: "Strategy", iconOnly: false },
  { id: "notes", icon: NotebookText, label: "Notes", iconOnly: true },
  { id: "study", icon: FlaskConical, label: "Study", iconOnly: false },
];

export function useRailPanels(source: RailSource): RailPanelButton[] {
  const openPanel = useRightRailStore((s) => s.openPanel);
  const lastSeen = lastSeenFor(
    useRightRailStore((s) => s.lastSeen),
    source.key,
  );
  const togglePanel = useRightRailStore((s) => s.togglePanel);
  const isShared = source.owner === null;
  const studyOpen = source.study !== null;
  const activity = computeRailActivity(useChatHelpers().messages);
  const strategyStepCount = countStrategySteps(source.strategy?.steps ?? []);
  const hasUpdate: Record<RightRailPanel, boolean> = {
    strategy: lastSeen.strategyStepCount !== strategyStepCount,
    notes: lastSeen.notesCount !== activity.notesCount,
    study: lastSeen.studyCount !== activity.studyCount,
  };
  const markers: Record<RightRailPanel, Partial<typeof lastSeen>> = {
    strategy: { strategyStepCount },
    notes: { notesCount: activity.notesCount },
    study: { studyCount: activity.studyCount },
  };
  return PANELS.filter(({ id }) => {
    if (id === "strategy") return isShared;
    if (id === "notes") return !isShared;
    return studyOpen || activity.studyCount > 0 || openPanel === "study";
  }).map(({ id, icon, label, iconOnly }) => ({
    id,
    icon,
    label,
    iconOnly,
    open: openPanel === id,
    hasUpdate: hasUpdate[id],
    toggle: () => togglePanel(source.key, id, markers[id]),
  }));
}
