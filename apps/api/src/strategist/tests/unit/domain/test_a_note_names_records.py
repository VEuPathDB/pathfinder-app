from strategist.domain.reply_note import as_typed, linked_records, render_note
from strategist.domain.turn_facts import SourceFact, StepFact, TurnFacts

_URL = "https://qa.plasmodb.org/plasmo.qa/app/record/gene/PF3D7_1315100"
_READ = TurnFacts(
    steps=[StepFact(step_id="step_sp", display_name="Signal Peptide", count=479)],
    root_count=479,
    sources=[SourceFact(url=_URL, record_id="PF3D7_1315100", product="PK9")],
)


def test_a_held_record_renders_as_its_link() -> None:
    note = "Start with [record:PF3D7_1315100], a well-studied kinase."

    assert render_note(note, _READ) == (
        f"Start with [PF3D7_1315100]({_URL}), a well-studied kinase."
    )


def test_a_record_the_turn_does_not_hold_stays_its_id_as_text() -> None:
    note = "Compare it with [record:PF3D7_9999999]."

    assert render_note(note, _READ) == "Compare it with PF3D7_9999999."


def test_an_orthomcl_protein_and_group_no_read_holds_stay_their_ids() -> None:
    note = (
        "AMA1 ([record:pfal|PF3D7_1133400]) belongs to ortholog group "
        "[record:OG9r1_0030398]."
    )

    assert render_note(note, TurnFacts()) == (
        "AMA1 (pfal|PF3D7_1133400) belongs to ortholog group OG9r1_0030398."
    )


def test_the_rendered_note_names_the_records_it_links() -> None:
    rendered = render_note("[record:PF3D7_1315100] and [record:PF3D7_1315100].", _READ)

    assert linked_records(rendered) == ["PF3D7_1315100"]


def test_the_note_keeps_the_markdown_the_model_wrote() -> None:
    note = (
        "## Reading\n\n- **SignalP 6.0** finds [record:PF3D7_1315100]\n- `code` stays"
    )

    assert render_note(note, _READ) == (
        f"## Reading\n\n- **SignalP 6.0** finds [PF3D7_1315100]({_URL})\n- `code` stays"
    )


def test_a_record_wrapped_in_a_markdown_link_uses_the_canonical_url_once() -> None:
    note = (
        "Pfs25 ([record:PF3D7_1315100](https://example.org/record/gene/PF3D7_1315100))"
    )

    rendered = render_note(note, _READ)
    assert rendered == f"Pfs25 ([PF3D7_1315100]({_URL}))"
    assert linked_records(rendered) == ["PF3D7_1315100"]


def test_an_unvouched_record_wrapped_in_a_markdown_link_drops_the_url() -> None:
    note = "See ([record:PF3D7_9999999](https://evil.example/record/PF3D7_9999999))."

    assert render_note(note, _READ) == "See (PF3D7_9999999)."


def test_a_wrapped_link_with_balanced_parens_is_consumed_whole() -> None:
    note = "See [record:PF3D7_1315100](https://example.org/item_(1))."

    assert render_note(note, _READ) == f"See [PF3D7_1315100]({_URL})."


def test_a_parenthetical_after_a_space_stays_intact() -> None:
    note = "See [record:PF3D7_1315100] (kinase)."

    assert render_note(note, _READ) == f"See [PF3D7_1315100]({_URL}) (kinase)."


def test_as_typed_drops_a_wrapped_markdown_link_url() -> None:
    text = "Pull [record:PF3D7_1315100](https://example.org/gene/PF3D7_1315100)"

    assert as_typed(text) == "Pull PF3D7_1315100"


def test_a_markdown_link_with_a_record_destination_keeps_its_label() -> None:
    note = "**Lead:** [Pfs25 / P25 (gametocyte)](record:PF3D7_1315100)."

    assert render_note(note, _READ) == f"**Lead:** [Pfs25 / P25 (gametocyte)]({_URL})."


def test_an_unvouched_record_destination_keeps_only_the_label() -> None:
    note = "See [Unknown study](record:PF3D7_9999999)."

    assert render_note(note, _READ) == "See Unknown study."


def test_an_image_with_a_record_destination_is_not_rewritten() -> None:
    note = "![plot](record:PF3D7_1315100)"

    assert render_note(note, _READ) == note


def test_as_typed_keeps_the_label_of_a_record_destination_link() -> None:
    text = "Check [Pfs25 (v1)](record:PF3D7_1315100) now"

    assert as_typed(text) == "Check Pfs25 (v1) now"
