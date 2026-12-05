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

export interface LineTone {
  mark: string;
  text: string;
}

const PLAIN = "text-foreground/80";

export const LINE_TONES: Record<ShownStatus, LineTone> = {
  running: { mark: "animate-pulse text-muted-foreground", text: PLAIN },
  waiting: { mark: "animate-pulse text-warning", text: PLAIN },
  ok: { mark: "text-success", text: PLAIN },
  empty: { mark: "text-warning", text: PLAIN },
  warn: { mark: "text-warning", text: PLAIN },
  corrected: { mark: "text-muted-foreground", text: PLAIN },
  failed: { mark: "text-destructive", text: "text-destructive" },
  declined: { mark: "text-warning", text: "text-warning" },
  stopped: { mark: "text-muted-foreground", text: "text-muted-foreground" },
};
