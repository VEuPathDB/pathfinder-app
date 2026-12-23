"use client";

import type { ConsultQuestion } from "@strategist/shared/generated/types/ConsultQuestion";
import { AnimatePresence, motion } from "motion/react";
import { Check, ChevronLeft, ChevronRight, CircleDot } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useEntrance } from "@/lib/motion";
import { cn } from "@/lib/utils/cn";

import type { ChatHelpers } from "../../runtime/chatHelpersContext";
import { handleConsultSkip, handleConsultSubmit } from "../../rail/consultActions";
import {
  type AnswerState,
  type ConsultDraft,
  allAnswered,
  answersOf,
  isAnswered,
  movedTo,
  recommendedAnswersOf,
  toggled,
  withNote,
} from "./consultDraft";
import type { PendingConsult } from "./consultData";

const SLIDE_TRANSITION = { duration: 0.2, ease: [0.4, 0, 0.2, 1] } as const;

function optionLetter(index: number): string {
  return String.fromCharCode(65 + (index % 26));
}

export function ConsultCarousel({
  pending,
  chat,
  draft,
  onDraft,
}: {
  pending: PendingConsult;
  chat: ChatHelpers;
  draft: ConsultDraft;
  onDraft: (draft: ConsultDraft) => void;
}) {
  const questions = pending.questions;
  const { index, direction } = draft;
  const entrance = useEntrance({
    initial: { opacity: 0, x: direction * 20 },
    exit: { opacity: 0, x: direction * -20 },
    transition: SLIDE_TRANSITION,
  });

  const q = questions[index];
  const current = q ? draft.answers[q.id] : undefined;
  const currentAnswered = q ? isAnswered(q, current) : true;
  const isLast = index >= questions.length - 1;
  const recommended = recommendedAnswersOf(questions, draft);
  const subtitle =
    questions.length === 1
      ? "A quick question to narrow this down"
      : "A few questions to narrow this down";

  const go = (next: number) => onDraft(movedTo(draft, questions, next));

  return (
    <div data-testid="consult-carousel" className="space-y-2.5">
      <div className="flex items-center gap-2">
        <CircleDot className="size-4 shrink-0 text-warning" aria-hidden />
        <span className="inline-flex items-center rounded-md bg-warning/15 px-2 py-0.5 text-xs font-medium text-warning">
          Asking a question
        </span>
      </div>

      <div className="space-y-3 rounded-xl border border-border bg-card/80 p-4">
        <p className="text-xs font-medium text-muted-foreground">{subtitle}</p>

        <div className="relative overflow-hidden">
          <AnimatePresence mode="wait" custom={direction} initial={false}>
            <motion.div
              key={index}
              custom={direction}
              {...entrance}
              animate={{ opacity: 1, x: 0 }}
            >
              {q ? (
                <ConsultSlide
                  question={q}
                  answer={current}
                  onToggle={(label) => onDraft(toggled(draft, q, label))}
                  onNote={(note) => onDraft(withNote(draft, q, note))}
                />
              ) : null}
            </motion.div>
          </AnimatePresence>
        </div>

        <div className="flex flex-wrap items-center gap-2 pt-1">
          <div className="flex items-center gap-1 text-xs text-muted-foreground tabular-nums">
            <button
              type="button"
              disabled={index === 0}
              onClick={() => go(index - 1)}
              aria-label="Previous question"
              data-testid="consult-back"
              className="inline-flex size-6 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:pointer-events-none disabled:opacity-35"
            >
              <ChevronLeft className="size-3.5" aria-hidden />
            </button>
            <span data-testid="consult-place" className="px-0.5 text-foreground/75">
              {index + 1} of {questions.length}
            </span>
            <button
              type="button"
              disabled={isLast || !currentAnswered}
              onClick={() => go(index + 1)}
              aria-label="Next question"
              className="inline-flex size-6 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:pointer-events-none disabled:opacity-35"
            >
              <ChevronRight className="size-3.5" aria-hidden />
            </button>
            {q?.kind === "multi_choice" && (
              <span className="ml-1.5 text-muted-foreground">
                {`${(current?.labels ?? []).length} selected`}
              </span>
            )}
          </div>

          <div className="ml-auto flex flex-wrap items-center gap-2">
            <Button
              type="button"
              size="sm"
              variant="ghost"
              className="text-muted-foreground hover:text-foreground"
              onClick={() => handleConsultSkip(chat, pending)}
              data-testid="consult-skip"
            >
              Skip
            </Button>
            {recommended !== null && (
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => handleConsultSubmit(chat, pending, recommended)}
                data-testid="consult-use-recommended"
              >
                Use recommended
              </Button>
            )}
            {isLast ? (
              <Button
                type="button"
                size="sm"
                disabled={!allAnswered(questions, draft)}
                onClick={() =>
                  handleConsultSubmit(chat, pending, answersOf(questions, draft))
                }
                data-testid="consult-submit"
              >
                Submit
              </Button>
            ) : (
              <Button
                type="button"
                size="sm"
                disabled={!currentAnswered}
                onClick={() => go(index + 1)}
                data-testid="consult-next"
              >
                Next
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function ConsultSlide({
  question,
  answer,
  onToggle,
  onNote,
}: {
  question: ConsultQuestion;
  answer: AnswerState | undefined;
  onToggle: (label: string) => void;
  onNote: (note: string) => void;
}) {
  const chosen = answer?.labels ?? [];
  const isMulti = question.kind === "multi_choice";
  return (
    <div data-testid="consult-slide" className="space-y-2.5">
      <p className="text-[0.9375rem] leading-snug font-semibold text-foreground">
        {question.prompt}
      </p>
      {question.context != null && question.context !== "" && (
        <p className="text-sm leading-relaxed text-muted-foreground">
          {question.context}
        </p>
      )}
      {question.kind !== "free_text" && (
        <div className="space-y-1.5">
          {(question.options ?? []).map((opt, optIdx) => {
            const isChosen = chosen.includes(opt.label);
            return (
              <button
                key={opt.label}
                type="button"
                onClick={() => onToggle(opt.label)}
                aria-label={opt.label}
                aria-pressed={isChosen}
                data-testid={`consult-option-${opt.label}`}
                className={cn(
                  "flex w-full items-start gap-3 rounded-lg px-3 py-2 text-left transition-colors",
                  isChosen
                    ? "bg-primary/10 ring-1 ring-primary/40"
                    : "hover:bg-muted/60",
                )}
              >
                {isMulti ? (
                  <span
                    className={cn(
                      "mt-0.5 flex size-4 shrink-0 items-center justify-center rounded-[4px] border transition-colors",
                      isChosen
                        ? "border-primary bg-primary text-primary-foreground"
                        : "border-muted-foreground/45 bg-background",
                    )}
                  >
                    {isChosen && (
                      <Check className="size-3" strokeWidth={2.5} aria-hidden />
                    )}
                  </span>
                ) : (
                  <span
                    className={cn(
                      "flex size-6 shrink-0 items-center justify-center rounded-md border text-xs font-medium transition-colors",
                      isChosen
                        ? "border-primary bg-primary text-primary-foreground"
                        : "border-border bg-muted/60 text-muted-foreground",
                    )}
                  >
                    {optionLetter(optIdx)}
                  </span>
                )}
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-baseline gap-1.5 text-sm font-medium text-foreground">
                    <span>{opt.label}</span>
                    {opt.recommended === true && (
                      <span className="text-xs font-normal text-success">
                        (Recommended)
                      </span>
                    )}
                  </span>
                  {opt.description != null && opt.description !== "" && (
                    <span className="mt-0.5 block text-xs leading-relaxed text-muted-foreground">
                      {opt.description}
                    </span>
                  )}
                </span>
              </button>
            );
          })}
        </div>
      )}
      {(question.allowNotes !== false || question.kind === "free_text") && (
        <Textarea
          value={answer?.note ?? ""}
          onChange={(e) => onNote(e.target.value)}
          placeholder={
            question.kind === "free_text" ? "Type anything..." : "Something else..."
          }
          rows={question.kind === "free_text" ? 2 : 1}
          aria-label={question.kind === "free_text" ? "Your answer" : "Add a comment"}
          data-testid="consult-note"
          className="min-h-9 resize-none border-border/70 bg-transparent text-sm placeholder:text-muted-foreground"
        />
      )}
    </div>
  );
}
