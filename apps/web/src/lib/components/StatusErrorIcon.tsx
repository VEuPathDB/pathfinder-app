import type { SVGProps } from "react";

import { cn } from "@/lib/utils/cn";

/**
 * Filled circular status error icon using `currentColor` for the badge and
 * `--destructive-foreground` for the inner X stroke so it adapts across light,
 * dark, high-contrast, and Okabe-Ito color-vision-safe palettes.
 */
export function StatusErrorIcon({ className, ...props }: SVGProps<SVGSVGElement>) {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      className={cn("status-error-icon size-4 shrink-0 text-destructive", className)}
      {...props}
    >
      <circle cx="10" cy="10" r="9" fill="currentColor" />
      <path
        d="M7 7L13 13M13 7L7 13"
        fill="none"
        stroke="hsl(var(--destructive-foreground))"
        strokeWidth="2.1"
        strokeLinecap="round"
      />
    </svg>
  );
}
