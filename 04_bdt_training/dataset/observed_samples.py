"""Pre-Stage-1 Geant4 observations, with no detector-response resampling."""
from __future__ import annotations

import numpy as np
from graal_common.stage1.features import compute_stage1_features


def observed_features(photons, proton, beam_energy, hypothesis):
    photons, proton, energy = map(np.asarray, (photons, proton, beam_energy))
    n = len(energy)
    if energy.shape != (n,) or photons.shape != (n, 4, 4) or proton.shape != (n, 4):
        raise ValueError('observations require exactly four photons and one proton per event')
    beam = np.column_stack((np.zeros(n), np.zeros(n), energy, energy))
    return compute_stage1_features(photons, proton, beam, hypothesis)


def join_origins(source_sha256, source_entry, h70_entry, selected_entry):
    import re
    source_entry, h70_entry, selected_entry = map(np.asarray, (source_entry, h70_entry, selected_entry))
    n = len(source_entry)
    if not re.fullmatch(r'[0-9a-f]{64}', source_sha256):
        raise ValueError('invalid original truth SHA256')
    if (source_entry.shape != (n,) or h70_entry.shape != (n,) or n == 0
            or not np.array_equal(source_entry, np.arange(n))):
        raise ValueError('incomplete exported source ledger')
    present = h70_entry[h70_entry >= 0]
    if not np.array_equal(np.sort(present), np.arange(len(present))):
        raise ValueError('missing or duplicate h70 ledger entries')
    if (selected_entry.ndim != 1 or len(np.unique(selected_entry)) != len(selected_entry)
            or np.any(selected_entry < 0) or np.any(selected_entry >= len(present))):
        raise ValueError('missing or duplicate selected parent entries')
    full = np.asarray([f'{source_sha256}:{int(i)}' for i in source_entry])
    inverse = np.empty(len(present), dtype=np.int64)
    inverse[present] = np.flatnonzero(h70_entry >= 0)
    return full, full[inverse[selected_entry.astype(int)]]


def load_observed_manifest(path):
    """Validate the v1 manifest and return its payload with verified file paths."""
    import hashlib
    import json
    from pathlib import Path
    from graal_common.physics.channels import CHANNELS
    from graal_common.physics.beam_profiles import get_beam_profile
    from graal_common.physics.energy_binning import EnergyBinning

    path = Path(path).resolve(strict=True)
    manifest = json.loads(path.read_text())
    if not isinstance(manifest, dict) or manifest.get('selection_stage') != 'h85_pre_stage1':
        raise ValueError('selection stage must be h85_pre_stage1')
    if set(manifest) != {'schema', 'selection_stage', 'profile', 'energy_range_gev', 'signal_channel', 'channels'} or manifest['schema'] != 1:
        raise ValueError('unsupported observed manifest schema')
    profile = get_beam_profile(manifest['profile'])
    bounds = manifest['energy_range_gev']
    if not isinstance(bounds, list) or len(bounds) != 2:
        raise ValueError('invalid energy domain')
    EnergyBinning(tuple(bounds)).validate_profile(profile)
    channels = manifest['channels']
    if (not isinstance(channels, dict) or len(channels) < 2 or
            manifest['signal_channel'] not in channels or set(channels) - set(CHANNELS)):
        raise ValueError('manifest requires registered signal and background channels')
    for channel, files in channels.items():
        if not isinstance(files, dict) or set(files) != {'observed', 'h70', 'h70_ledger', 'h70_provenance', 'beam_ledger', 'transport'}:
            raise ValueError(f'incomplete observed channel {channel}')
        for kind, identity in files.items():
            if not isinstance(identity, dict) or set(identity) != {'path', 'sha256'}:
                raise ValueError(f'invalid file identity {channel}/{kind}')
            item = (path.parent / identity['path']).resolve(strict=True)
            with item.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            if digest != identity['sha256']:
                raise ValueError(f'SHA256 mismatch for {channel}/{kind}')
            identity['path'] = str(item)
    return manifest


def validate_native_coverage(source_identity, channel, domain):
    """Bind channel and configured generator range to the declared model domain."""
    if not isinstance(source_identity, dict) or source_identity.get('channel') != channel.name:
        raise ValueError(f'native generator channel does not match {channel.name!r}')
    try:
        window = np.asarray(source_identity['beam_window_GeV'], dtype=float)
        bounds = np.asarray(domain, dtype=float)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('invalid native generator coverage') from exc
    if (window.shape != (2,) or bounds.shape != (2,) or not np.isfinite(window).all()
            or not np.isfinite(bounds).all() or window[0] >= window[1] or bounds[0] >= bounds[1]):
        raise ValueError('invalid native generator coverage')
    # Below a channel's production threshold it has no physical support, so its
    # generator need cover only the intersection with the declared model domain.
    required_low = max(bounds[0], channel.production_threshold_gev)
    if required_low >= bounds[1] or window[0] > required_low + 1e-12 or window[1] < bounds[1] - 1e-12:
        raise ValueError(f'native generator coverage for {channel.name!r} does not cover supported model domain')


def load_observed_channel(files, hypothesis, beam_target, *, channel, domain):
    """Load a channel only after proving every selected row's exported parent."""
    import json
    from pathlib import Path
    import ROOT
    import uproot
    from bdt_training.dataset.mc_samples import ChannelSample
    from mc_simulation.geant4.beam_ledger import read_beam_ledger

    paths = {key: Path(value['path']) for key, value in files.items()}
    beam, beam_meta, _ = read_beam_ledger(paths['beam_ledger'], transport_root=paths['transport'])
    validate_native_coverage(beam_meta.get('source_identity'), channel, domain)
    with uproot.open(paths['h70_ledger']) as f, uproot.open(paths['h70_provenance']) as proof_file:
        ledger = f['h70_events'].arrays(['source_entry', 'h70_entry', 'run', 'event'], library='np')
        metadata = json.loads(str(f['metadata']))
        summary = json.loads(str(f['summary']))
        proof = json.loads(str(proof_file['metadata']))
    if (proof.get('configuration') != metadata or
            proof.get('input_sha256', {}).get(str(paths['beam_ledger'])) != files['beam_ledger']['sha256'] or
            proof.get('input_sha256', {}).get(str(paths['transport'])) != files['transport']['sha256'] or
            proof.get('output_sha256', {}).get('ledger.root') != files['h70_ledger']['sha256'] or
            files['h70']['sha256'] not in proof.get('output_sha256', {}).values() or
            metadata.get('generation_provenance') != beam_meta):
        raise ValueError('h70 provenance identity mismatch')
    n = len(beam['event'])
    if (summary.get('events') != n or proof.get('events') != n or
            not np.array_equal(ledger['run'], beam['run']) or
            not np.array_equal(ledger['event'], beam['event']) or
            not np.array_equal(ledger['source_entry'], beam['source_entry'])):
        raise ValueError('incomplete h70/beam ledgers')
    root = ROOT.TFile.Open(str(paths['observed']))
    if not root or root.IsZombie():
        raise ValueError('cannot open h85 observations')
    try:
        tree = root.Get('h85')
        record = root.Get('preanalysis_provenance')
        if not tree or not record or root.Get('reconstruction_provenance'):
            raise ValueError('observations require pre-Stage1 h85 and preanalysis provenance')
        meta = json.loads(record.GetTitle())
        inputs = meta.get('inputs', [])
        if not any(Path(v.get('path', '')).resolve() == paths['h70'] and
                   v.get('sha256') == files['h70']['sha256'] for v in inputs):
            raise ValueError('h85 preanalysis does not identify h70 input')
        photons, protons, energies, entries = [], [], [], []
        def vector(v):
            return [v.Px(), v.Py(), v.Pz(), v.E()]
        for event in tree:
            if Path(str(event.RawSourceFile)).resolve() != paths['h70']:
                raise ValueError('h85 raw source mismatch')
            if event.gammas.size() != 4 or event.protons.size() != 1:
                raise ValueError('h85 must contain exactly four photons and one proton')
            photons.append([vector(event.gammas[i]) for i in range(4)])
            protons.append(vector(event.protons[0]))
            energies.append(event.beam.E())
            entries.append(int(event.RawSourceEntry))
    finally:
        root.Close()
    full, selected = join_origins(beam_meta['source_identity']['source_sha256'], beam['source_entry'], ledger['h70_entry'], np.asarray(entries, dtype=int))
    energy = np.asarray(energies, dtype=np.float64)
    if not len(energy) or not np.isfinite(energy).all():
        raise ValueError('empty or invalid observed beam')
    X = observed_features(np.asarray(photons), np.asarray(protons), energy, hypothesis)
    sample = ChannelSample(X=X, w_beam=np.ones(len(energy)), beam_E=energy,
                           p_surv=len(energy)/n, n_gen=n)
    response = metadata.get('response_source')
    if response is None:  # Legacy h70 exports required response and acquisition to match.
        response = {'run': metadata['acquisition_run'], 'period': metadata['period']}
    identity = dict(run=response['run'], period=response['period'],
                    acquisition_run=metadata['acquisition_run'], acquisition_period=metadata['period'])
    return sample, full, selected, identity


def final_weighted_support(profile, target, samples, splits):
    """Count independent h85 origins after domain selection, before weighting."""
    from bdt_training.dataset.grouped_split import SPLIT_NAMES
    from graal_common.stage1.training_support import MIN_FINAL_TRAIN_PER_CELL, validate_final_support

    if target is None:
        raise ValueError("final weighted support requires a measured beam spectrum")
    edges = target.edges
    counts = {
        name: {split: np.histogram(sample.beam_E[splits[name] == i], bins=edges)[0].tolist()
               for i, split in enumerate(SPLIT_NAMES)}
        for name, sample in samples.items()
    }
    support = dict(profile=profile, minimum_train_per_cell=MIN_FINAL_TRAIN_PER_CELL,
                   energy_edges_gev=edges.tolist(), counts=counts)
    validate_final_support(support, samples)
    return support


def observed_training_weights(channels, samples, splits, generated_train, target, signal_prior,
                              *, min_mc_per_bin=None):
    """Freeze density, channel shares and scale on training origins only."""
    from dataclasses import replace
    from bdt_training.beam_spectrum import MIN_MC_PER_BIN, reweight, validate_signal_support
    from bdt_training.dataset.channel_weights import channel_yield, compute_shares
    beam_weights, yields = {}, []
    for i, channel in enumerate(channels):
        sample, mask = samples[channel.name], splits[channel.name] == 0
        weights = (np.ones(len(sample.beam_E)) if target is None else
                   reweight(sample.beam_E, target,
                            MIN_MC_PER_BIN if min_mc_per_bin is None else min_mc_per_bin,
                            reference_E=sample.beam_E[mask]))
        beam_weights[channel.name] = weights
        if i == 0 and target is not None:
            validate_signal_support(sample.beam_E[mask], weights[mask], target)
        result = channel_yield(channel, sample.beam_E[mask], weights[mask], generated_train[channel.name])
        yields.append(replace(result, is_signal=i == 0))
    shares = compute_shares(yields, signal_prior)
    weights = {}
    for channel in channels:
        name = channel.name
        train_total = beam_weights[name][splits[name] == 0].sum()
        if train_total <= 0:
            raise ValueError(f'no training beam support for {name}')
        weights[name] = beam_weights[name] * shares[name] / train_total
    train_count = sum(np.count_nonzero(splits[c.name] == 0) for c in channels)
    scale = train_count / sum(weights[c.name][splits[c.name] == 0].sum() for c in channels)
    return {name: w * scale for name, w in weights.items()}


def select_domain(sample, selected_origins, bounds):
    """Apply runtime's inclusive beam window after all-origin split assignment."""
    from dataclasses import replace
    lo, hi = bounds
    mask = (sample.beam_E >= lo) & (sample.beam_E <= hi)
    return replace(sample, X=sample.X[mask], w_beam=sample.w_beam[mask],
                   beam_E=sample.beam_E[mask], p_surv=float(mask.sum()) / sample.n_gen), selected_origins[mask]
