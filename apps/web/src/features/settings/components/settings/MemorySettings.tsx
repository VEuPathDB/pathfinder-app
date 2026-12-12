"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";

import type {
  MemoryCreateRequest,
  MemoryEditRequest,
  MemoryItem,
  MemoryKind,
} from "@strategist/shared";

import { toUserMessage } from "@/lib/api/errors";
import {
  createMemory,
  deleteMemory,
  editMemory,
  listMemories,
} from "@/lib/api/memories";
import { MEMORY_KIND_LABELS, memorySections } from "@/lib/memoryKinds";
import { useMemoryFocusStore } from "@/state/useMemoryFocusStore";

import { DeleteMemoryDialog } from "./memory/DeleteMemoryDialog";
import { MemoryEditor } from "./memory/MemoryEditor";
import { MemoryScopeBar } from "./memory/MemoryScopeBar";
import { MemorySearch } from "./memory/MemorySearch";
import { MemorySection } from "./memory/MemorySection";
import { MemorySwitch } from "./memory/MemorySwitch";
import {
  dedupeByKey,
  SECTION_LIST_KEY,
  type ExtraPagesState,
  type OpenOverrideState,
} from "./memory/memoryHelpers";

const PAGE_SIZE = 50;

export function MemorySettings({ siteId }: { siteId?: string | undefined } = {}) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState<MemoryItem | null>(null);
  const [creating, setCreating] = useState(false);
  const [pendingDelete, setPendingDelete] = useState<MemoryItem | null>(null);
  const [siteScope, setSiteScope] = useState<"all" | "current">("all");
  const [loadingKind, setLoadingKind] = useState<MemoryKind | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [extraState, setExtraState] = useState<ExtraPagesState>({
    scope: "all",
    pages: {},
    hasMore: {},
  });
  const [openOverrides, setOpenOverrides] = useState<OpenOverrideState>({
    focusKey: "",
    map: {},
  });
  const focused = useMemoryFocusStore((s) => s.focused);

  const activeSite =
    siteScope === "current" && siteId !== undefined && siteId !== ""
      ? siteId
      : undefined;
  const scopeKey = activeSite ?? "all";
  const scopedExtra = extraState.scope === scopeKey ? extraState.pages : {};
  const scopedHasMore = extraState.scope === scopeKey ? extraState.hasMore : {};

  const { data, isPending, error, isFetching } = useQuery({
    queryKey: ["memories", "list", scopeKey] as const,
    queryFn: () => listMemories({ limit: PAGE_SIZE, offset: 0, siteId: activeSite }),
    staleTime: 10_000,
    meta: { shownInline: true },
  });

  const invalidate = () => {
    setExtraState({ scope: scopeKey, pages: {}, hasMore: {} });
    void qc.invalidateQueries({ queryKey: ["memories"] });
  };

  const createMut = useMutation({
    mutationFn: (body: MemoryCreateRequest) => createMemory(body),
    onSuccess: () => {
      setCreating(false);
      setActionError(null);
      invalidate();
    },
    onError: (err) => {
      setActionError(`Could not add memory: ${toUserMessage(err)}`);
    },
  });

  const editMut = useMutation({
    mutationFn: ({
      item,
      body,
    }: {
      item: MemoryItem;
      body: MemoryEditRequest;
      action: string;
    }) => editMemory(item.key, item.value.kind, body),
    onSuccess: () => {
      setEditing(null);
      setActionError(null);
      invalidate();
    },
    onError: (err, { item, action }) => {
      setActionError(`Could not ${action} "${item.value.name}": ${toUserMessage(err)}`);
    },
  });

  const deleteMut = useMutation({
    mutationFn: (item: MemoryItem) => deleteMemory(item.key, item.value.kind),
    onSuccess: () => {
      setPendingDelete(null);
      setActionError(null);
      invalidate();
    },
    onError: (err, item) => {
      setPendingDelete(null);
      setActionError(`Could not delete "${item.value.name}": ${toUserMessage(err)}`);
    },
  });

  const handleLoadMore = async (kind: MemoryKind, currentCount: number) => {
    setLoadingKind(kind);
    try {
      const next = await listMemories({
        limit: PAGE_SIZE,
        offset: currentCount,
        kind,
        siteId: activeSite,
      });
      const nextItems = next[SECTION_LIST_KEY[kind]];
      const more = next.hasMoreByKind?.[kind] ?? next.hasMore;
      setExtraState((prev) => {
        const basePages = prev.scope === scopeKey ? prev.pages : {};
        const baseHasMore = prev.scope === scopeKey ? prev.hasMore : {};
        return {
          scope: scopeKey,
          pages: {
            ...basePages,
            [kind]: [...(basePages[kind] ?? []), ...nextItems],
          },
          hasMore: { ...baseHasMore, [kind]: more },
        };
      });
      setActionError(null);
    } catch (err) {
      setActionError(
        `Could not load more ${MEMORY_KIND_LABELS[kind].many}: ${toUserMessage(err)}`,
      );
    } finally {
      setLoadingKind(null);
    }
  };

  const focusId = focused ? `${focused.kind}:${focused.key}` : "";
  const activeOverrides = openOverrides.focusKey === focusId ? openOverrides.map : {};

  return (
    <div className="space-y-4">
      <MemorySwitch />

      <MemoryScopeBar
        siteId={siteId}
        siteScope={siteScope}
        onSiteScopeChange={setSiteScope}
        onAddMemory={() => {
          setActionError(null);
          setEditing(null);
          setCreating(true);
        }}
      />

      <MemorySearch
        siteId={activeSite}
        onEdit={(item) => {
          setCreating(false);
          setActionError(null);
          setEditing(item);
        }}
        onDelete={(item) => {
          setActionError(null);
          setPendingDelete(item);
        }}
        onToggleAutoRetrieve={(item, next) =>
          editMut.mutate({
            item,
            body: { autoRetrieve: next },
            action: "change auto-retrieve for",
          })
        }
      />

      {actionError !== null && !editing && !creating && (
        <p role="alert" className="text-xs text-destructive">
          {actionError}
        </p>
      )}

      {isPending ? (
        <div className="flex items-center gap-2 py-8 text-xs text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading memories...
        </div>
      ) : error ? (
        <p className="text-xs text-destructive">
          Failed to load memories: {toUserMessage(error)}
        </p>
      ) : (
        <div className="space-y-2">
          {memorySections(data).map((section) => {
            const items = dedupeByKey(section.items, scopedExtra[section.kind] ?? []);
            const isOpen =
              activeOverrides[section.kind] ?? focused?.kind === section.kind;
            const hasMore =
              scopedHasMore[section.kind] ??
              data.hasMoreByKind?.[section.kind] ??
              false;
            return (
              <MemorySection
                key={section.kind}
                title={MEMORY_KIND_LABELS[section.kind].many}
                items={items}
                isOpen={isOpen}
                onToggle={() =>
                  setOpenOverrides({
                    focusKey: focusId,
                    map: { ...activeOverrides, [section.kind]: !isOpen },
                  })
                }
                focusedKey={focused?.kind === section.kind ? focused.key : undefined}
                hasMore={hasMore}
                isLoadingMore={loadingKind === section.kind || isFetching}
                onLoadMore={() => void handleLoadMore(section.kind, items.length)}
                onEdit={(item) => {
                  setCreating(false);
                  setActionError(null);
                  setEditing(item);
                }}
                onDelete={(item) => {
                  setActionError(null);
                  setPendingDelete(item);
                }}
                onToggleAutoRetrieve={(item, next) =>
                  editMut.mutate({
                    item,
                    body: { autoRetrieve: next },
                    action: "change auto-retrieve for",
                  })
                }
              />
            );
          })}
        </div>
      )}

      <MemoryEditor
        key={
          editing ? `${editing.value.kind}:${editing.key}` : creating ? "new" : "closed"
        }
        open={creating || editing !== null}
        item={editing}
        siteId={siteId}
        isSaving={createMut.isPending || editMut.isPending}
        error={actionError}
        onCreate={(body) => createMut.mutate(body)}
        onSave={(body) => {
          if (editing) editMut.mutate({ item: editing, body, action: "save" });
        }}
        onCancel={() => {
          setCreating(false);
          setEditing(null);
          setActionError(null);
        }}
      />

      <DeleteMemoryDialog
        item={pendingDelete}
        isDeleting={deleteMut.isPending}
        onConfirm={(item) => deleteMut.mutate(item)}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  );
}
