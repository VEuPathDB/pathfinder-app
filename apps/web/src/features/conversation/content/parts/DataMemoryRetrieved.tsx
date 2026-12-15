import Link from "next/link";

import type { RecalledMemoriesPayload, RecalledMemory } from "@strategist/shared";
import { recalledMemoriesPayloadSchema } from "@strategist/shared/generated/zod/recalledMemoriesPayloadSchema";

import { Figure } from "@/features/conversation/thread/Figure";
import { MEMORY_KIND_LABELS } from "@/lib/memoryKinds";
import { chatUrl } from "@/lib/routes";
import { useMemoryFocusStore } from "@/state/useMemoryFocusStore";

import { useReadOnlyThread } from "../../readOnlyThread";
import { StalePartNotice } from "../StalePartNotice";
import { isCurrentWire } from "../currentWire";

const NAME = "min-w-0 truncate text-left";
const WRITTEN: Intl.DateTimeFormatOptions = {
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
};

/** The names that more than one memory carries. */
function repeatedNames(memories: RecalledMemory[]): Set<string> {
  const counts = new Map<string, number>();
  for (const m of memories) counts.set(m.name, (counts.get(m.name) ?? 0) + 1);
  return new Set([...counts].filter(([, n]) => n > 1).map(([name]) => name));
}

function MemoryName({ memory }: { memory: RecalledMemory }) {
  const focusMemory = useMemoryFocusStore((s) => s.focusMemory);
  const readOnly = useReadOnlyThread();
  if (readOnly) {
    return (
      <span className={NAME} title={memory.name}>
        {memory.name}
      </span>
    );
  }
  if (memory.kind === "strategy") {
    const thread = memory.sourceConversationId;
    if (thread == null) {
      return (
        <span className={NAME} title={memory.name}>
          {memory.name}
        </span>
      );
    }
    return (
      <Link
        href={chatUrl(thread)}
        className={`${NAME} hover:underline`}
        title={memory.name}
      >
        {memory.name}
      </Link>
    );
  }
  return (
    <button
      type="button"
      onClick={() => focusMemory(memory.key, memory.kind)}
      className={`${NAME} hover:underline`}
      title={memory.name}
    >
      {memory.name}
    </button>
  );
}

export function DataMemoryRetrieved({ data }: { data: unknown }) {
  if (!isCurrentWire(recalledMemoriesPayloadSchema, data)) {
    return <StalePartNotice subject="Recalled memories" />;
  }
  return <RecalledMemories data={data} />;
}

function RecalledMemories({ data }: { data: RecalledMemoriesPayload }) {
  const memories = data.memories;
  if (memories.length === 0) return null;
  const repeated = repeatedNames(memories);
  const count = memories.length;
  return (
    <Figure
      testId="data-memory-retrieved"
      title="Recalled memories"
      caption={`${count.toLocaleString()} ${count === 1 ? "memory" : "memories"}`}
    >
      <div className="rounded-md border border-border/60 bg-background px-3 py-2 text-[13px]">
        <ul className="space-y-1">
          {memories.map((mem) => (
            <li key={mem.key} className="flex min-w-0 items-baseline gap-2">
              <span className="shrink-0 rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-foreground/80">
                {MEMORY_KIND_LABELS[mem.kind].one}
              </span>
              <MemoryName memory={mem} />
              {repeated.has(mem.name) && (
                <span
                  data-testid="memory-written"
                  className="shrink-0 text-xs text-foreground/75"
                >
                  {new Date(mem.createdAt).toLocaleString(undefined, WRITTEN)}
                </span>
              )}
            </li>
          ))}
        </ul>
      </div>
    </Figure>
  );
}
