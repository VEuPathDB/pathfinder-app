from __future__ import annotations

from typing import Final

EXPORT_DESCRIPTION: Final = """\
Export the open EDA analysis into the strategy as a step, an ordinary WDK step from \
then on.

Leave volcano unset to export the subset's genes; the subset needs a filter on the \
gene entity. Pass volcano with effect_size_threshold and significance_threshold to \
export the genes a completed run_eda_compute keeps: a gene passes when the absolute \
effect size is at or above the first and the p-value at or below the second. \
effect_direction keeps upOnly the genes higher in group B, downOnly those higher in \
group A, upAndDown both. Pass the number the researcher wrote; the result's selection \
and guidance say what was kept, so repeat them.

placement names where the step goes; unset adds it as a new root. into_slot fills a \
free input of a combine. replace puts the export in the place of a step, and the \
replaced branch leaves; use it to recut an export of the open analysis. beside_root \
joins the export to the strategy under a new combine: INTERSECT keeps the genes both \
hold, UNION either, MINUS drops the export's genes.

Available once preview_eda_subset has counted the open analysis."""

CONSULT_DESCRIPTION: Final = """\
Ask the researcher a question the turn cannot go on without: a value with no \
sensible default. A question a tool recorded, such as ask_eda_cut's, is asked \
exactly as recorded: its prompt and its option labels. Otherwise choose a sensible \
default, build, and say what you chose. This pauses the turn; the answers come back \
to you. reply streams above the card as the turn's reply."""

CLEAR_DESCRIPTION: Final = """\
Remove every step of the strategy so the researcher can start over. The researcher \
is asked first."""

CONTROL_TEST_DESCRIPTION: Final = """\
Test a built step of the strategy against a control set attached to this conversation, \
by the id list_control_sets gives it. Read the step's WDK step id from \
get_strategy(summary_only=false). The test writes a copy of the step, a controls step and \
a temporary strategy into the researcher's VEuPathDB account and deletes them when it \
ends. It runs on the worker: the turn ends while it runs, and you are called again with \
its counts. A set this message already tested on the step is answered from that test."""
