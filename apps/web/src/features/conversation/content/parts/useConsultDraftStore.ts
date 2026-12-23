import { create } from "zustand";

import { EMPTY_DRAFT, type ConsultDraft } from "./consultDraft";

interface ConsultDraftStore {
  byApprovalId: Record<string, ConsultDraft>;
  setDraft: (approvalId: string, draft: ConsultDraft) => void;
}

/** Shared draft state so inline consult cards and composer typing stay in sync. */
export const useConsultDraftStore = create<ConsultDraftStore>((set) => ({
  byApprovalId: {},
  setDraft: (approvalId, draft) =>
    set((state) => ({
      byApprovalId: { ...state.byApprovalId, [approvalId]: draft },
    })),
}));

export function draftForApproval(
  byApprovalId: Record<string, ConsultDraft>,
  approvalId: string,
): ConsultDraft {
  return byApprovalId[approvalId] ?? EMPTY_DRAFT;
}
