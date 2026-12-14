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
  running: { Icon: Loader2, className: "animate-spin text-primary" },
  ok: { Icon: Check, className: "text-success" },
  empty: { Icon: CircleSlash, className: "text-warning" },
  warn: { Icon: TriangleAlert, className: "text-warning" },
  error: { Icon: X, className: "text-destructive" },
  corrected: { Icon: RotateCcw, className: "text-foreground/75" },
  denied: { Icon: Ban, className: "text-muted-foreground" },
  "awaiting-approval": { Icon: ShieldAlert, className: "text-warning" },
  stopped: { Icon: CircleDashed, className: "text-muted-foreground" },
};

export const WORK_STATUS_GLYPHS: Record<ShownStatus, TraceGlyph> = {
  running: { Icon: Loader2, className: "animate-spin text-primary" },
  waiting: { Icon: Loader2, className: "animate-spin text-warning" },
  ok: { Icon: Check, className: "text-success" },
  empty: { Icon: CircleSlash, className: "text-warning" },
  warn: { Icon: TriangleAlert, className: "text-warning" },
  corrected: { Icon: RotateCcw, className: "text-foreground/75" },
  failed: { Icon: X, className: "text-destructive" },
  declined: { Icon: Ban, className: "text-warning" },
  stopped: { Icon: CircleDashed, className: "text-muted-foreground" },
};

export interface LineTone {
  mark: string;
  text: string;
  result: string;
}

const PLAIN = "text-foreground";
const READABLE = "text-foreground/80";
const MUTED = "text-muted-foreground";

export const LINE_TONES: Record<ShownStatus, LineTone> = {
  running: { mark: "animate-pulse text-primary", text: PLAIN, result: READABLE },
  waiting: { mark: "animate-pulse text-warning", text: PLAIN, result: READABLE },
  ok: { mark: "text-success", text: PLAIN, result: READABLE },
  empty: { mark: "text-warning", text: PLAIN, result: READABLE },
  warn: { mark: "text-warning", text: PLAIN, result: READABLE },
  corrected: { mark: "text-foreground/75", text: PLAIN, result: READABLE },
  failed: {
    mark: "text-destructive",
    text: "text-destructive",
    result: "text-destructive",
  },
  declined: { mark: "text-warning", text: "text-warning", result: "text-warning" },
  stopped: { mark: MUTED, text: MUTED, result: MUTED },
};
