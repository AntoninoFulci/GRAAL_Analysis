"""Resolve runtime sources and apply the CPU budget to pipeline commands."""
from __future__ import annotations

from dataclasses import replace
import hashlib
import importlib
import os
from pathlib import Path

from graal_common.parallel import thread_environment, validate_workers
from .logging import run_streamed
from .models import ArtifactGroup, PipelinePlan, PipelineError, Stage


def preanalysis_sources(repo_root: Path) -> tuple[Path, ...]:
    """Freeze both PID routes because auto resolves the producer per acquisition."""
    native = repo_root / "01_pre_analysis"
    contours = repo_root / "data/mc_pid/etadeu_v1"
    return (
        *(native / name for name in ("PreAnalysis.C", "PreAnalysis.h", "RawTrackContract.h",
                                     "CutManager.h", "LegacyForwardPid.h", "PidBoundary.h")),
        *(contours / name for name in ("proton_ow_sim.json", "pion_ow_sim.json",
                                       "proton_bgo_sim.json", "pion_bgo_sim.json")),
    )


def installed_package_sources(package_name: str) -> tuple[Path, ...]:
    """Inventory the Python package selected by this interpreter, including wheels."""
    package = importlib.import_module(package_name)
    location = getattr(package, "__file__", None)
    if location is None:
        raise ValueError(f"source location unavailable for package {package_name}")
    root = Path(location).resolve().parent
    sources = tuple(sorted(path for path in root.rglob("*.py") if "tests" not in path.relative_to(root).parts))
    if not sources or Path(location).resolve() not in sources:
        raise ValueError(f"source inventory is empty or incomplete for package {package_name}: {root}")
    return sources


def configure_resources(stages: PipelinePlan, *, cpus: int, seed: int, extraction_workers: int = 1) -> PipelinePlan:
    validate_workers(cpus)
    validate_workers(extraction_workers)
    if extraction_workers > cpus:
        raise ValueError('extraction workers exceed the CPU budget')
    if isinstance(seed, bool) or not isinstance(seed, int) or not 1 <= seed < 2**32:
        raise ValueError('seed must be between 1 and 2**32-1')

    def configure_stage(stage: Stage) -> Stage:
        argv = stage.argv
        kind = stage.kind
        if kind == 'generate':
            if not stage.seed_key:
                raise PipelineError('MC stage requires explicit seed_key')
            digest = hashlib.sha256(f'{seed}:{stage.seed_key}'.encode()).digest()
            task_seed = int.from_bytes(digest[:4], 'big') or 1
            argv = (*argv[:-1], argv[-1][:-1] + f',{task_seed})')
        elif kind in ('select', 'calibrate_flux'):
            argv += ('--threads', str(cpus))
        elif kind == 'train':
            argv += ('--nthread', str(cpus))
        elif kind == 'features':
            argv += ('--workers', str(cpus), '--seed-policy', 'channel-v1', '--loss-seed', str(seed))
        elif kind == 'extract':
            argv += ('--workers', str(extraction_workers))
        elif kind == 'reconstruct_bdt':
            method = argv[argv.index('--pairing-method') + 1] if '--pairing-method' in argv else 'stage2'
            argv += ('--workers', str(cpus if method == 'chi2' and '--stage2-model-dir' not in argv else 1))
        elif kind in ('reconstruct_chi2', 'flux_study', 'plots'):
            argv += ('--workers', str(cpus))
        return replace(stage, argv=argv)

    return tuple(replace(entry, stages=tuple(configure_stage(stage) for stage in entry.stages))
                 if isinstance(entry, ArtifactGroup) else configure_stage(entry) for entry in stages)


def bounded_runner(argv, **kwargs):
    """Native stages opt into their explicit budget; all other pools default1."""
    return run_streamed(argv, env={**os.environ, **thread_environment(1)}, **kwargs)
