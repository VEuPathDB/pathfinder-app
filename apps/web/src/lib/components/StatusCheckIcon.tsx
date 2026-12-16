import type { SVGProps } from "react";

import { cn } from "@/lib/utils/cn";

/**
 * Filled circular status checkmark using `currentColor` for the badge and
 * `--success-foreground` for the inner check stroke so it adapts across light,
 * dark, high-contrast, and Okabe-Ito color-vision-safe palettes.
 */
export function StatusCheckIcon({ className, ...props }: SVGProps<SVGSVGElement>) {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      className={cn("status-check-icon size-4 shrink-0 text-success", className)}
      {...props}
    >
      <circle cx="10" cy="10" r="9" fill="currentColor" />
      <path
        d="M6.25 10.25L8.75 12.75L13.75 7.5"
        fill="none"
        stroke="hsl(var(--success-foreground))"
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
