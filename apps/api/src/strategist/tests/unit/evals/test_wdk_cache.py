"""Unit tests for the semantic WDK cache store and canonical tree hashing."""

from __future__ import annotations

from pathlib import Path

from strategist.evals.wdk_cache import (
    CachedResponse,
    CanonicalTreeTracker,
    SemanticWdkCache,
    canonical_json_bytes,
    sha256_key,
)


def test_sqlite_cache_roundtrip_gzip_and_build_isolation(tmp_path: Path) -> None:
    db_path = tmp_path / "cache.sqlite"
    payload = b'{"records": ["PF3D7_0709000", "PF3D7_1133400"]}'
    cache = SemanticWdkCache(db_path)
    try:
        cache.put(
            "plasmodb",
            "71",
            "report:abc",
            CachedResponse(
                status_code=200, content_type="application/json", body=payload
            ),
        )
    finally:
        cache.close()

    reopened = SemanticWdkCache(db_path)
    try:
        hit = reopened.get("plasmodb", "71", "report:abc")
        assert hit is not None
        assert hit.status_code == 200
        assert hit.content_type == "application/json"
        assert hit.body == payload
        assert reopened.get("plasmodb", "72", "report:abc") is None
        assert reopened.get("veupathdb", "71", "report:abc") is None
    finally:
        reopened.close()


def test_canonical_tree_matches_across_ephemeral_step_ids() -> None:
    tracker = CanonicalTreeTracker()

    tracker.record_step(
        "plasmodb",
        101,
        "GenesWithSignalPeptide",
        {
            "parameters": {
                "organism": '["Plasmodium falciparum 3D7"]',
                "signalp_version": "SignalP-6.0",
            }
        },
    )
    tracker.record_step(
        "plasmodb",
        102,
        "GenesByTransmembraneDomains",
        {
            "parameters": {
                "min_tm": "1",
                "max_tm": "99",
                "organism": '["Plasmodium falciparum 3D7"]',
            }
        },
    )
    tracker.record_step(
        "plasmodb",
        103,
        "boolean_question_TranscriptRecordClasses_TranscriptRecordClass",
        {
            "parameters": {
                "bq_operator": "INTERSECT",
                "bq_left_op_TranscriptRecordClass": "101",
                "bq_right_op_TranscriptRecordClass": "102",
            }
        },
    )
    tracker.record_step_tree(
        "plasmodb",
        {
            "stepId": 103,
            "primaryInput": {"stepId": 101},
            "secondaryInput": {"stepId": 102},
        },
    )

    tracker.record_step(
        "plasmodb",
        901,
        "GenesWithSignalPeptide",
        {
            "parameters": {
                "signalp_version": "SignalP-6.0",
                "organism": '["Plasmodium falciparum 3D7"]',
            }
        },
    )
    tracker.record_step(
        "plasmodb",
        902,
        "GenesByTransmembraneDomains",
        {
            "parameters": {
                "organism": '["Plasmodium falciparum 3D7"]',
                "max_tm": "99",
                "min_tm": "1",
            }
        },
    )
    tracker.record_step(
        "plasmodb",
        903,
        "boolean_question_TranscriptRecordClasses_TranscriptRecordClass",
        {
            "parameters": {
                "bq_right_op_TranscriptRecordClass": "902",
                "bq_left_op_TranscriptRecordClass": "901",
                "bq_operator": "INTERSECT",
            }
        },
    )
    tracker.record_step_tree(
        "plasmodb",
        {
            "stepId": 903,
            "primaryInput": {"stepId": 901},
            "secondaryInput": {"stepId": 902},
        },
    )

    hash_first = tracker.step_tree_hash("plasmodb", 103)
    hash_second = tracker.step_tree_hash("plasmodb", 903)
    assert hash_first is not None
    assert hash_first == hash_second


def test_updating_leaf_config_invalidates_wired_parent_tree() -> None:
    tracker = CanonicalTreeTracker()
    tracker.record_step(
        "plasmodb",
        201,
        "GenesByTransmembraneDomains",
        {"parameters": {"min_tm": "1", "max_tm": "5"}},
    )
    tracker.record_step(
        "plasmodb",
        202,
        "GenesByOrthologs",
        {"parameters": {"organism": '["Plasmodium berghei ANKA"]', "gene_result": ""}},
    )
    tracker.record_step_tree(
        "plasmodb",
        {"stepId": 202, "primaryInput": {"stepId": 201}},
    )
    before = tracker.step_tree_hash("plasmodb", 202)
    assert before is not None

    tracker.update_step_config(
        "plasmodb",
        201,
        {"parameters": {"min_tm": "3", "max_tm": "5"}},
    )
    tracker.record_step_tree(
        "plasmodb",
        {"stepId": 202, "primaryInput": {"stepId": 201}},
    )
    after = tracker.step_tree_hash("plasmodb", 202)
    assert after is not None
    assert before != after


def test_canonical_analysis_key_ignores_ephemeral_ids_and_display_name() -> None:
    tracker = CanonicalTreeTracker()
    tracker.record_step(
        "plasmodb",
        11,
        "GenesWithSignalPeptide",
        {"parameters": {"organism": '["Plasmodium falciparum 3D7"]'}},
    )
    tracker.record_step(
        "plasmodb",
        22,
        "GenesWithSignalPeptide",
        {"parameters": {"organism": '["Plasmodium falciparum 3D7"]'}},
    )
    tracker.record_analysis(
        "plasmodb",
        11,
        501,
        {
            "analysisName": "go-enrichment",
            "displayName": "Run A",
            "parameters": {
                "goAssociationsOntologies": '["Biological Process"]',
                "pValueCutoff": "0.05",
            },
        },
    )
    tracker.record_analysis(
        "plasmodb",
        22,
        899,
        {
            "analysisName": "go-enrichment",
            "displayName": "Run B",
            "parameters": {
                "pValueCutoff": "0.05",
                "goAssociationsOntologies": '["Biological Process"]',
            },
        },
    )
    k1 = tracker.analysis_key("plasmodb", 11, 501)
    k2 = tracker.analysis_key("plasmodb", 22, 899)
    assert k1 is not None
    assert k1 == k2


def test_canonical_json_is_order_independent() -> None:
    a = canonical_json_bytes({"b": 2, "a": {"d": 4, "c": 3}})
    b = canonical_json_bytes({"a": {"c": 3, "d": 4}, "b": 2})
    assert a == b
    assert sha256_key("x", "y") == sha256_key("x", "y")
    assert sha256_key("x", "y") != sha256_key("xy")
