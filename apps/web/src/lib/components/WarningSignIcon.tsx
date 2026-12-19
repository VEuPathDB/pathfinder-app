import type { SVGProps } from "react";

/**
 * Solid yellow road-sign warning triangle for non-text status indicators.
 * Keeps dark amber strictly for readable warning text while making warning
 * glyphs immediately scannable across light and dark grounds.
 */
export function WarningSignIcon({ className, ...props }: SVGProps<SVGSVGElement>) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      data-icon="warning-sign"
      className={className}
      {...props}
    >
      <path
        d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0Z"
        fill="#FACC15"
        stroke="#854D0E"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
      <rect x="11" y="8.5" width="2" height="6" rx="1" fill="#18181B" />
      <circle cx="12" cy="17.25" r="1.2" fill="#18181B" />
    </svg>
  );
}
