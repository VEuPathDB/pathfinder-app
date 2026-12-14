from __future__ import annotations

from veupathdb.wdk import load_sites_config

from strategist.platform.stage_sites import qa_sites_file, sites_file_in_force
from strategist.services.site_map import site_map_lines


def test_the_qa_map_lists_the_genomics_sites_then_veupathdb_then_orthomcl() -> None:
    with sites_file_in_force(qa_sites_file()):
        lines = site_map_lines()

    assert lines == [
        "PlasmoDB (Plasmodium): genes.",
        "ToxoDB (Toxoplasma): genes.",
        "CryptoDB (Cryptosporidium): genes.",
        "PiroplasmaDB (Piroplasma): genes.",
        "GiardiaDB (Giardia): genes.",
        "AmoebaDB (Amoeba): genes.",
        "MicrosporidiaDB (Microsporidia): genes.",
        "TriTrypDB (Kinetoplastids): genes.",
        "TrichDB (Trichomonas): genes.",
        "HelminthDB (Helminths): genes.",
        "FungiDB (Fungi): genes.",
        "HostDB (Hosts): genes.",
        "VectorBase (Vectors): genes.",
        (
            "VEuPathDB (All organisms): the genes of every site above; one strategy "
            "there holds organisms of several of them."
        ),
        "OrthoMCL (Orthologs): group and sequence records only, no genes.",
    ]


def test_the_qa_map_names_every_site_of_the_file_once() -> None:
    named = [s.name for s in load_sites_config(str(qa_sites_file())).sites.values()]

    with sites_file_in_force(qa_sites_file()):
        lines = site_map_lines()

    assert sorted(line.split(" (")[0] for line in lines) == sorted(named)
