"use client";

import { Circle } from "lucide-react";

import type { Verdict } from "./reviewModel";

export function ReviewVerdict({ verdict }: { verdict: Verdict }) {
  return (
    <div role="status" data-testid="review-verdict">
      <div className="flex items-start gap-2.5 rounded-lg bg-muted px-3 py-2.5">
        <span className="mt-0.5 shrink-0 text-muted-foreground">
          <Circle className="size-4" aria-hidden />
        </span>
        <div className="min-w-0">
          <p className="text-sm font-semibold text-foreground">{verdict.title}</p>
          {verdict.detail !== null && (
            <p className="text-xs leading-relaxed text-muted-foreground">
              {verdict.detail}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
