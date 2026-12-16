"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import type { MemoryKind } from "@strategist/shared";
import { recalledMemorySchema } from "@strategist/shared/generated/zod/recalledMemorySchema";
import { savedMemoryEventSchema } from "@strategist/shared/generated/zod/savedMemoryEventSchema";
import type { UIMessage } from "ai";
import { z } from "zod";

import { MEMORY_SETTING_QUERY_KEY, getMemorySetting } from "@/lib/api/memories";
import { Fold } from "@/lib/components/Fold";
import { MEMORY_KIND_LABELS } from "@/lib/memoryKinds";
import { chatUrl } from "@/lib/routes";
import { useMemoryFocusStore } from "@/state/useMemoryFocusStore";
import { useSettingsModalStore } from "@/state/useSettingsModalStore";

import { RailSection } from "./RailSection";

interface MemoryEntry {
  key: string;
  kind: MemoryKind;
  name: string;
  sourceConversationId?: string | null;
}

const retrievedPayloadSchema = z.object({
  memories: z.array(recalledMemorySchema).optional(),
});

function collectMemories(messages: readonly UIMessage[]): MemoryEntry[] {
  const byId = new Map<string, MemoryEntry>();
  for (const m of messages) {
    for (const part of m.parts) {
      if (part.type === "data-memory-retrieved" && "data" in part) {
        const parsed = retrievedPayloadSchema.safeParse(part.data);
        if (!parsed.success) continue;
        for (const mem of parsed.data.memories ?? []) {
          const id = `${mem.kind}:${mem.key}`;
          if (!byId.has(id)) {
            byId.set(id, {
              key: mem.key,
              kind: mem.kind,
              name: mem.name,
              sourceConversationId: mem.sourceConversationId ?? null,
            });
          }
        }
      } else if (part.type === "data-memory-saved" && "data" in part) {
        const parsed = savedMemoryEventSchema.safeParse(part.data);
        if (!parsed.success) continue;
        const saved = parsed.data;
        const id = `${saved.kind}:${saved.key}`;
        if (saved.action === "forgotten") {
          byId.delete(id);
        } else {
          const prev = byId.get(id);
          byId.set(id, {
            key: saved.key,
            kind: saved.kind,
            name: saved.name,
            sourceConversationId: prev?.sourceConversationId ?? null,
          });
        }
      }
    }
  }
  return [...byId.values()];
}

export function MemoryFold({
  messages,
  manageable = true,
}: {
  messages: readonly UIMessage[];
  manageable?: boolean;
}) {
  const focusMemory = useMemoryFocusStore((s) => s.focusMemory);
  const openSettings = useSettingsModalStore((s) => s.open);
  const { data: setting } = useQuery({
    queryKey: MEMORY_SETTING_QUERY_KEY,
    queryFn: ({ signal }) => getMemorySetting(signal),
    enabled: manageable,
    staleTime: 30_000,
    meta: { shownInline: true },
  });
  const memories = collectMemories(messages);
  const isOff = manageable && setting?.enabled === false;
  const meta = isOff
    ? "off"
    : memories.length === 0
      ? "none"
      : `${memories.length} used`;

  return (
    <RailSection>
      <Fold title="Memory" meta={meta}>
        {isOff && (
          <div className="mb-2 flex items-center justify-between gap-2 text-xs text-muted-foreground">
            <span>Memory is turned off.</span>
            <button
              type="button"
              onClick={() => openSettings("memory")}
              className="font-medium text-foreground underline underline-offset-2"
            >
              Turn on in Settings
            </button>
          </div>
        )}
        {memories.length === 0 ? (
          !isOff && (
            <p className="text-xs text-muted-foreground">
              {manageable ? (
                <>
                  Nothing from memory was recalled here.{" "}
                  <button
                    type="button"
                    onClick={() => openSettings("memory")}
                    className="underline underline-offset-2 hover:text-foreground"
                  >
                    Manage in Settings
                  </button>
                </>
              ) : (
                "Nothing from memory was recalled here."
              )}
            </p>
          )
        ) : (
          <ul className="space-y-1.5 text-xs">
            {memories.map((mem) => (
              <li
                key={`${mem.kind}:${mem.key}`}
                className="flex items-baseline justify-between gap-2"
              >
                {mem.kind === "strategy" && mem.sourceConversationId != null ? (
                  <Link
                    href={chatUrl(mem.sourceConversationId)}
                    className="truncate text-left hover:underline"
                    title={mem.name}
                  >
                    {mem.name}
                  </Link>
                ) : manageable ? (
                  <button
                    type="button"
                    onClick={() => focusMemory(mem.key, mem.kind)}
                    className="truncate text-left hover:underline"
                    title={mem.name}
                  >
                    {mem.name}
                  </button>
                ) : (
                  <span className="truncate text-left" title={mem.name}>
                    {mem.name}
                  </span>
                )}
                <span className="shrink-0 text-xs text-muted-foreground">
                  {MEMORY_KIND_LABELS[mem.kind].one}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Fold>
    </RailSection>
  );
}
