"use client";

import { ListChecks } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";

import { useEntrance, usePrefersReducedMotion } from "@/lib/motion";

import { useChatHelpers } from "../../runtime/chatHelpersContext";
import { RailEmptyState, RailPanelShell } from "../RailPanelShell";
import type { RailSource } from "../railSource";
import { MemoryFold } from "./MemoryFold";
import { NotesFold } from "./NotesFold";
import { REVIEW_LIST, ReviewSection } from "./ReviewSection";
import { ReviewVerdict } from "./ReviewVerdict";
import { reviewVerdict } from "./reviewModel";
import { WorkingNow } from "./WorkingNow";

export function ReviewPanel({ source }: { source: RailSource }) {
  const { strategy, activeTasks: tasks, owner } = source;
  const messages = useChatHelpers().messages;
  const reduced = usePrefersReducedMotion();
  const slide = useEntrance({
    initial: { height: 0, opacity: 0 },
    exit: { height: 0, opacity: 0 },
    transition: { type: "spring", stiffness: 420, damping: 40 },
  });
  const verdict = reviewVerdict(strategy);
  return (
    <RailPanelShell title="Review">
      <AnimatePresence initial={false}>
        {tasks.length > 0 && (
          <motion.div
            key="working"
            {...slide}
            animate={{ height: "auto", opacity: 1 }}
            className="overflow-hidden"
          >
            <WorkingNow tasks={tasks} />
          </motion.div>
        )}
      </AnimatePresence>
      <motion.div
        data-testid="review-panel"
        variants={REVIEW_LIST}
        initial={reduced ? false : "hidden"}
        animate="shown"
      >
        {verdict.kind === "empty" ? (
          <div className="border-b border-border py-8">
            <RailEmptyState
              icon={<ListChecks className="size-8" aria-hidden />}
              heading={verdict.title}
              description={verdict.detail ?? ""}
            />
          </div>
        ) : (
          <ReviewSection>
            <ReviewVerdict verdict={verdict} />
          </ReviewSection>
        )}
        {owner !== null && <NotesFold conversationId={owner.conversationId} />}
        <MemoryFold messages={messages} manageable={owner !== null} />
      </motion.div>
    </RailPanelShell>
  );
}
