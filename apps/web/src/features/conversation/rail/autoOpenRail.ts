interface AutoOpenInput {
  hasCommittedStrategy: boolean;
  conversationId: string;
  autoOpenedConversation: string | null;
  autoOpenChecked: string | null;
}

/** Whether the rail opens itself on Strategy for this conversation. */
export function shouldAutoOpenRail({
  hasCommittedStrategy,
  conversationId,
  autoOpenedConversation,
  autoOpenChecked,
}: AutoOpenInput): boolean {
  return (
    hasCommittedStrategy &&
    autoOpenedConversation !== conversationId &&
    autoOpenChecked !== conversationId
  );
}
