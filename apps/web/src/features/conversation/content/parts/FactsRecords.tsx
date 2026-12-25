"use client";

import type { ReactElement, ReactNode } from "react";
import type { ListedFact, SourceFact } from "@strategist/shared";

import { ExhibitTable } from "@/features/conversation/thread/ExhibitTable";

import { GeneIdGrid } from "./GeneIdGrid";

const PAGE_SIZE = 10;
const ROW_WORDS = 3;
const RECORD_COLUMNS_WITH_STEP = [
  { head: "Gene" },
  { head: "Product" },
  { head: "Organism" },
  { head: "Step" },
  { head: "Details" },
];
const RECORD_COLUMNS_NO_STEP = [
  { head: "Gene" },
  { head: "Product" },
  { head: "Organism" },
  { head: "Details" },
];
const VALUE_COLUMNS = [{ head: "Value" }];

export function RecordLink({ url, text }: { url: string; text: string }): ReactElement {
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      className="whitespace-nowrap text-primary underline-offset-2 hover:underline"
    >
      {text}
    </a>
  );
}

function details(source: SourceFact): string {
  const count = (source.orthologs ?? []).length;
  const values = source.values ?? [];
  const words = values.slice(0, ROW_WORDS);
  if (values.length > ROW_WORDS)
    words.push(`${(values.length - ROW_WORDS).toLocaleString()} more`);
  if (count > 0)
    words.push(`${count.toLocaleString()} ${count === 1 ? "ortholog" : "orthologs"}`);
  return words.join(", ");
}

function deriveOrthologUrl(
  sourceUrl: string,
  sourceRecordId: string | undefined,
  orthologId: string,
): string {
  if (
    sourceUrl === "" ||
    sourceRecordId == null ||
    sourceRecordId === "" ||
    orthologId === ""
  )
    return "";
  for (const candidate of [encodeURIComponent(sourceRecordId), sourceRecordId]) {
    const suffix = `/${candidate}`;
    if (sourceUrl.endsWith(suffix)) {
      return `${sourceUrl.slice(0, -candidate.length)}${encodeURIComponent(orthologId)}`;
    }
  }
  return "";
}

export function Titled({
  title,
  testId,
  children,
}: {
  title: ReactNode;
  testId?: string;
  children: ReactElement;
}): ReactElement {
  return (
    <div data-testid={testId} className="mt-3">
      <div className="mb-1 font-medium">{title}</div>
      {children}
    </div>
  );
}

export function RecordsTable({
  title,
  sources,
  testId,
}: {
  title: string;
  sources: readonly SourceFact[];
  testId: string;
}): ReactElement | null {
  if (sources.length === 0) return null;
  const showStep = sources.some((source) => (source.stepName ?? "").trim() !== "");
  return (
    <Titled title={title}>
      <ExhibitTable
        columns={showStep ? RECORD_COLUMNS_WITH_STEP : RECORD_COLUMNS_NO_STEP}
        pageSize={PAGE_SIZE}
        items={sources}
        renderRow={(source, index) => ({
          key: `${source.url}-${String(index)}`,
          testId,
          cells: [
            <RecordLink
              key="gene"
              url={source.url}
              text={
                (source.recordId ?? "") === "" ? source.url : (source.recordId ?? "")
              }
            />,
            source.product ?? "",
            <span key="organism" className="whitespace-nowrap">
              {source.organism ?? ""}
            </span>,
            ...(showStep ? [source.stepName ?? ""] : []),
            details(source),
          ],
        })}
      />
    </Titled>
  );
}

export function OrthologTables({
  sources,
}: {
  sources: readonly SourceFact[];
}): ReactElement | null {
  const byRecordId = new Map<string, SourceFact>();
  for (const source of sources) {
    if (source.recordId !== undefined && source.recordId !== "") {
      byRecordId.set(source.recordId, source);
    }
  }
  const rows = sources.flatMap((source) =>
    (source.orthologs ?? []).map((ortholog, index) => {
      const enriched = byRecordId.get(ortholog.geneId);
      const explicitUrl = (ortholog.url ?? "").trim();
      const orthologUrl =
        explicitUrl !== ""
          ? explicitUrl
          : enriched !== undefined
            ? enriched.url
            : deriveOrthologUrl(source.url, source.recordId, ortholog.geneId);
      return {
        key: `${source.url}-${ortholog.geneId}-${String(index)}`,
        sourceUrl: source.url,
        sourceId: source.recordId ?? source.url,
        geneId: ortholog.geneId,
        orthologUrl,
        organism: ortholog.organism ?? "",
        product: enriched?.product ?? "",
      };
    }),
  );
  if (rows.length === 0) return null;
  const showProduct = rows.some((row) => row.product !== "");
  const columns = [
    { head: "Gene" },
    { head: "Ortholog" },
    { head: "Organism" },
    ...(showProduct ? [{ head: "Product" }] : []),
  ];
  return (
    <Titled
      title={`Orthologs (${rows.length.toLocaleString()})`}
      testId="facts-orthologs"
    >
      <ExhibitTable
        columns={columns}
        pageSize={PAGE_SIZE}
        items={rows}
        renderRow={(row) => ({
          key: row.key,
          testId: "facts-ortholog",
          cells: [
            <RecordLink key="gene" url={row.sourceUrl} text={row.sourceId} />,
            row.orthologUrl !== "" ? (
              <RecordLink key="ortholog" url={row.orthologUrl} text={row.geneId} />
            ) : (
              row.geneId
            ),
            row.organism,
            ...(showProduct ? [row.product] : []),
          ],
        })}
      />
    </Titled>
  );
}

export function ListedTables({
  listed,
  sources = [],
}: {
  listed: readonly ListedFact[];
  sources?: readonly SourceFact[];
}): ReactElement[] {
  const byRecordId = new Map<string, SourceFact>();
  for (const source of sources) {
    if (source.recordId !== undefined && source.recordId !== "") {
      byRecordId.set(source.recordId, source);
    }
  }
  return listed.map((listing) => {
    const records = listing.records ?? [];
    const name =
      listing.stepName !== undefined && listing.stepName !== ""
        ? listing.stepName
        : listing.stepId;
    const enriched = records.some((r) => byRecordId.has(r.recordId));
    const title = `Genes from ${name} (${records.length.toLocaleString()})`;
    if (!enriched) {
      return (
        <Titled key={listing.stepId} title={title} testId="facts-listed">
          <GeneIdGrid records={records} />
        </Titled>
      );
    }
    return (
      <Titled key={listing.stepId} title={title} testId="facts-listed">
        <ExhibitTable
          columns={RECORD_COLUMNS_NO_STEP}
          pageSize={PAGE_SIZE}
          items={records}
          renderRow={(record) => {
            const match = byRecordId.get(record.recordId);
            return {
              key: record.recordId,
              cells: [
                <RecordLink key="gene" url={record.url} text={record.recordId} />,
                match?.product ?? "--",
                <span key="organism" className="whitespace-nowrap">
                  {match?.organism ?? "--"}
                </span>,
                match !== undefined ? details(match) : "",
              ],
            };
          }}
        />
      </Titled>
    );
  });
}

export function MoreValueTables({
  sources,
}: {
  sources: readonly SourceFact[];
}): ReactElement[] {
  return sources
    .filter((source) => (source.values ?? []).length > ROW_WORDS)
    .map((source) => (
      <Titled
        key={source.url}
        title={`More of ${source.recordId ?? source.url}`}
        testId="facts-more-values"
      >
        <ExhibitTable
          columns={VALUE_COLUMNS}
          pageSize={PAGE_SIZE}
          items={(source.values ?? []).slice(ROW_WORDS)}
          renderRow={(value, index) => ({
            key: `${value}-${String(index)}`,
            testId: "facts-more-value",
            cells: [value],
          })}
        />
      </Titled>
    ));
}
