# Backlog

Everything known to be outstanding, ranked by whether a tester would hit it, then by what moves the product. Each item stands alone: a fresh session should be able to pick one up without this conversation.

Items are removed when done, not marked done. The [log](../log.md) records
what left.

## Ranked

### After testers

1. [A row the local arithmetic cannot count is counted by the site](a-row-the-local-arithmetic-cannot-count-is-counted-by-the-site.md) - transform, changed-value and large-step rows show no count because rows are counted from local id arithmetic; an anonymous report on WDK's boolean or transform search over the thread's own steps counts them on the site with no write; verify on QA first.
2. [The identifiers take the Strategist name](the-identifiers-take-the-strategist-name.md) - the repository name still says pathfinder; rename the repository on GitHub.
3. [A suggested prompt is measured before it ships](a-suggested-prompt-is-measured-before-it-ships.md) ([#24](https://github.com/VEuPathDB/pathfinder-app/issues/24)) - every offered suggestion has one recorded passing run; let biologists propose candidates in a reviewable file, each offered only after its recorded run meets the stated expectation.
4. [A count per species groups the genome codes of each species](a-count-per-species-groups-the-genome-codes.md) ([#15](https://github.com/VEuPathDB/pathfinder-app/issues/15)) - asked to aggregate a per-genome tally to species, an edit bound a phyletic filter every species must meet and emptied the result; count the result step by genome code and sum each species' codes from the site's taxonomy.
5. [A copy-number comparison between clades is built in bands](a-copy-number-comparison-between-clades-is-built-in-bands.md) ([#17](https://github.com/VEuPathDB/pathfinder-app/issues/17)) - "more genes per genome in Toxoplasma than Plasmodium" is refused although `build_phyletic_expression` writes a clade-average comparison; guide the agent to that pattern, offer it in the question and state the clade-average caveat.
6. [A clarifying question offers what the site can build](a-clarifying-question-offers-what-the-site-can-build.md) ([#19](https://github.com/VEuPathDB/pathfinder-app/issues/19)) - a consult asks for raw search parameters and then still refuses; it offers two or three buildable readings in the user's terms, builds the one picked, and refuses once with the nearest buildable thing.
7. [Thread surgery is a runtime primitive](thread-surgery-is-a-runtime-primitive.md) ([#22](https://github.com/VEuPathDB/pathfinder-app/issues/22)) - Fork and revert are copy code in Strategist that must track rules owned by assistant-core, LangGraph and WDK; move fork into the runtime as fork_thread, make revert a fork without the tail, and give external effects a compensating saga.
8. [The remaining audit phases are built](the-remaining-audit-phases-are-built.md) ([#20](https://github.com/VEuPathDB/pathfinder-app/issues/20)) - Phase 3 tasks 19 to 22, 24 and 25 (task 24 needs approval), phase 4 tasks 51 to 54, and phase 5 of the gene-model audit are not built.
10. [An audit screens a genome for selenoproteins](an-audit-screens-a-genome-for-selenoproteins.md) ([#21](https://github.com/VEuPathDB/pathfinder-app/issues/21)) - a genome-scope run screens length and split candidates from the gene reports; the selenoprotein check needs each genome's proteins with a `U`, which no library function reads per genome, so until one does it runs on explicit gene targets only.
11. [A gene-model audit runs on the evidence tools](a-gene-model-audit-runs-on-the-evidence-tools.md) - COMING QUESTION: a read-only evidence sub-agent ranks genes whose model two or more kinds of site evidence contradict and writes an evidence card per gene; retrospective test and a 100-gene pilot first, bulk data access before any genome-wide run.
12. [An audit finding is shown with its evidence](an-audit-finding-is-shown-with-its-evidence.md) - the audit assistant states findings in prose only; give it tools that draw a finding's gene track, frameshift panel and tables in the conversation and the exported report, read only from what the sites serve; the strategy-building assistant does not get them.
13. [An audit reads a gene's UniProt entry through the site's own link](an-audit-reads-a-genes-uniprot-entry-through-the-sites-link.md) - give the audit a tool that follows the UniProt ID the gene record lists, reports which model the entry matches and at what evidence level, with full provenance; only entries from mRNA, cDNA or protein sequencing count as independent.
14. [An audit reads whole files once per build](an-audit-reads-whole-files-once-per-build.md) - read each genome's static files once per release build into a checksum-keyed cache, ask WDK for whole answers, group lookups by reference position and use a compiled aligner, so a full audit is a file sync plus local compute with near-zero site load and full provenance.
15. [EDA is rebuilt around what the researcher asks](eda-is-rebuilt-around-what-the-researcher-asks.md) - a curated DE cut lands on the generic search the site cannot revise, the export fails in 40 of 68 calls, the model supplies arguments code knows, and researchers cannot find EDA; first the small fixes, then tools built around the question.

### Internal or blocked

16. [WDK answers a 500 for a boolean over stand-alone steps](wdk-answers-a-500-for-a-boolean-over-stand-alone-steps.md) - a null strategy in AnswerService.loadContainer; one-line guard; the owner files it with VEuPathDB.
17. [The e2e specs follow the single agent](the-e2e-specs-follow-the-single-agent.md) - three specs that covered only pipeline cards are deleted; fifteen specs read testids the web no longer draws and every chat recording was made on the pipeline's arcs; rewire, record in one targeted QA run, replay offline.
19. [The row click and uat N1 are verified on QA](the-row-click-and-uat-n1-are-verified-on-qa.md) - no Playwright test clicks a row and checks the next turn, and N1 was never replayed on the single agent; add the test and record both in one targeted run.
20. [The e2e tier runs on replayed recordings](the-e2e-tier-runs-on-replayed-recordings.md) - the build 72 set replays 166 of 189 clean on veupathdb-py 0.9.0b27 and veupathdb-mcp 0.9.0b33; record the stale and missing tests, then `E2E_ENABLED`.
21. [Three site bugs are reported to VEuPathDB](three-site-bugs-are-reported-to-veupathdb.md) - OrthoMCL's Single Copy Orthogroups runs the genome-count query (8,699 groups, largest 1,255 proteins); WDK answers 500, not 422, when a hidden parameter empties a dependent vocabulary; the phyletic parser recurses once per operator with no bound and froze the QA OrthoMCL instance.
22. [A decision model is chosen on our own scorecards](a-decision-model-is-chosen-on-our-own-scorecards.md) - PARKED: the OpenAI Decisions API serves search candidates in veupathdb-mcp; the injection screen and disagreement flag are unwired, and Clef was never measured against Jev's scorecards.
23. [Each site release is checked for a per-user search vocabulary](each-site-release-is-checked-for-a-per-user-search-vocabulary.md) - the WDK catalog shares one copy of a search definition across logins, correct only while no gene search's vocabulary takes `user_id`; search ApiCommonModel and EbrcModelCommon at every release.
24. [A dependent pick's label is the vocabulary it was bound under](a-dependent-picks-label-is-the-vocabulary-it-was-bound-under.md) - a dependent pick is labelled under its own parents; the site-default count still reads a dependent pick at the published default, and no recorded dependent pick has a non-empty published default yet.
25. [A recorded gold strategy builds from its file](a-recorded-gold-strategy-builds-from-its-file.md) - no recorded gold file validates as a typed step tree, so the gold build route builds none of them.
26. [A histogram fit and a byValue fit agree on one step](a-histogram-fit-and-a-by-value-fit-agree-on-one-step.md) - the recorded tm_count histogram sums to 854 transcripts and the byValue report of the same search to 840, with no request bodies kept; record one step with both reports, `totalCount` and the bodies, since until then a histogram fit may overstate its total.
27. [A join under a saved-strategy branch is not measured](a-join-under-a-saved-strategy-branch-is-not-measured.md) - a combine added above a step inside an inserted saved strategy may land inside the nested strategy on the site; measure the WDK tree, then write the six headings.
28. [Why a DESeq job with replicates failed](why-a-deseq-job-with-replicates-failed.md) - a hostdb DESeq job with 4 and 31 samples failed and the job's files hold no R message; nothing waits on this. Reproduce it from the subset, or ask the team that owns the service.
29. [A past call to an undeclared tool is checked on each provider](check-foreign-tool-calls-per-provider.md) - every past call to a tool the request does not offer is sent as text on every provider; once a working key is available, run one live request per provider with such a history and keep the call form where the provider accepts it.
30. [A clade name resolves to the organisms the site holds](a-clade-name-resolves-to-the-organisms-the-site-holds.md) - a request that names a clade for an orthology question should become that clade's organisms in the site's tree; trace one on a built strategy, measure which clade names the OrthoMCL tree lacks, and load NCBI lineages only if that gap is real.

## Known and accepted

Not backlog. Recorded as decisions because they were chosen, not deferred:

- [One injection judge, and what a failed judgement means](../decisions/one-injection-judge-and-what-a-failed-judgement-means.md)
- [No faker or msw generation](../decisions/no-faker-or-msw-generation.md)
- [The nested tree stays at the wire boundary](../decisions/nested-tree-at-the-wire-boundary.md)
