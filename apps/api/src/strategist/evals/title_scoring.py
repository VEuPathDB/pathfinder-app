"""Title and rationale checks on a case's reply and facts part."""

from __future__ import annotations

from strategist.domain.strategy.step_rationale import said_beside
from strategist.evals.case import EvalCase
from strategist.evals.difference import CaseDifference
from strategist.evals.phrases import shown


def title_differences(
    case: EvalCase,
    *,
    built_strategy: bool,
    facts_text: str,
    reply_text: str,
    step_titles: list[str],
    step_reasons: list[tuple[str, str]],
) -> list[CaseDifference]:
    """What the turn showed names what runs, and no step is titled by forbidden words."""
    text = shown(facts_text, reply_text)
    reply = text.casefold()
    differences: list[CaseDifference] = []
    if case.expected.reply_names_its_searches:
        unnamed = [t for t in step_titles if t.casefold() not in reply]
        if unnamed or (not built_strategy and "?" not in reply):
            differences.append(
                CaseDifference(
                    field="replyNamesItsSearches",
                    expected=", ".join(unnamed) or "a question",
                    actual=reply_text[:200],
                ),
            )
    unreasoned = [
        title for title, term in step_reasons if not said_beside(text, title, term)
    ]
    if case.expected.reply_gives_its_reasons and unreasoned:
        differences.append(
            CaseDifference(
                field="replyGivesItsReasons",
                expected=", ".join(unreasoned),
                actual=reply_text[:200],
            ),
        )
    titled = [
        title
        for title in step_titles
        for phrase in case.expected.step_titles_omit
        if phrase.casefold() in title.casefold()
    ]
    if titled:
        differences.append(
            CaseDifference(
                field="stepTitlesOmit",
                expected=", ".join(case.expected.step_titles_omit),
                actual=", ".join(titled),
            ),
        )
    return differences


__all__ = ["title_differences"]
