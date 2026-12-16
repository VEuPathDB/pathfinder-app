"use client";

import { combineOpEnum } from "@strategist/shared";

/**
 * High-contrast VEuPathDB-aligned Boolean Venn icons. Selected regions use
 * vivid `--kind-leaf` (which adapts to dark mode and Okabe-Ito colorblind mode)
 * over opaque `--card` backing with crisp `non-scaling-stroke` outlines.
 */
export function VennIcon({
  operator,
  width = 22,
}: {
  operator: string;
  width?: number;
}) {
  const stroke = "hsl(var(--foreground) / 0.75)";
  const unselected = "hsl(var(--muted))";
  const highlight = "hsl(var(--kind-leaf))";
  const bg = "hsl(var(--card))";

  // Circles at (9.5, 9) and (18.5, 9), r = 7.25.
  // Intersection points lie at x = 14, y = 9 +- sqrt(7.25^2 - 4.5^2) = 9 +- 5.6844.
  const overlapPath =
    "M14 3.3156 A7.25 7.25 0 0 1 14 14.6844 A7.25 7.25 0 0 1 14 3.3156 Z";

  return (
    <svg
      width={width}
      height={Math.round((width * 18) / 28)}
      viewBox="0 0 28 18"
      aria-hidden="true"
    >
      {/* Opaque card backing keeps fills uniform across light, dark, and tinted rows */}
      {operator === combineOpEnum.COLOCATE ? (
        <>
          <circle cx="6.5" cy="9" r="5" fill={bg} />
          <circle cx="21.5" cy="9" r="5" fill={bg} />
        </>
      ) : (
        <>
          <circle cx="9.5" cy="9" r="7.25" fill={bg} />
          <circle cx="18.5" cy="9" r="7.25" fill={bg} />
        </>
      )}

      {operator === combineOpEnum.UNION && (
        <>
          <circle cx="9.5" cy="9" r="7.25" fill={highlight} />
          <circle cx="18.5" cy="9" r="7.25" fill={highlight} />
        </>
      )}
      {operator === combineOpEnum.INTERSECT && (
        <>
          <circle cx="9.5" cy="9" r="7.25" fill={unselected} />
          <circle cx="18.5" cy="9" r="7.25" fill={unselected} />
          <path d={overlapPath} fill={bg} />
          <path d={overlapPath} fill={highlight} />
        </>
      )}
      {operator === combineOpEnum.LONLY && (
        <>
          <circle cx="18.5" cy="9" r="7.25" fill={unselected} />
          <circle cx="9.5" cy="9" r="7.25" fill={bg} />
          <circle cx="9.5" cy="9" r="7.25" fill={highlight} />
        </>
      )}
      {operator === combineOpEnum.RONLY && (
        <>
          <circle cx="9.5" cy="9" r="7.25" fill={unselected} />
          <circle cx="18.5" cy="9" r="7.25" fill={bg} />
          <circle cx="18.5" cy="9" r="7.25" fill={highlight} />
        </>
      )}
      {operator === combineOpEnum.MINUS && (
        <>
          <circle cx="9.5" cy="9" r="7.25" fill={highlight} />
          <circle cx="18.5" cy="9" r="7.25" fill={bg} />
          <circle cx="18.5" cy="9" r="7.25" fill={unselected} />
        </>
      )}
      {operator === combineOpEnum.RMINUS && (
        <>
          <circle cx="18.5" cy="9" r="7.25" fill={highlight} />
          <circle cx="9.5" cy="9" r="7.25" fill={bg} />
          <circle cx="9.5" cy="9" r="7.25" fill={unselected} />
        </>
      )}
      {operator === combineOpEnum.COLOCATE && (
        <>
          <circle cx="6.5" cy="9" r="5" fill={highlight} fillOpacity="0.65" />
          <circle cx="21.5" cy="9" r="5" fill={highlight} fillOpacity="0.65" />
          <path
            d="M12.5 9H15.5"
            stroke={stroke}
            strokeWidth="1.4"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
          <path
            d="M12.5 9l1.2-1.2M12.5 9l1.2 1.2"
            stroke={stroke}
            strokeWidth="1.25"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
          <path
            d="M15.5 9l-1.2-1.2M15.5 9l-1.2 1.2"
            stroke={stroke}
            strokeWidth="1.25"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
        </>
      )}

      {operator === combineOpEnum.COLOCATE ? (
        <>
          <circle
            cx="6.5"
            cy="9"
            r="5"
            fill="none"
            stroke={stroke}
            strokeWidth="1.25"
            vectorEffect="non-scaling-stroke"
          />
          <circle
            cx="21.5"
            cy="9"
            r="5"
            fill="none"
            stroke={stroke}
            strokeWidth="1.25"
            vectorEffect="non-scaling-stroke"
          />
        </>
      ) : (
        <>
          <circle
            cx="9.5"
            cy="9"
            r="7.25"
            fill="none"
            stroke={stroke}
            strokeWidth="1.25"
            vectorEffect="non-scaling-stroke"
          />
          <circle
            cx="18.5"
            cy="9"
            r="7.25"
            fill="none"
            stroke={stroke}
            strokeWidth="1.25"
            vectorEffect="non-scaling-stroke"
          />
        </>
      )}
    </svg>
  );
}
