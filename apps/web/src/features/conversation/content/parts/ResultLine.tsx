"use client";

import { useAuiState } from "@assistant-ui/react";
import type {
  KnownDataPartKind,
  ResultLine as ResultLineData,
} from "@strategist/shared";
import { resultLineSchema } from "@strategist/shared/generated/zod/resultLineSchema";
import { Fragment, type ReactElement } from "react";
import { protocolPart, type StructuralPart } from "../../parts";
import { useReadOnlyThread } from "../../readOnlyThread";

const RESULT_LINE_KIND: KnownDataPartKind = "data-result-line";

function lastLine(content: readonly StructuralPart[]): ResultLineData | null {
  const last = content
    .filter((each) => protocolPart(each).type === RESULT_LINE_KIND)
    .at(-1);
  return last === undefined
    ? null
    : (resultLineSchema.safeParse(last.data).data ?? null);
}

export function ResultLine({ data }: { data: ResultLineData }): ReactElement {
  const readOnly = useReadOnlyThread();
  const size = data.size === null ? null : <span>{data.size}</span>;
  const download = readOnly ? null : (
    <a
      href={data.downloadUrl}
      download
      className="font-medium text-primary underline-offset-2 hover:underline"
    >
      Download CSV
    </a>
  );
  const site = (
    <a
      href={data.url}
      target="_blank"
      rel="noreferrer"
      className="font-medium text-primary underline-offset-2 hover:underline"
    >
      {`Open on ${data.siteName}`}
    </a>
  );
  const pieces = Object.entries({ size, download, site }).filter(
    (entry): entry is [string, ReactElement] => entry[1] !== null,
  );
  return (
    <p data-testid="result-line" className="mt-3 px-2 text-xs text-muted-foreground">
      {pieces.map(([name, piece], index) => (
        <Fragment key={name}>
          {index > 0 ? " · " : null}
          {piece}
        </Fragment>
      ))}
    </p>
  );
}

export function ResultLineUnderReply(): ReactElement | null {
  const content = useAuiState((s) => s.message.content);
  const data = lastLine(content);
  return data === null ? null : <ResultLine data={data} />;
}
