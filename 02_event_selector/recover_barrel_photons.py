"""Optional UV eta pi0 fourth-photon hypothesis from measured h70 and h80.

Run per raw file against its ordinary preanalysis (including a merged period).
The separate output table retains the raw association and h70 photon slot order.
"""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path

import awkward as ak
import numpy as np
import uproot

from graal_common.io.filesystem import atomic_output_directory
from graal_common.physics.beam_profiles import UV_PROFILE

MP = .9382720813
KINDS = (13, 14, 17)
BEAM = 'beam/fCoordinates/fCoordinates.fT'
PROTON = [f'protons/protons.fCoordinates.f{a}' for a in 'XYZT']
GAMMA = [f'gammas/gammas.fCoordinates.f{a}' for a in 'XYZT']
COORD = ('px', 'py', 'pz', 'e')
CUTS = dict(beam_min_GeV=UV_PROFILE.energy_range_gev[0], beam_max_GeV=UV_PROFILE.energy_range_gev[1],
            forward_theta_max_deg=25.,
            closure_max_GeV=.100, angle_max_deg=15., delta_energy_max_GeV=.100,
            recoil_window_GeV=.060, pion_mass_GeV=.13498, pion_window_GeV=.025,
            eta_mass_GeV=.54786, eta_window_GeV=.060)
FIELDS = ['source_file', 'run', 'entry', 'event', 'kind', 'probe', 'probe_pid', 'nstrip',
          'polarization', 'tagger_strip', 'bgo_index', 'barrel_index', 'cylinder_index',
          'barrel_channel', 'barrel_problem_index', 'dedx', 'track_theta', 'track_phi',
          'beam', 'pred_e', 'pred_theta', 'pred_phi', 'obs_e', 'obs_theta', 'obs_phi',
          'angle', 'de', 'closure', 'pass_closure', 'match', 'recoil_mass', 'pass_recoil',
          'eta_mass_window', 'two_pi0_window', 'recoil', 'eta', 'pi2', 'both', 'eta_only']
FIELDS += [f'{obj}_{c}' for obj in ('beam', 'p', 'q', 'g0', 'g1', 'g2', 'g3') for c in COORD]


def direction(theta, phi):
    t, p = np.deg2rad(theta), np.deg2rad(phi)
    return np.stack([np.sin(t)*np.cos(p), np.sin(t)*np.sin(p), np.cos(t)], axis=-1)


def invariant_mass(vec):
    m2 = vec[3]**2 - vec[:3] @ vec[:3]
    return np.sign(m2) * np.sqrt(abs(m2))


def forward_tag(pre, kind, track_dir, energy):
    """Identify the last (forward) proton and attribute any other PID to the probe."""
    if len(pre['fcharged_theta']) != 1 or len(pre[PROTON[0]]) == 0:
        return None
    theta, phi = np.rad2deg([pre['fcharged_theta'][0], pre['fcharged_phi'][0]])
    beta = pre['fcharged_beta'][0]
    if not (0 < beta < 1 and 0 <= theta < CUTS['forward_theta_max_deg']):
        return None
    proton = np.array([pre[key] for key in PROTON]).T
    forward_dir = direction(theta, phi)
    total = MP / np.sqrt(1 - beta**2)
    if not np.allclose(proton[-1], np.r_[total*beta*forward_dir, total], rtol=2e-7, atol=2e-8):
        return None
    pid = 'none'
    if len(proton) > 1:
        central_total = MP + energy
        expected = np.r_[np.sqrt(central_total**2 - MP**2)*track_dir, central_total]
        if kind == 17 or len(proton) != 2 or not np.allclose(proton[0], expected, rtol=1e-7, atol=1e-7):
            return None
        pid = 'p'
    if pre['pions_theta']:
        if kind == 17 or len(pre['pions_theta']) != 1:
            return None
        pion_dir = direction(pre['pions_theta'][0], pre['pions_phi'][0])
        if not np.allclose(pion_dir, track_dir, rtol=0, atol=1e-9):
            return None
        if np.allclose(track_dir, forward_dir, rtol=0, atol=1e-7):
            return None
        pid = 'p+pi' if pid == 'p' else 'pi'
    return proton[-1], pid


def mass_windows(photons):
    eta = two_pi0 = False
    for a, b, c, d in ((0,1,2,3), (0,2,1,3), (0,3,1,2)):
        masses = np.array([invariant_mass(photons[a] + photons[b]),
                           invariant_mass(photons[c] + photons[d])])
        pion = abs(masses - CUTS['pion_mass_GeV']) < CUTS['pion_window_GeV']
        heavy = abs(masses - CUTS['eta_mass_GeV']) < CUTS['eta_window_GeV']
        eta |= bool((pion & heavy[::-1]).any())
        two_pi0 |= bool(pion.all())
    return eta, two_pi0


def candidate(raw, pre, entry, source):
    kinds = np.asarray(raw['Itipo_track'])
    known = np.flatnonzero(kinds == 11)
    candidates = np.flatnonzero(np.isin(kinds, KINDS))
    if len(known) != 3 or len(candidates) != 1 or raw['Ncstrip'] < 1:
        return None
    probe = int(candidates[0])
    kind = int(kinds[probe])
    beam = raw['Eg_tag_strip'][0]
    if beam != pre[BEAM] or raw['Idrun'] != pre['RunNumber']:
        raise ValueError(f'h70 and h80 disagree on run or beam at raw entry {entry}')
    if not CUTS['beam_min_GeV'] <= beam <= CUTS['beam_max_GeV']:
        return None
    energy = raw['Eclusc_track'][probe]
    if not np.isfinite(energy) or energy <= 0:
        return None
    theta, phi = raw['Thet_bgo_track'][probe], raw['Phi_bgo_track'][probe]
    if not (0 < theta < 180 and np.isfinite(phi)):
        raise ValueError(f'invalid corrected BGO direction at raw entry {entry}, slot {probe}')
    track_dir = direction(raw['Thet_centr_track'][probe], raw['Phi_centr_track'][probe])
    tag = forward_tag(pre, kind, track_dir, energy)
    if tag is None:
        return None
    proton, pid = tag
    three = np.array([pre[key] for key in GAMMA]).T
    ge = np.asarray(raw['Eclusc_track'])[known]
    dirs = direction(np.asarray(raw['Thet_centr_track'])[known], np.asarray(raw['Phi_centr_track'])[known])
    if three.shape != (3,4) or not np.allclose(three, np.column_stack([dirs*ge[:, None], ge]), rtol=1e-7, atol=1e-8):
        raise ValueError(f'h80 photons disagree with the three raw type-11 slots at entry {entry}')
    beam4 = np.array([0., 0., beam, beam])
    initial = beam4 + [0., 0., 0., MP]
    missing = initial - proton - three.sum(axis=0)
    momentum = np.linalg.norm(missing[:3])
    if not (np.isfinite(momentum) and missing[3] > 0 and momentum > 0):
        return None
    measured = direction(theta, phi)
    prediction = missing[:3] / momentum
    angle = np.rad2deg(np.arccos(np.clip(prediction @ measured, -1., 1.)))
    de = energy - missing[3]
    closure = missing[3] - momentum
    pass_closure = abs(closure) < CUTS['closure_max_GeV']
    match = pass_closure and angle < CUTS['angle_max_deg'] and abs(de) < CUTS['delta_energy_max_GeV']
    photons = np.insert(three, np.count_nonzero(known < probe), np.r_[energy*measured, energy], axis=0)
    recoil_mass = invariant_mass(initial - photons.sum(axis=0))
    pass_recoil = abs(recoil_mass - MP) < CUTS['recoil_window_GeV']
    eta_mass, two_mass = mass_windows(photons)
    recoil = match and pass_recoil
    eta, pi2 = recoil and eta_mass, recoil and two_mass
    links = raw['Iass_3'][probe] if 'Iass_3' in raw else (None, None, None)
    def optional_track(name):
        return raw[name][probe] if name in raw else None
    row = dict(polarization=pre.get('Polarization'), tagger_strip=pre.get('Xstrip'),
               bgo_index=links[0], barrel_index=links[1], cylinder_index=links[2],
               barrel_channel=optional_track('I_bar_track'), barrel_problem_index=optional_track('Ind_bar_track'),
               dedx=optional_track('Dedx_track'), track_theta=raw['Thet_centr_track'][probe],
               track_phi=raw['Phi_centr_track'][probe], source_file=source, run=raw['Idrun'], entry=entry, event=raw.get('Idevt'),
               kind=kind, probe=probe, probe_pid=pid, nstrip=raw['Ncstrip'], beam=beam,
               pred_e=missing[3], pred_theta=np.rad2deg(np.arctan2(np.hypot(*prediction[:2]), prediction[2])),
               pred_phi=np.rad2deg(np.arctan2(prediction[1], prediction[0])) % 360,
               obs_e=energy, obs_theta=theta, obs_phi=phi, angle=angle, de=de, closure=closure,
               pass_closure=pass_closure, match=match, recoil_mass=recoil_mass, pass_recoil=pass_recoil,
               eta_mass_window=eta_mass, two_pi0_window=two_mass, recoil=recoil, eta=eta, pi2=pi2,
               both=eta and pi2, eta_only=eta and not pi2)
    for name, vec in zip(('beam','p','q','g0','g1','g2','g3'), (beam4,proton,missing,*photons)):
        row.update({f'{name}_{c}': v for c, v in zip(COORD, vec)})
    return row


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def source_range(meta, digest):
    matches = []
    offset = 0
    for record in meta['counts']:
        if record['source_sha256'] == digest:
            matches.append((record, offset))
        offset += record['written']
    if len(matches) != 1:
        raise ValueError(f'expected one h80 source with raw SHA-256 {digest}, found {len(matches)}')
    return matches[0]


def extract(raw, pre, source, offset):
    raw_keys = ['Idrun', 'Ncstrip', 'Eg_tag_strip', 'Itipo_track', 'Eclusc_track', 'Thet_centr_track',
                'Phi_centr_track', 'Thet_bgo_track', 'Phi_bgo_track']
    missing = set(raw_keys) - set(raw.keys())
    if missing:
        raise ValueError(f'h70 missing measured branches {sorted(missing)}; re-export the h70 with BGO track directions')
    raw_keys += [key for key in ('Idevt','Iass_3','I_bar_track','Ind_bar_track','Dedx_track') if key in raw]
    cols = ['RawSourceFile', 'RawSourceEntry', 'RunNumber', 'Polarization', 'Xstrip', BEAM, 'fcharged_theta', 'fcharged_phi',
            'fcharged_beta', 'pions_theta', 'pions_phi', *PROTON, *GAMMA]
    pos = 0
    written = 0
    rows = []
    count = Counter()
    for batch in raw.iterate(raw_keys, step_size=15000):
        tagged = ak.to_numpy(batch.Ncstrip > 0)
        entries = pos + np.flatnonzero(tagged)
        h = pre.arrays(cols, entry_start=offset+written, entry_stop=offset+written+len(entries))
        if not np.array_equal(entries, ak.to_numpy(h.RawSourceEntry)) or not ak.all(h.RawSourceFile == source):
            raise ValueError('raw entries or source paths disagree with the h80 provenance')
        types = batch.Itipo_track
        unique = ak.sum((types == 13) | (types == 14) | (types == 17), axis=1) == 1
        topology = (ak.sum(types == 11, axis=1) == 3) & unique
        selected = topology[tagged] & (ak.num(h.fcharged_theta) == 1) & (ak.num(h[PROTON[0]]) > 0)
        count['topology'] += int(ak.sum(topology))
        count['tagged_topology'] += int(ak.sum(topology[tagged]))
        for entry, rawrow, prerow in zip(entries[ak.to_numpy(selected)], ak.to_list(batch[tagged][selected]), ak.to_list(h[selected])):
            row = candidate(rawrow, prerow, int(entry), source)
            if row is not None:
                rows.append(row)
        written += len(h)
        pos += len(batch)
    return rows, count, written


def add_scores(rows, model_dir):
    from reconstruction.barrel_photon_selection import score_hypotheses

    matched = [r for r in rows if r['match']]
    def vectors(name):
        return np.array([[r[f'{name}_{c}'] for c in COORD] for r in matched], dtype=float).reshape(-1,4)
    photons = np.stack([vectors(f'g{i}') for i in range(4)], axis=1)
    columns, metadata = score_hypotheses(photons, vectors('p'), vectors('beam'), Path(model_dir))
    if set(columns) != {'stage1_score', 'pass_chi2', 'pass_bdt'} or any(len(v) != len(matched) for v in columns.values()):
        raise ValueError('inconsistent optional model output columns')
    for row in rows:
        row.update(stage1_score=None, pass_chi2=False, pass_bdt=False)
    for name, values in columns.items():
        for row, value in zip(matched, values):
            row[name] = value
    return metadata


def run(raw: Path, h80: Path, output_dir: Path, *, model_dir: Path | None = None):
    raw, h80, output_dir = Path(raw).resolve(), Path(h80).resolve(), Path(output_dir)
    digest = sha256(raw)
    with uproot.open(raw) as f, uproot.open(h80) as h:
        info = json.loads(h['preanalysis_provenance'].member('fTitle'))
        period = info['acquisition']
        if '_uv' not in period or info['tagger_policy'] != 'discard_zero':
            raise ValueError(f'expected UV preanalysis with discard_zero tagger policy, found {period}')
        record, offset = source_range(info, digest)
        rows, counts, written = extract(f['h70'], h['h80'], record['source'], offset)
        if written != record['written'] or f['h70'].num_entries != record['input']:
            raise ValueError('event counts disagree with h80 provenance')
    fields = FIELDS.copy()
    model = None
    if model_dir is not None:
        model = add_scores(rows, model_dir)
        fields += ['stage1_score', 'pass_chi2', 'pass_bdt']
    summary = {}
    for kind in KINDS:
        group = [r for r in rows if r['kind'] == kind]
        summary[str(kind)] = dict(positive=len(group), **{
            k:sum(bool(r[k]) for r in group) for k in ['pass_closure','match','recoil','eta','pi2','both','eta_only']
        })
        if model_dir is not None:
            summary[str(kind)].update({k:sum(bool(r[k]) for r in group) for k in ['pass_chi2','pass_bdt']})
    manifest = dict(schema=1, category='uv_eta_pi0_barrel_fourth_photon', period=period,
                    selector_sha256=sha256(Path(__file__)), raw=dict(path=str(raw), sha256=digest),
                    h80=dict(path=str(h80), sha256=sha256(h80), record=record,
                             preanalysis_source_sha256=info['source_sha256'],
                             forward_pid=info['forward_pid_policy'], central_pid=info['central_pid_policy']),
                    cuts=CUTS, proton_mass_GeV=MP, direction='Thet_bgo_track/Phi_bgo_track',
                    photon_order='original h70 association slot, restricted to three 11 and the single probe',
                    row_identity='source_file and zero-based entry; event is DAQ Idevt when available',
                    units=dict(four_vectors='GeV, ordered px py pz E', angles='degrees',
                               dedx='native h70 Dedx_track (MeV)', association_indices='native Iass_3, one-based; zero is unassociated'),
                    cutflow=dict(input=record['input'], tagger=written, **counts), by_type=summary)
    if model_dir is not None:
        manifest['model'] = model
    with atomic_output_directory(output_dir, overwrite=False) as staging:
        with gzip.open(staging/'probes.csv.gz', 'wt', newline='') as stream:
            writer = csv.DictWriter(stream, fields)
            writer.writeheader()
            writer.writerows(rows)
        (staging/'manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False)+'\n')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw', type=Path, required=True, help='one measured or simulated UV h70 raw file')
    parser.add_argument('--h80', type=Path, required=True, help='ordinary UV preanalysis containing this raw source')
    parser.add_argument('--output-dir', type=Path, required=True, help='new directory for this experimental category')
    parser.add_argument('--model-dir', type=Path, help='optional stage-1 model bundle for matched hypotheses')
    args = parser.parse_args()
    manifest = run(args.raw, args.h80, args.output_dir, model_dir=args.model_dir)
    print(json.dumps(manifest['by_type'], sort_keys=True))


if __name__ == '__main__':
    main()
