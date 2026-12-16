import type {
  MemoryCreateRequest,
  MemoryEditRequest,
  MemoryItem,
  MemoryKind,
  MemoryListResponse,
  MemorySearchResponse,
  MemorySetting,
} from "@strategist/shared";
import { memoryItemSchema } from "@strategist/shared/generated/zod/memoryItemSchema";
import { memoryListResponseSchema } from "@strategist/shared/generated/zod/memoryListResponseSchema";
import { memorySearchResponseSchema } from "@strategist/shared/generated/zod/memorySearchResponseSchema";
import { memorySettingSchema } from "@strategist/shared/generated/zod/memorySettingSchema";

import { requestJson, requestVoid } from "@/lib/api/http";

const BASE = "/api/v1/memories";

export const MEMORY_SETTING_QUERY_KEY = ["me", "memory"] as const;

// A memory key is the writer's own string, so it is encoded into the path.
function memoryPath(key: string): string {
  return `${BASE}/${encodeURIComponent(key)}`;
}

export async function listMemories(opts?: {
  limit?: number | undefined;
  offset?: number | undefined;
  kind?: MemoryKind | undefined;
  siteId?: string | undefined;
}): Promise<MemoryListResponse> {
  return await requestJson(memoryListResponseSchema, BASE, {
    query: {
      limit: opts?.limit,
      offset: opts?.offset,
      kind: opts?.kind,
      siteId: opts?.siteId,
    },
  });
}

export async function searchMemories(
  query: string,
  opts?: {
    kind?: MemoryKind | undefined;
    siteId?: string | undefined;
    topK?: number | undefined;
  },
): Promise<MemorySearchResponse> {
  return await requestJson(memorySearchResponseSchema, `${BASE}/search`, {
    query: {
      q: query,
      kind: opts?.kind,
      siteId: opts?.siteId,
      topK: opts?.topK,
    },
  });
}

export async function createMemory(body: MemoryCreateRequest): Promise<MemoryItem> {
  return await requestJson(memoryItemSchema, BASE, {
    method: "POST",
    body,
  });
}

export async function editMemory(
  key: string,
  kind: MemoryKind,
  body: MemoryEditRequest,
): Promise<MemoryItem> {
  return await requestJson(memoryItemSchema, memoryPath(key), {
    method: "PATCH",
    query: { kind },
    body,
  });
}

export async function deleteMemory(key: string, kind: MemoryKind): Promise<void> {
  await requestVoid(memoryPath(key), { method: "DELETE", query: { kind } });
}

const SETTING_PATH = "/api/v1/me/memory";

export async function getMemorySetting(signal?: AbortSignal): Promise<MemorySetting> {
  return await requestJson(memorySettingSchema, SETTING_PATH, {
    ...(signal !== undefined && { signal }),
  });
}

export async function putMemorySetting(body: MemorySetting): Promise<MemorySetting> {
  return await requestJson(memorySettingSchema, SETTING_PATH, { method: "PUT", body });
}
