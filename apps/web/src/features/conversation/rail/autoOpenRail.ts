interface AutoOpenInput {
  hasUserMessage: boolean;
  conversationId: string;
  autoOpenedConversation: string | null;
  autoOpenChecked: string | null;
}

/** Whether the rail opens itself on Strategy for this conversation. */
export function shouldAutoOpenRail({
  hasUserMessage,
  conversationId,
  autoOpenedConversation,
  autoOpenChecked,
}: AutoOpenInput): boolean {
  return (
    hasUserMessage &&
    autoOpenedConversation !== conversationId &&
    autoOpenChecked !== conversationId
  );
}
