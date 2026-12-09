"""Reconstruction selection provenance shared by downstream readers."""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path


KEY = "reconstruction_provenance"


def input_pid_policies(source):
    """Read both declared detector policies once; absence is legacy unspecified."""
    record = source.Get("preanalysis_provenance")
    try:
        metadata = json.loads(record.GetTitle()) if record else {}
        if not isinstance(metadata, dict):
            raise ValueError("expected an object")
    except (AttributeError, TypeError, ValueError) as error:
        raise ValueError("invalid preanalysis provenance PID policies") from error
    policies = {}
    for detector in ("forward", "central"):
        field = f"{detector}_pid_policy"
        if field not in metadata:
            policies[detector] = None
            continue
        policy = metadata[field]
        if (not isinstance(policy, dict) or not isinstance(policy.get("name"), str)
                or not policy["name"].strip()):
            raise ValueError(f"invalid preanalysis provenance {field}")
        policies[detector] = policy
    return policies


def input_run_states(source):
    """Read the optional acquisition run universe, including zero-yield states."""
    record = source.Get("preanalysis_provenance")
    if not record:
        return []
    try:
        metadata = json.loads(record.GetTitle())
        if not isinstance(metadata, dict):
            raise ValueError("expected an object")
        states = metadata.get("input_run_states", [])
        if not isinstance(states, list):
            raise ValueError("input_run_states must be a list")
        keys = ("run", "polarization", "input", "skipped_no_tagger")
        for state in states:
            if not isinstance(state, dict) or any(
                    isinstance(state.get(key), bool) or not isinstance(state.get(key), int)
                    for key in keys):
                raise ValueError("run-state fields must be integers")
            if not 0 <= state["skipped_no_tagger"] <= state["input"]:
                raise ValueError("invalid acquisition counters")
    except (AttributeError, TypeError, ValueError) as error:
        raise ValueError("invalid preanalysis provenance input_run_states") from error
    return states


def acquisition_counts(states):
    """Seed selected cutflow with acquisition counters once per source file."""
    counts = defaultdict(Counter)
    for state in states:
        counts[(state["run"], state["polarization"])].update({
            "input": 0, "raw_input": state["input"],
            "skipped_no_tagger": state["skipped_no_tagger"],
        })
    return counts


def stage1_domain(gate):
    """Carry the model's declared coverage through ROOT reconstruction outputs."""
    if gate is None:
        return None
    domain = {"beam_profile": getattr(gate, "beam_profile", None),
              "energy_range_gev": getattr(gate, "energy_range_gev", None)}
    supported = getattr(gate, "supported_profiles", None)
    if supported is not None:
        domain["supported_profiles"] = supported
    return domain


def file_identities(paths):
    """Hash input bytes, keeping canonical paths and sizes for reproducibility."""
    identities = []
    for path in sorted(map(Path, paths)):
        with path.open("rb") as stream:
            hasher = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                hasher.update(chunk)
            digest = hasher.hexdigest()
        identities.append({"path": str(path.resolve()), "size": path.stat().st_size,
                           "sha256": digest})
    return identities


def require_chi2_pairing(metadata):
    """Stage-1-only comparisons may not reinterpret a candidate-ranking study."""
    if ('pairing' in metadata.get('selection', {})
            or 'stage2_domain' in metadata or 'stage2_model_inputs' in metadata):
        raise ValueError('Stage-1-only comparison requires chi2 pairing; Stage-2 is unsupported')


def _validate_stage2_declaration(metadata):
    """Check explicit declarations offline; absence retains historical schema 2."""
    selection = metadata.get('selection', {})
    declared = ('pairing' in selection or 'stage2_domain' in metadata or 'stage2_model_inputs' in metadata)
    if not declared:
        return

    def require(condition, reason):
        if not condition:
            raise ValueError(f'Stage-2 provenance: {reason}')

    def digest(value):
        return (isinstance(value, str) and len(value) == 64
                and all(c in '0123456789abcdef' for c in value))

    def identities(records):
        require(isinstance(records, list) and bool(records), 'missing artifact identities')
        result = {}
        for row in records:
            require(isinstance(row, dict) and isinstance(row.get('path'), str) and bool(row['path'])
                    and type(row.get('size')) is int and row['size'] >= 0
                    and digest(row.get('sha256')), 'invalid artifact identity')
            name = Path(row['path']).name
            require(name not in result, 'duplicate artifact identity')
            result[name] = row['sha256']
        return result

    def bounds(value):
        require(isinstance(value, (tuple, list)) and len(value) == 2
                and all(type(v) in (int, float) and math.isfinite(v) for v in value)
                and 0 < value[0] < value[1], 'invalid energy domain')
        return value

    try:
        marker = selection['pairing']
        domain = metadata['stage2_domain']
        require(isinstance(marker, dict) and isinstance(domain, dict)
                and marker.get('algorithm') == 'stage2_candidate_bdt'
                and set(marker) == {'algorithm', 'model_sha256', 'metadata_sha256'}, 'invalid pairing marker')
        require(all(domain.get(key) == value for key, value in marker.items())
                and digest(marker['model_sha256']) and digest(marker['metadata_sha256']), 'inconsistent pairing identity')
        artifacts = identities(metadata['stage2_model_inputs'])
        release = domain.get('release')
        transfer_allowed = False
        receipts = {'model.json', 'metadata.json', 'selection.json',
                    'validation.json', 'pretest-checks.json', 'metrics.json'}
        if release is not None:
            from reconstruction.runtime.stage2_release import release_spec
            receipts.update(('manifest.json', 'completion.json', 'promotion.json'))
            require(isinstance(release, dict)
                    and set(release) == {'id', 'promotion_sha256', 'authorization'}
                    and digest(release['promotion_sha256'])
                    and release['promotion_sha256'] == artifacts.get('promotion.json'),
                    'invalid runtime promotion')
            spec = release_spec(release['id'])
            require(release['authorization'] == spec['authorization'], 'invalid runtime authorization')
            transfer_allowed = spec['stage1_policy'] == 'compatible_gate_with_recorded_identity'
            require(all(artifacts.get(Path(path).name) == value for path, value in spec['files'].items()),
                    'promoted artifact identity mismatch')
        else:
            receipts.add('frozen-inputs.json')
        require(set(artifacts) == receipts
                and artifacts['model.json'] == marker['model_sha256']
                and artifacts['metadata.json'] == marker['metadata_sha256'], 'model identity mismatch')
        stage1 = identities(metadata['model_inputs'])
        require(set(stage1) == {'bdt_stage1.json', 'stage1_provenance.json', 'stage1_threshold.txt'}
                and stage1 == domain['actual_stage1_hashes' if transfer_allowed else 'frozen_stage1_hashes'],
                'Stage-1 binding mismatch')
        threshold = domain['actual_stage1_threshold' if transfer_allowed else 'stage1_threshold']
        require(type(threshold) in (int, float) and math.isfinite(threshold) and 0 <= threshold <= 1
                and selection['bdt_threshold'] == threshold, 'Stage-1 threshold mismatch')
        from graal_common.physics.channels import M_PROTON
        require(metadata['channel'] == domain['channel'] == domain['hypothesis'] == 'eta_pi0'
                and selection['partner_mass_gev'] == M_PROTON
                and selection['protons'] == 'exactly_one'
                and selection['photons'] == domain['photons'] == 'exactly_four_after_stage1',
                'unsupported channel, target or multiplicity')
        require(domain['experimental_only'] is True and domain['signal_only'] is True
                and domain['test_previously_examined'] is True
                and isinstance(domain['label_policy'], str) and bool(domain['label_policy'].strip())
                and domain['tie_policy'] == 'lowest_maintained_candidate_index'
                and domain['eligibility_policy'] == 'at least chi2 correct count on qualified primary and common nominal test',
                'experimental policy missing or inconsistent')
        config = domain['config']
        require(digest(domain['feature_schema_sha256']), 'invalid feature schema identity')
        if release is not None:
            require(config == spec['config'] and domain['beam_profile'] == spec['profile'],
                    'invalid promoted feature/model declaration')
            require(domain['frozen_stage1_hashes'] == spec['frozen_stage1_hashes']
                    and domain['stage1_threshold'] == spec['stage1_threshold']
                    and domain['energy_range_gev'] == spec['energy_range_gev'], 'promoted Stage-1/domain mismatch')
            if transfer_allowed:
                reference_match = (stage1 == spec['frozen_stage1_hashes'] and threshold == spec['stage1_threshold'])
                require(domain['stage1_policy'] == spec['stage1_policy']
                        and domain['performance_policy'] == spec['performance_policy']
                        and domain['stage1_reference_match'] is reference_match
                        and domain['performance_domain'] == ('reference_gate' if reference_match else 'unmeasured_gate_transfer'),
                        'invalid Stage-1 transfer policy')
        else:
            require(isinstance(config, dict) and set(config) == {'feature_set', 'objective', 'n_estimators', 'max_depth'}
                    and config['feature_set'] in ('mass2', 'full18', 'geometry23')
                    and config['objective'] in ('classifier', 'ranker')
                    and type(config['n_estimators']) is int and type(config['max_depth']) is int
                    and (config['n_estimators'], config['max_depth']) in ((160, 2), (160, 3), (320, 3), (320, 4)),
                    'invalid feature/model declaration')
        profile = domain['beam_profile']
        require(profile in ('uv', 'vis') and metadata['beam_profile'] == profile, 'profile mismatch')
        low, high = bounds(domain['energy_range_gev'])
        selected_low, selected_high = bounds(selection['energy_range_gev'])
        require(low <= selected_low < selected_high <= high, 'domain does not cover reconstruction')
        from graal_common.physics.beam_profiles import get_beam_profile
        from graal_common.physics.energy_binning import EnergyBinning
        EnergyBinning((low, high)).validate_profile(get_beam_profile(profile))
        stage1_domain = metadata['bdt_domain']
        if 'supported_profiles' in stage1_domain:
            stage1_bounds = bounds(stage1_domain['supported_profiles'][profile])
        else:
            require(stage1_domain['beam_profile'] == profile, 'Stage-1 profile mismatch')
            stage1_bounds = bounds(stage1_domain['energy_range_gev'])
        require(stage1_bounds[0] <= low < high <= stage1_bounds[1], 'Stage-1 coverage mismatch')
        sources = metadata['source_files']
        require(isinstance(sources, list), 'missing feature implementation sources')
        names = {Path(row['path']).name for row in sources
                 if isinstance(row, dict) and isinstance(row.get('path'), str) and digest(row.get('sha256'))}
        require({'stage2_optimization.py', 'stage2_diagnostic.py'} <= names, 'missing feature implementation sources')
        if release is not None:
            require({'stage2_search.py', 'stage2_cluster_features.py', 'stage2_release.py'} <= names,
                    'missing promoted feature implementation sources')
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f'Stage-2 provenance: missing or malformed declaration: {error}') from error


def validate_reconstruction_selection(source, tree) -> dict:
    """Require positive certification of the pairing/missing-mass selection."""
    record = source.Get(KEY)
    if not record:
        raise ValueError("reconstruction provenance missing; rebuild from selected h85/h80")
    try:
        metadata = json.loads(record.GetTitle())
    except (AttributeError, TypeError, ValueError) as error:
        raise ValueError("invalid reconstruction provenance") from error
    if (not isinstance(metadata, dict) or type(metadata.get("schema")) is not int
            or metadata["schema"] != 2
            or metadata.get("selection_algorithm") != "pairing_missing_mass"):
        raise ValueError("reconstruction selection requires schema=2, selection_algorithm=pairing_missing_mass")
    forbidden = {"eta_fit", "pi0_fit", "proton_fit", "eta_fit_gamma1", "eta_fit_gamma2",
                 "pi0_fit_gamma1", "pi0_fit_gamma2", "fit_chi2", "fit_ndf", "fit_converged"}
    present = forbidden.intersection(branch.GetName() for branch in tree.GetListOfBranches())
    if present:
        raise ValueError(f"reconstruction selection forbids fitted branches: {sorted(present)}")
    _validate_stage2_declaration(metadata)
    return metadata


def validate_energy_domain(metadata, profile, energy_range, *, requires_bdt, allow_legacy=False):
    """An expanded analysis cannot recover events discarded upstream."""
    from graal_common.physics.beam_profiles import get_beam_profile
    from graal_common.physics.energy_binning import EnergyBinning

    _validate_stage2_declaration(metadata)

    beam = get_beam_profile(profile)
    requested = EnergyBinning(energy_range).validate_profile(beam).energy_range_gev
    bounds = metadata.get("selection", {}).get("energy_range_gev")
    if bounds is None:
        if allow_legacy and metadata.get("beam_profile") is None:
            # Standalone reconstruction historically allowed no profile and
            # no energy cut. Preserve its nominal compatibility, not expansion.
            bounds = beam.energy_range_gev
        else:
            raise ValueError("reconstruction energy range missing; rebuild for requested grid")
    domain = EnergyBinning(bounds).validate_profile(beam).energy_range_gev
    if domain[0] > requested[0] or domain[1] < requested[1]:
        raise ValueError("reconstruction energy range does not cover requested grid")
    stored_profile = metadata.get("beam_profile")
    if stored_profile != profile and not (allow_legacy and stored_profile is None):
        raise ValueError("reconstruction beam profile missing or mismatched; rebuild")
    if requires_bdt:
        model = metadata.get("bdt_domain") or {}
        if "supported_profiles" in model:
            profiles = model["supported_profiles"]
            if not isinstance(profiles, dict) or profile not in profiles:
                raise ValueError("shared BDT does not cover requested profile")
            bounds = EnergyBinning(profiles[profile]).validate_profile(beam).energy_range_gev
            if bounds[0] > requested[0] or bounds[1] < requested[1]:
                raise ValueError("shared BDT energy range does not cover requested grid")
            return
        if allow_legacy and model.get("beam_profile") is None and model.get("energy_range_gev") is None:
            return
        if model.get("beam_profile") != profile or model.get("energy_range_gev") is None:
            raise ValueError("BDT energy domain missing or mismatched; rebuild with validated model")
        bounds = EnergyBinning(model["energy_range_gev"]).validate_profile(beam).energy_range_gev
        if bounds[0] > requested[0] or bounds[1] < requested[1]:
            raise ValueError("BDT energy range does not cover requested grid")
