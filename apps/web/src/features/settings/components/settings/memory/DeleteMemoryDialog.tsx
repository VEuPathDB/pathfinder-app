"use client";

import type { MemoryItem } from "@strategist/shared";

interface DeleteMemoryDialogProps {
  item: MemoryItem | null;
  isDeleting?: boolean;
  onConfirm: (item: MemoryItem) => void;
  onCancel: () => void;
}

export function DeleteMemoryDialog({
  item,
  isDeleting = false,
  onConfirm,
  onCancel,
}: DeleteMemoryDialogProps) {
  if (!item) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="delete-memory-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div className="w-full max-w-sm rounded-xl border border-border bg-card p-5 shadow-xl">
        <h3 id="delete-memory-title" className="text-base font-medium text-foreground">
          Delete memory?
        </h3>
        <p className="mt-2 text-xs text-muted-foreground">
          Remove <span className="font-medium text-foreground">{item.value.name}</span>{" "}
          from saved memories? This cannot be undone.
        </p>
        <div className="mt-4 flex justify-end gap-2">
          <button
            type="button"
            disabled={isDeleting}
            onClick={onCancel}
            className="rounded-md border border-border px-3 py-1.5 text-xs hover:bg-muted disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={isDeleting}
            onClick={() => onConfirm(item)}
            className="rounded-md bg-destructive px-3 py-1.5 text-xs text-destructive-foreground hover:opacity-90 disabled:opacity-50"
          >
            {isDeleting ? "Deleting..." : "Delete"}
          </button>
        </div>
      </div>
    </div>
  );
}
