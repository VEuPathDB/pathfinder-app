"use client";

import { useAuiState } from "@assistant-ui/react";
import type {
  GenePreview as GenePreviewData,
  KnownDataPartKind,
} from "@strategist/shared";
import { genePreviewSchema } from "@strategist/shared/generated/zod/genePreviewSchema";
import type { ReactElement } from "react";

import { protocolPart, type StructuralPart } from "../../parts";

const GENE_PREVIEW_KIND: KnownDataPartKind = "data-gene-preview";

export function lastPreview(
  content: readonly StructuralPart[],
): GenePreviewData | null {
  const last = content
    .filter((each) => protocolPart(each).type === GENE_PREVIEW_KIND)
    .at(-1);
  return last === undefined
    ? null
    : (genePreviewSchema.safeParse(last.data).data ?? null);
}

function FullTableLink({ url }: { url: string }): ReactElement {
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      className="mt-1 inline-block px-2 text-xs font-medium text-primary underline-offset-2 hover:underline"
    >
      Open the full table
    </a>
  );
}

export function GenePreview({ data }: { data: GenePreviewData }): ReactElement | null {
  const genes = data.genes ?? [];
  const notRead = data.notRead ?? null;
  if (notRead === null && genes.length === 0) return null;
  return (
    <section
      data-testid="gene-preview"
      aria-label="First genes of the result"
      className="mt-3 max-w-md"
    >
      {notRead === null ? (
        <ul className="space-y-0.5">
          {genes.map((gene) => (
            <li key={gene.recordId} className="px-2 py-1 text-xs">
              <span className="font-mono">{gene.recordId}</span>
              <span className="block truncate text-muted-foreground">
                {gene.product}
              </span>
              <span className="block truncate text-muted-foreground italic">
                {gene.organism}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="px-2 text-xs text-muted-foreground">
          {`The site did not return the first genes: ${notRead.reason}`}
        </p>
      )}
      <FullTableLink url={data.url} />
    </section>
  );
}

export function GenePreviewUnderReply(): ReactElement | null {
  const content = useAuiState((s) => s.message.content);
  const data = lastPreview(content);
  return data === null ? null : <GenePreview data={data} />;
}
