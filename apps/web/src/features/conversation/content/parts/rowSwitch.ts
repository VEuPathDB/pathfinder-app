import type { FollowUpRow } from "@strategist/shared";
import type { ThreadMode } from "@strategist/shared/generated/types/ThreadMode";

import { THREAD_MODE_LABELS } from "@/lib/threadModes";

export interface RowSwitch {
  mode: ThreadMode;
  note: string | null;
}

export function rowSwitch(
  mode: ThreadMode,
  kind: FollowUpRow["kind"],
): RowSwitch | null {
  if (kind === "build" && mode !== "build") return { mode: "build", note: null };
  if (kind === "ask" && mode === "build") {
    return { mode: "auto", note: `switches to ${THREAD_MODE_LABELS.auto}` };
  }
  return null;
}
