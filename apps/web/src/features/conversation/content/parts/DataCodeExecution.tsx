"use client";

import type { CodeExecutionPart } from "@strategist/shared";
import { codeExecutionPartSchema } from "@strategist/shared/generated/zod/codeExecutionPartSchema";
import { ChevronDown, ChevronRight, Code2, Download, Loader2 } from "lucide-react";
import { useState, type ReactElement } from "react";
import Image from "next/image";

import {
  CodeBlock,
  CodeBlockCopyButton,
  type CodeBlockLanguage,
} from "@/components/ai-elements/code-block";
import { StatusCheckIcon } from "@/lib/components/StatusCheckIcon";
import { StatusErrorIcon } from "@/lib/components/StatusErrorIcon";

import { isCurrentWire } from "../currentWire";
import { StalePartNotice } from "../StalePartNotice";

function CodeStatusBadge({
  status,
}: {
  status: CodeExecutionPart["status"];
}): ReactElement {
  if (status === "running") {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
        <Loader2 className="size-3.5 animate-spin text-primary" aria-hidden />
        <span>Running...</span>
      </span>
    );
  }
  if (status === "error") {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-destructive">
        <StatusErrorIcon className="size-3.5 shrink-0" />
        <span>Error</span>
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
      <StatusCheckIcon className="size-3.5 shrink-0" />
      <span>Done</span>
    </span>
  );
}

function blockLanguage(raw: string | undefined): CodeBlockLanguage {
  return raw === "bash" ? "bash" : "python";
}

function figureFormatLabel(mediaType: string | undefined): string {
  if (mediaType === "image/jpeg") return "JPG";
  if (mediaType === "image/webp") return "WebP";
  if (mediaType === "image/svg+xml") return "SVG";
  return "PNG";
}

function figureExtension(mediaType: string | undefined): string {
  if (mediaType === "image/jpeg") return "jpg";
  if (mediaType === "image/webp") return "webp";
  if (mediaType === "image/svg+xml") return "svg";
  return "png";
}

function figureFilename(
  title: string,
  mediaType: string | undefined,
  index: number,
  total: number,
): string {
  const slug = title
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  const stem = slug || "figure";
  const suffix = total > 1 ? `-${String(index + 1)}` : "";
  return `${stem}${suffix}.${figureExtension(mediaType)}`;
}

function CodeExecutionCard({ data }: { data: CodeExecutionPart }): ReactElement {
  const [showCode, setShowCode] = useState(false);
  const title = (data.title ?? "").trim() || "Python analysis";
  const code = data.code ?? "";
  const stdout = data.stdout ?? "";
  const stderr = data.stderr ?? "";
  const images = data.images ?? [];
  const hasOutputs = stdout !== "" || stderr !== "" || images.length > 0;

  return (
    <div
      data-testid="data-code-execution"
      className="min-w-0 overflow-hidden rounded-lg border border-border/80 bg-card text-card-foreground"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 bg-muted/30 px-3 py-2">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <Code2 className="size-4 shrink-0 text-primary" aria-hidden />
          <span className="truncate text-sm font-medium">{title}</span>
          <CodeStatusBadge status={data.status} />
          <span
            data-testid="code-execution-provider-notice"
            className="rounded bg-muted px-1.5 py-0.5 text-[0.6875rem] text-muted-foreground"
          >
            Runs on AI provider sandbox
          </span>
        </div>
        {code !== "" && (
          <button
            type="button"
            onClick={() => setShowCode((open) => !open)}
            aria-expanded={showCode}
            className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          >
            {showCode ? (
              <ChevronDown className="size-4 shrink-0" strokeWidth={2.5} aria-hidden />
            ) : (
              <ChevronRight className="size-4 shrink-0" strokeWidth={2.5} aria-hidden />
            )}
            <span>{showCode ? "Hide code" : "Show code"}</span>
          </button>
        )}
      </div>

      {(showCode || hasOutputs) && (
        <div className="space-y-3 p-3">
          {showCode && code !== "" && (
            <CodeBlock code={code} language={blockLanguage(data.language)}>
              <CodeBlockCopyButton aria-label="Copy code" />
            </CodeBlock>
          )}

          {stdout !== "" && (
            <pre
              data-testid="code-execution-stdout"
              className="m-0 max-h-72 overflow-auto rounded-md border border-border/60 bg-background p-3 font-mono text-xs text-foreground whitespace-pre-wrap"
            >
              {stdout}
            </pre>
          )}

          {stderr !== "" && (
            <pre
              data-testid="code-execution-stderr"
              className="m-0 max-h-48 overflow-auto rounded-md border border-destructive/30 bg-destructive/5 p-3 font-mono text-xs text-destructive whitespace-pre-wrap"
            >
              {stderr}
            </pre>
          )}

          {images.length > 0 && (
            <div className="space-y-2" data-testid="code-execution-images">
              {images.map((image, index) => {
                const format = figureFormatLabel(image.mediaType);
                const filename = figureFilename(
                  title,
                  image.mediaType,
                  index,
                  images.length,
                );
                return (
                  <figure
                    key={`${data.id}-img-${String(index)}`}
                    className="overflow-hidden rounded-md border border-border/70 bg-card"
                  >
                    <div className="bg-white p-2">
                      <Image
                        src={image.dataUrl}
                        alt={image.alt ?? "Generated figure"}
                        width={800}
                        height={600}
                        unoptimized
                        className="h-auto w-auto max-w-full rounded"
                      />
                    </div>
                    <figcaption className="flex items-center justify-between gap-2 bg-muted/20 px-3 py-1.5 text-xs text-muted-foreground">
                      <span className="min-w-0 truncate">
                        {image.alt ?? "Generated figure"}
                      </span>
                      <a
                        href={image.dataUrl}
                        download={filename}
                        className="inline-flex shrink-0 items-center gap-1 rounded px-2 py-0.5 font-medium text-foreground transition-colors hover:bg-muted"
                      >
                        <Download className="size-3.5" aria-hidden />
                        <span>Download {format}</span>
                      </a>
                    </figcaption>
                  </figure>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function DataCodeExecution({ data }: { data: unknown }): ReactElement {
  if (!isCurrentWire(codeExecutionPartSchema, data)) {
    return <StalePartNotice subject="Python analysis" />;
  }
  return <CodeExecutionCard data={data} />;
}
