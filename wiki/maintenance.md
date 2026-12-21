# Maintenance and tests

The root README introduces the project; this wiki owns current technical guidance. Keep only active plans under `docs/plans/`, original papers under `docs/reference_papers/`, manuscripts under `docs/papers_to_publish/`, and persistent scientific reference material under `docs/reference/`. Keep machine-readable runtime/provenance references in their owning packages. Preserve source data, period cuts, BDT bundles/provenance, bibliography, Fortran and geometry snapshots. Never edit a historical ROOT result to satisfy a new contract.

Run tests in a named diagnostic campaign with absolute temporary/cache roots. From the checkout root:

```bash
TASK_ROOT="$PWD/results_test/manual-verification"
mkdir -p "$TASK_ROOT/tmp" "$TASK_ROOT/mpl"
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$TASK_ROOT/tmp"
export MPLCONFIGDIR="$TASK_ROOT/mpl"
python -B -m pytest -q tests/test_wiki.py tests/test_wiki_sync.py tests/test_run_pipeline.py --basetemp="$TASK_ROOT/pytest-tmp" -o cache_dir="$TASK_ROOT/pytest-cache"
```

The analysis test paths are declared in [pyproject.toml](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/pyproject.toml). The retired theory suite is archived with its sources and is not part of current verification; [restart requirements](09-theory) apply to future work. Use focused tests for the changed boundary, then required integration checks. Do not launch long scientific jobs or modify farm campaigns for routine maintenance. Explicit build directories belong under `results_test/`.

Clean up temporary worktrees and generated test artifacts as soon as they are no longer needed for the task, review or debugging. Before handoff, verify no running job depends on them and preserve any uncommitted or unmerged sources before removing a worktree. Remove disposable outputs, caches, virtual environments and builds, then empty campaign directories and stale worktree registrations. Retain only evidence needed for unresolved failures, scientific provenance or recovery, recording why it is still needed; remove it when that need ends. Do not archive reproducible clutter by default. Maintained test source files and protected scientific inputs/results are outside this cleanup. `results_test/` is temporary workspace, not a permanent archive; recreate only the campaign directories needed for new work.

[Wiki tests](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/tests/test_wiki.py) validate links, unique navigation, supported command contracts and retired interfaces, without a fixed page count. [Sync tests](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/tests/test_wiki_sync.py) publish only to temporary local Git remotes and verify deletion/idempotence. `scripts/sync-wiki.sh` publishes the current page set to GitHub Wiki, pruning obsolete pages. Set `WIKI_REMOTE` to a local fixture remote when testing; actual external publication is an explicit integration action.

Graphify output is generated evidence. Rebuild it after source/document changes before treating it as current architecture. Do not ingest archived plans, generated reports or the graph itself as current source. The completed refactor [specification](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/fd00a45b01b13c690afa1645687e73a18eb873e3/docs/plans/2026-10-23-repository-refactor-spec.md) and [plan](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/fd00a45b01b13c690afa1645687e73a18eb873e3/docs/plans/2026-10-23-repository-refactor-plan.md) are historical Git records, retired from the checkout on 24 October 2026. Open scientific work remains in [status](status). Only unresolved scientific specifications and active campaign plans remain under `docs/plans/`; [current status](status) lists them.

The [Graphify corpus policy](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/docs/reference/graph-corpus.json) explicitly selects current code, tests, configuration, wiki and scientific text references. A fresh build uses the installed Graphify interpreter (override with `GRAPHIFY_PYTHON`) and a new diagnostic directory:

```bash
GRAPH_RUN="$PWD/results_test/manual-graph-rebuild"
bash scripts/rebuild_graph.sh prepare --run-dir "$GRAPH_RUN"
# Inspect detection.json and every detection shard before extraction.
bash scripts/rebuild_graph.sh ast --run-dir "$GRAPH_RUN"
# Run each prompts/chunk-NN.txt with the host agent, writing its exact JSON output.
# All chunks are disjoint, freshly read and bound to corpus/spec hashes.
bash scripts/rebuild_graph.sh build --run-dir "$GRAPH_RUN"
bash scripts/rebuild_graph.sh verify --run-dir "$GRAPH_RUN"
bash scripts/rebuild_graph.sh publish --run-dir "$GRAPH_RUN"
```

Host semantic extraction is a required manual agent step; the shell command cannot invoke the conversation model. It must follow the installed Graphify extraction specification. Missing chunks, missing document coverage or source changes stop the build. Start a new run after source changes. AST caches are fresh for each extraction invocation, and cross-stage resolution uses only that invocation's corpus. Review `health.txt`, `community-summary.json`, candidate coverage and source-cited queries before publishing. HTML above 5,000 nodes uses an aggregated community view. Publication verifies and archives every previous active output by SHA-256; generated graph output remains reproducible evidence, not normative documentation. Host token counters are explicitly unknown when the orchestrator does not expose usage.

If a command fails, check the selected PyROOT-compatible interpreter, declared checkout root, input digests/cohort, BDT coverage and ROOT provenance before recomputation. Retain the failing log and existing valid artifacts. Missing calibration/flux coverage is a scientific input issue, not a reason to substitute synthetic flux.

## Software review, 14 December 2026

The local review in `results_test/review-20261214/review.md` covered input protection, ROOT I/O, model validation and exposure accounting. When checking these changes, include the three `test_parallel.py` files from stages 00, 07 and 08 in one invocation. Earlier collection could silently repeat the first module. The test configuration now requires pytest ≥ 8.1.1 and resolves the local test package.

The review recorded 4,523 distinct passes across groups, 17 skipped cases and one optional module skipped during collection. Eleven transport failures were rechecked with the nominal deuterium geometry. All 28 nominal cases passed in that configuration. These counts describe the December review across separate runs. See [Stage 08](08-observable-extraction) for the distinction between pooled exposures and the legacy bootstrap.

## Repository consolidation, 9 December 2026

The integration snapshot `9e1bd99a8f10d1e2ed84c1d2d2e61808ad519d78` preserves the previously uncommitted detector, PID, pairing and flux work before cleanup. Nineteen completed/superseded plans were retired with exact paths and SHA-256 values in the [retirement registry](../docs/reference/retired-plans-20261209.json). Eleven active plans remain; completed engineering must not be confused with scientific qualification.

The root README is an entry point. Detailed [pipeline configuration](pipeline-configuration) and [Geant4 setup](geant4-setup) now live here. [Current status](status) separates open work from the full [dated history](validation-history), which is excluded from the current Graphify corpus. The old graph remains explicitly stale until a separate rebuild; no new architecture claim relies on it.

Original research notes moved unchanged from `docs/appunti.md` to [reference notes](../docs/reference/analysis-notes.md); the [relocation record](../docs/reference/maintenance-relocations-20261209.json) carries their unchanged hash. The presentation builder was retired after its deck/assets had already been removed; its source remains in the integration snapshot and the complete older deck in commit `5f7b8579647160e563dbfb5095a4aead5f0dc4e5`.

FLUKA geometry inputs, including apparent editor backups, remain protected because accepted manifests authenticate their exact paths and bytes. Git preserves CRLF in the two region maps explicitly. Local `papers/` is an independent Overleaf Git checkout used by an active manuscript task; it is ignored by this repository, preserved in place and not converted to a gitlink. Versioned manuscript sources remain under `docs/papers_to_publish/`.

The local maintenance campaign `results_test/repository-maintenance-20261209/` retains verification logs and the deletion inventory as evidence for this integration. Synthetic pytest fixtures, compiler intermediates and caches can be removed after checking process use. Hash-bound scientific binaries, models, manifests, sources and reports remain; a directory named `build` is not sufficient evidence that it is disposable.

Verification for this integration: the initial repository-wide run recorded 3,679 passed, 414 skipped and 51 failed. Failures identified outdated Stage-2/χ² test assumptions, a ROOT fixture collection type, documentation/corpus defects and the host Fortran deployment target. After correction, separate boundary suites passed 149 maintenance, 110 workflow and 65 reconstruction checks; the Fortran oracle also passed. All 48 remaining collected previously failing cases passed together; renamed/expanded parameter cases are covered by the focused suites, and the obsolete mandatory-χ² plotting case was removed because BDT-only plotting has positive coverage. No skip, tolerance or scientific runtime policy was relaxed. The Fortran check used task-scoped `MACOSX_DEPLOYMENT_TARGET=15.0` because the installed compiler rejected the host's `18.0` target. These results do not claim that the 414 skipped cases were executed.
