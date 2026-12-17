"use client";

import type { CodeExecutionPart } from "@strategist/shared";
import { codeExecutionPartSchema } from "@strategist/shared/generated/zod/codeExecutionPartSchema";
import { AlertCircle, ChevronDown, ChevronRight, Code2, Loader2 } from "lucide-react";
import { useState, type ReactElement } from "react";
import type { BundledLanguage } from "shiki";

import { CodeBlock, CodeBlockCopyButton } from "@/components/ai-elements/code-block";
import { StatusCheckIcon } from "@/lib/components/StatusCheckIcon";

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
        <AlertCircle className="size-3.5 shrink-0" aria-hidden />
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

function blockLanguage(raw: string | undefined): BundledLanguage {
  return raw === "bash" ? "bash" : "python";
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
        <div className="flex min-w-0 items-center gap-2">
          <Code2 className="size-4 shrink-0 text-primary" aria-hidden />
          <span className="truncate text-sm font-medium">{title}</span>
          <CodeStatusBadge status={data.status} />
        </div>
        {code !== "" && (
          <button
            type="button"
            onClick={() => setShowCode((open) => !open)}
            aria-expanded={showCode}
            className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          >
            {showCode ? (
              <ChevronDown className="size-3.5" aria-hidden />
            ) : (
              <ChevronRight className="size-3.5" aria-hidden />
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
              {images.map((image, index) => (
                <div
                  key={`${data.id}-img-${String(index)}`}
                  className="overflow-hidden rounded-md border border-border/70 bg-white p-2"
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={image.dataUrl}
                    alt={image.alt ?? "Generated figure"}
                    className="h-auto max-w-full rounded"
                  />
                </div>
              ))}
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
