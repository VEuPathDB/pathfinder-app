interface AutoOpenInput {
  hasCommittedStrategy: boolean;
  isSharedView: boolean;
  conversationId: string;
  autoOpenedConversation: string | null;
  autoOpenChecked: string | null;
}

/**
 * Owner threads show the horizontal strategy drawer by default and keep the
 * vertical rail closed; shared read-only views have no bottom drawer so the
 * rail auto-opens once per conversation with a committed strategy.
 */
export function shouldAutoOpenRail(input: AutoOpenInput): boolean {
  if (!input.isSharedView || !input.hasCommittedStrategy) return false;
  if (input.autoOpenedConversation === input.conversationId) return false;
  if (input.autoOpenChecked === input.conversationId) return false;
  return true;
}
