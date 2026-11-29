import { z } from "zod";

import { cancelConversation } from "@strategist/shared/generated/hooks/useCancelConversation";

import { requestJson } from "./http";

const conversationDuplicateSchema = z.object({
  id: z.string(),
  name: z.string(),
});

type ConversationDuplicate = z.infer<typeof conversationDuplicateSchema>;

/** Ask the worker to stop the turn in flight. A failed request is not surfaced: the stream ends on its own. */
export function stopTurn(conversationId: string): void {
  cancelConversation(conversationId).catch(() => {});
}

/** Duplicate a whole conversation (incl. its strategy) into a new copy. */
export async function duplicateConversation(
  conversationId: string,
): Promise<ConversationDuplicate> {
  return requestJson(
    conversationDuplicateSchema,
    `/api/v1/conversations/${conversationId}/duplicate`,
    { method: "POST" },
  );
}
