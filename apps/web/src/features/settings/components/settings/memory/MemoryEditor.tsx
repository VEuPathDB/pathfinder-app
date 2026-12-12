"use client";

import { useState, type FormEvent } from "react";

import type {
  MemoryCreateRequest,
  MemoryEditRequest,
  MemoryItem,
  MemoryKind,
} from "@strategist/shared";
import { siteShortName } from "@strategist/shared";

import { Input } from "@/components/ui/input";
import { MEMORY_KIND_LABELS, MEMORY_KIND_ORDER } from "@/lib/memoryKinds";

interface MemoryEditorProps {
  open: boolean;
  item: MemoryItem | null;
  siteId?: string | undefined;
  isSaving?: boolean;
  error?: string | null;
  onSave?: (body: MemoryEditRequest) => void | Promise<void>;
  onCreate?: (body: MemoryCreateRequest) => void | Promise<void>;
  onCancel: () => void;
}

function parseJsonObject(text: string): Record<string, unknown> | null {
  try {
    const parsed: unknown = JSON.parse(text);
    if (parsed !== null && typeof parsed === "object" && !Array.isArray(parsed)) {
      return parsed as Record<string, unknown>;
    }
    return null;
  } catch {
    return null;
  }
}

export function MemoryEditor({
  open,
  item,
  siteId,
  isSaving = false,
  error = null,
  onSave,
  onCreate,
  onCancel,
}: MemoryEditorProps) {
  const hasSiteId = siteId !== undefined && siteId !== "";
  const isCreate = item === null;
  const [kind, setKind] = useState<MemoryKind>(item?.value.kind ?? "preference");
  const initialScope: "site" | "all" =
    item !== null
      ? item.value.siteId !== undefined &&
        item.value.siteId !== null &&
        item.value.siteId !== ""
        ? "site"
        : "all"
      : hasSiteId
        ? "site"
        : "all";
  const [scope, setScope] = useState<"site" | "all">(initialScope);
  const [name, setName] = useState(() => item?.value.name ?? "");
  const [summary, setSummary] = useState(() => item?.value.summary ?? "");
  const [tagsText, setTagsText] = useState(() => (item?.value.tags ?? []).join(", "));
  const [contentText, setContentText] = useState(() =>
    JSON.stringify(item?.value.content ?? {}, null, 2),
  );
  const [autoRetrieve, setAutoRetrieve] = useState(
    () => item?.value.autoRetrieve ?? true,
  );

  if (!open) return null;

  const trimmedName = name.trim();
  const trimmedSummary = summary.trim();
  const parsedContent = parseJsonObject(contentText);
  const jsonInvalid = parsedContent === null;
  const canSubmit =
    !isSaving && trimmedName.length > 0 && trimmedSummary.length > 0 && !jsonInvalid;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (
      parsedContent === null ||
      isSaving ||
      trimmedName.length === 0 ||
      trimmedSummary.length === 0
    ) {
      return;
    }
    const tags = tagsText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (isCreate && onCreate) {
      void onCreate({
        kind,
        name: trimmedName,
        summary: trimmedSummary,
        tags,
        content: parsedContent,
        autoRetrieve,
        siteId: scope === "site" && hasSiteId ? siteId : null,
      });
      return;
    }
    if (onSave) {
      void onSave({
        name: trimmedName,
        summary: trimmedSummary,
        tags,
        content: parsedContent,
        autoRetrieve,
      });
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="memory-editor-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <form
        onSubmit={submit}
        className="w-full max-w-lg space-y-3 rounded-xl border border-border bg-card p-5 shadow-xl"
      >
        <h3 id="memory-editor-title" className="text-base font-medium text-foreground">
          {isCreate ? "Add memory" : "Edit memory"}
        </h3>

        {isCreate && (
          <div className="grid grid-cols-2 gap-3">
            <label className="block space-y-1 text-xs">
              <span className="text-muted-foreground">Kind</span>
              <select
                aria-label="Kind"
                value={kind}
                onChange={(e) => setKind(e.target.value as MemoryKind)}
                className="h-8 w-full rounded-md border border-border bg-background px-2 text-xs"
              >
                {MEMORY_KIND_ORDER.map((k) => (
                  <option key={k} value={k}>
                    {MEMORY_KIND_LABELS[k].one}
                  </option>
                ))}
              </select>
            </label>
            {hasSiteId && (
              <label className="block space-y-1 text-xs">
                <span className="text-muted-foreground">Site scope</span>
                <select
                  aria-label="Site scope"
                  value={scope}
                  onChange={(e) => setScope(e.target.value === "site" ? "site" : "all")}
                  className="h-8 w-full rounded-md border border-border bg-background px-2 text-xs"
                >
                  <option value="site">{siteShortName(siteId)}</option>
                  <option value="all">All sites</option>
                </select>
              </label>
            )}
          </div>
        )}

        <label className="block space-y-1 text-xs">
          <span className="text-muted-foreground">Name</span>
          <Input
            aria-label="Name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="text-muted-foreground">Summary</span>
          <textarea
            aria-label="Summary"
            rows={2}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            required
            className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-xs"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="text-muted-foreground">Tags (comma-separated)</span>
          <Input
            aria-label="Tags"
            value={tagsText}
            onChange={(e) => setTagsText(e.target.value)}
          />
        </label>

        <label className="flex items-center gap-2 text-xs text-foreground">
          <input
            type="checkbox"
            aria-label="Auto-retrieve"
            checked={autoRetrieve}
            onChange={(e) => setAutoRetrieve(e.target.checked)}
          />
          Auto-retrieve during conversations
        </label>

        <details open={jsonInvalid} className="rounded-md border border-border/60 p-2">
          <summary className="cursor-pointer text-xs font-medium text-muted-foreground">
            Advanced details (JSON)
          </summary>
          <label className="mt-2 block space-y-1 text-xs">
            <span className="sr-only">Content (JSON)</span>
            <textarea
              aria-label="Content (JSON)"
              rows={4}
              value={contentText}
              onChange={(e) => setContentText(e.target.value)}
              className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 font-mono text-[11px]"
            />
            {jsonInvalid && (
              <p className="text-destructive">Content must be a valid JSON object.</p>
            )}
          </label>
        </details>

        {error !== null && error !== "" && (
          <p role="alert" className="text-xs text-destructive">
            {error}
          </p>
        )}

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            disabled={isSaving}
            onClick={onCancel}
            className="rounded-md border border-border px-3 py-1.5 text-xs hover:bg-muted disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={!canSubmit}
            className="rounded-md bg-primary px-3 py-1.5 text-xs text-primary-foreground hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {isSaving ? "Saving..." : isCreate ? "Save memory" : "Save"}
          </button>
        </div>
      </form>
    </div>
  );
}
