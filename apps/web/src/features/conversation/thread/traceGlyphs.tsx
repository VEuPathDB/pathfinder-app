import {
  Ban,
  Check,
  CircleDashed,
  CircleSlash,
  Loader2,
  RotateCcw,
  ShieldAlert,
  TriangleAlert,
  X,
  type LucideIcon,
} from "lucide-react";
import type { TraceRowStatus } from "@veupathdb/assistant-client";

import type { ShownStatus } from "./workLines";

export interface TraceGlyph {
  Icon: LucideIcon;
  className: string;
}

/**
 * One glyph per row status. A call that found nothing and a call that found
 * something never read the same, so the silent zero stays visible.
 */
export const TRACE_GLYPHS: Record<TraceRowStatus, TraceGlyph> = {
  running: { Icon: Loader2, className: "animate-spin text-muted-foreground" },
  ok: { Icon: Check, className: "text-success" },
  empty: { Icon: CircleSlash, className: "text-warning" },
  warn: { Icon: TriangleAlert, className: "text-warning" },
  error: { Icon: X, className: "text-destructive" },
  corrected: { Icon: RotateCcw, className: "text-muted-foreground" },
  denied: { Icon: Ban, className: "text-muted-foreground" },
  "awaiting-approval": { Icon: ShieldAlert, className: "text-warning" },
  stopped: { Icon: CircleDashed, className: "text-muted-foreground" },
};

export const LINE_GLYPHS: Record<ShownStatus, TraceGlyph> = {
  running: TRACE_GLYPHS.running,
  waiting: TRACE_GLYPHS["awaiting-approval"],
  ok: TRACE_GLYPHS.ok,
  empty: TRACE_GLYPHS.empty,
  warn: TRACE_GLYPHS.warn,
  corrected: TRACE_GLYPHS.corrected,
  failed: TRACE_GLYPHS.error,
  declined: TRACE_GLYPHS.denied,
  stopped: TRACE_GLYPHS.stopped,
};
