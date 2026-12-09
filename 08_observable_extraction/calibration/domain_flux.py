"""Strict opt-in admission of measured own-state domain calibration sidecars."""
from __future__ import annotations

import math
from pathlib import Path

from calibration.domain_calibration import (
    KIND, SCHEMA_VERSION, authenticate, authenticated_domain_evidence, domain_code_identities, read_json,
    sha256, verify_h80,
)
from calibration.run_quality import load_run_quality
from graal_common.physics.beam_profiles import get_beam_profile
from observable_extraction.core.models import FluxExposure


def load_domain_exposures(path, *, sidecar_path, sidecar_sha256, reconstruction_path,
                          reconstruction_sha256, manifest_path, run_numbers, target,
                          beam_type, energy_range, quality, audit, allow_empty):
    """Authenticate then append only missing-by-coverage own POL1 domains.

The caller pins both optional inputs. Inclusive provenance defines the run
universe, including states with no reconstructed rows. Canonical values are
never overwritten. Polarization always uses the authenticated beam profile.
    """
    import ROOT
    from observable_extraction.calibration.flux_v2 import load_exposures, _histogram_state, _brem_value
    from observable_extraction.io.reconstructed_events import read_run_universe

    if not sidecar_sha256 or not reconstruction_path or not reconstruction_sha256 or manifest_path is None:
        raise ValueError('optional domain calibration requires pinned sidecar, reconstruction and manifest')
    pinned = dict(sidecar=dict(path=str(sidecar_path),sha256=sidecar_sha256),
                  reconstruction=dict(path=str(reconstruction_path),sha256=reconstruction_sha256))
    authenticate(pinned)
    payload = read_json(sidecar_path)
    if (type(payload.get('schema_version')) is not int or payload['schema_version'] != SCHEMA_VERSION
            or payload.get('kind') != KIND or payload.get('production_adopted') is not False
            or payload.get('scientific_qualified') is not False):
        raise ValueError('invalid optional domain schema or adoption state')
    inputs, code = payload['inputs'], payload['code']
    if set(inputs) != {'evidence','cells','raw_flux','canonical_flux','canonical_qa','manifest','run_quality','contract'}:
        raise ValueError('domain input identity block is incomplete')
    if code != domain_code_identities():
        raise ValueError('domain code identity block missing or conflicts')
    authenticate(inputs)
    authenticate(code)
    if (sha256(path) != inputs['canonical_flux']['sha256']
            or sha256(manifest_path) != inputs['manifest']['sha256']):
        raise ValueError('optional domain canonical/manifest identity conflicts')
    authenticated_quality = load_run_quality(inputs['run_quality']['path'])
    if quality != authenticated_quality:
        raise ValueError('optional domain run quality differs from authenticated policy')
    universe, cutflow = read_run_universe(Path(reconstruction_path))
    requested_runs = None if run_numbers is None else {int(run) for run in run_numbers}
    if requested_runs is not None and not requested_runs <= universe:
        raise ValueError('requested runs are outside reconstruction run universe')
    selected_runs = universe if requested_runs is None else universe & requested_runs
    profile = get_beam_profile(beam_type.lower())
    if target != profile.target:
        raise ValueError('optional domain beam/target is unsupported')
    groups = payload['groups']
    # The producer owns the evidence/cells/QA/ROOT validation. Reuse that
    # derivation and compare complete results; never synthesize success from
    # the sidecar's own mutable fit coefficients, points or status.
    validated = authenticated_domain_evidence(inputs, [group['run'] for group in groups])
    if any(payload.get(name) != expected for name, expected in validated.items()):
        raise ValueError('domain fit or provenance metadata conflicts with authenticated evidence/cells')
    canonical = ROOT.TFile.Open(str(path),'READ')
    if not canonical or canonical.IsZombie():
        raise ValueError('cannot open optional domain flux inputs')
    additions = {}
    rejected = {}
    state_audit = {}
    try:
        all_keys = list(canonical.GetListOfKeys())
        for group in groups:
            run = group['run']
            horizontal, hstate = _histogram_state([key for key in all_keys if key.GetName() == f'run{run}_POL2'])
            if horizontal is None:
                raise ValueError('missing, duplicate or defective canonical POL2 state')
            brem, bstate = _histogram_state([key for key in all_keys if key.GetName() == f'run{run}_BREM'])
            state_audit[str(run)] = dict(POL1='domain_measured',POL2=hstate,BREM=bstate,
                brem_bins=[] if brem is None else [dict(strip=i,raw_content=float(brem.GetBinContent(i)),
                raw_error=float(brem.GetBinError(i)),status=_brem_value(brem.GetBinContent(i))[1]) for i in range(1,129)])
            for row in group['bins']:
                strip = row['strip']
                if run not in selected_runs or group['target'] != target or group['beam_type'] != beam_type:
                    continue
                reason = None
                if not row['admissible']:
                    reason = ','.join(row['reasons'])
                else:
                    ev = row['axis']['center_gev']
                    eh = float(horizontal.GetXaxis().GetBinCenter(strip))
                    energy = .5 * (ev + eh)
                    fv, fh = row['raw_content'], float(horizontal.GetBinContent(strip))
                    if not all(math.isfinite(value) and value > 0. for value in (fv,fh)):
                        reason = 'nonpositive_or_nonfinite_raw'
                    elif not energy_range[0] <= energy <= energy_range[1]:
                        reason = 'outside_pair_energy_range'
                    else:
                        try:
                            pv, ph = map(profile.polarization,(ev,eh))
                            if not all(math.isfinite(value) and 0. <= value <= 1. for value in (pv,ph)):
                                raise ValueError('invalid polarization')
                        except ValueError:
                            reason = 'outside_polarization_domain'
                if reason:
                    rejected.setdefault(str(run),{})[str(strip)] = reason
                    continue
                fb, bs = (None,bstate['status']) if brem is None else _brem_value(brem.GetBinContent(strip))
                additions[(run,strip)] = FluxExposure(run_number=run,xstrip=strip,energy_gev=energy,
                    flux_vertical=fv,flux_horizontal=fh,flux_brem=fb,brem_status=bs,
                    polarization_vertical=pv,polarization_horizontal=ph)
    finally:
        canonical.Close()
    # Keep baseline routine and each baseline object untouched.
    exposures = load_exposures(
        path,manifest_path=manifest_path,run_numbers=selected_runs,target=target,beam_type=beam_type,
        energy_range=energy_range,polarization_model=profile.polarization,run_quality=quality,audit=audit,allow_empty=True)
    if exposures.keys() & additions.keys():
        raise ValueError('domain cannot overwrite a baseline exposure')
    exposures.update(additions)
    authenticate(pinned)
    authenticate(inputs)
    authenticate(code)
    verify_h80(payload['h80'])
    if audit is not None:
        audit['_domain_calibration'] = dict(sidecar_sha256=sidecar_sha256,reconstruction_sha256=reconstruction_sha256,
            production_adopted=False,run_universe=sorted(universe),counts_by_run_state=cutflow,
            selected_runs=sorted(selected_runs),added_keys=[list(key) for key in sorted(additions)],
            rejected_bins=rejected,states=state_audit,input_sha256={k:v['sha256'] for k,v in inputs.items()},
            code_sha256={k:v['sha256'] for k,v in code.items()})
    if not exposures and not allow_empty:
        raise ValueError('no complete domain or canonical exposures in energy range')
    return exposures
