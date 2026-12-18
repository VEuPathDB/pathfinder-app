"use client";

import type { SiteResponse } from "@strategist/shared";
import { Fragment, type ReactElement } from "react";

import { siteGeneUrl } from "@/lib/sites/siteAppUrl";

function GeneRefList({
  prefix,
  geneIds,
  activeSite,
  className,
}: {
  prefix: string;
  geneIds: readonly string[];
  activeSite?: SiteResponse | null | undefined;
  className: string;
}): ReactElement {
  return (
    <span className={className}>
      {prefix}
      {geneIds.map((geneId, idx) => {
        const url =
          activeSite !== undefined && activeSite !== null
            ? siteGeneUrl(activeSite, geneId)
            : null;
        return (
          <Fragment key={geneId}>
            {idx > 0 && ", "}
            {url === null ? (
              geneId
            ) : (
              <a
                href={url}
                target="_blank"
                rel="noreferrer"
                className="underline underline-offset-2 hover:opacity-80"
              >
                {geneId}
              </a>
            )}
          </Fragment>
        );
      })}
    </span>
  );
}

export function AnchorSummary({
  held,
  notHeld,
  activeSite,
}: {
  held: readonly string[];
  notHeld: readonly string[];
  activeSite?: SiteResponse | null | undefined;
}): ReactElement | null {
  if (held.length === 0 && notHeld.length === 0) return null;
  return (
    <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-xs">
      {held.length > 0 && (
        <GeneRefList
          prefix="Reference genes included: "
          geneIds={held}
          activeSite={activeSite}
          className="text-success"
        />
      )}
      {notHeld.length > 0 && (
        <GeneRefList
          prefix="Reference genes dropped: "
          geneIds={notHeld}
          activeSite={activeSite}
          className="rounded border border-warning/30 bg-warning/15 px-1.5 py-0.5 text-warning"
        />
      )}
    </div>
  );
}
