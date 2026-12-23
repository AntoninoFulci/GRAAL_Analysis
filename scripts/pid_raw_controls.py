"""Offline, run-separated h70 controls. Kinematic tags are hypotheses, never truth.

Run with python -m scripts.pid_raw_controls. No production PID is changed.
All indices in persisted rows are original entry and zero-based detector slot.
Reference decisions are recorded separately and never used to assign tags.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import time

import awkward as ak
import numpy as np
import uproot

from graal_common.io.filesystem import atomic_output_directory, sha256_file
from graal_common.physics.channels import M_DEUTERON, M_NEUTRON, M_PI0, M_PROTON
from scripts.build_pid_weak_dataset import GAP_MIN_GEV, RESIDUAL_MAX_GEV, q
from scripts.pid_raw_reference import reference_masks, SPECIES

ROOT = Path(__file__).resolve().parents[1]
SUPPORT = ROOT / 'config/support'
FEATURES = {
    'central': ('energy', 'dedx', 'tof', 'Eclus', 'Mclus', 'Emax', 'Sx1', 'Sy1', 'Sx2', 'Sy2', 'Ebar'),
    'forward': ('dedx', 'tof', 'wall_t1', 'wall_a1', 'wall_t2', 'wall_a2', 'wall_missing'),
    'neutral': ('dedx', 'tof'),
}
FIELDS = {
    'Nass_3': 'Itipo_track Iass_3 I_bar_track Thet_centr_track Phi_centr_track Eclusc_track Dedx_track T_bar_track',
    'Nbar': 'Ibar Ebar', 'Nbclus': 'Eclus Mclus Emax Sx1 Sy1 Sx2 Sy2',
    'Nparf': 'Index_trf Theta_trf Phi_trf Tof_trf De_trf',
    'N_traf': 'Ind_traf Iass_trf', 'M_wal': 'Wal_par Iass_track', 'Ncstrip': 'Eg_tag_strip',
}
BRANCHES = ['Idrun', 'Idevt', 'Nshow', 'Nppln2', 'Nb_traces_cyl', *FIELDS,
            *(k for names in FIELDS.values() for k in names.split())]


def flatten(arrays):
    """Check all per-event shapes before translating references into flat indices."""
    data = {}
    for key in ('Idrun', 'Idevt', 'Nshow', 'Nppln2', 'Nb_traces_cyl', *FIELDS):
        values = ak.to_numpy(arrays[key])
        if values.dtype.kind not in 'iu' or values.shape != (len(arrays['Idrun']),):
            raise ValueError(f'bad integer branch {key}')
        values = values.astype(np.int64)
        data[key] = values
        if key in ('Idrun', 'Idevt'):
            continue
        limit = 128 if key == 'Ncstrip' else q.DOMAIN_SCHEMA[key][0]
        if np.any((values < 0) | (values > limit)):
            raise ValueError(f'bad count {key}')
        for name in FIELDS.get(key, '').split():
            if not np.array_equal(ak.to_numpy(ak.num(arrays[name])), values):
                raise ValueError(f'wrong length {name}')
            data[name] = ak.to_numpy(ak.flatten(arrays[name]))
            width = q.DOMAIN_SCHEMA.get(key, (0, {}))[1].get(name, 1)
            expected = (values.sum(),) if width == 1 else (values.sum(), width)
            integer = name in ('Itipo_track', 'Iass_3', 'I_bar_track', 'Ibar', 'Mclus',
                               'Index_trf', 'Ind_traf', 'Iass_trf', 'Iass_track')
            if data[name].shape != expected or (integer and data[name].dtype.kind not in 'iu'):
                raise ValueError(f'bad branch {name}')
    return data


def offsets(count):
    return count.cumsum(dtype=np.int64) - count


def slots(count):
    events = np.repeat(np.arange(len(count)), count)
    return events, np.arange(len(events)) - offsets(count)[events]


def lookup(count, events, one_based):
    """Reject missing and out-of-event references. Never alias slot zero."""
    good = (one_based > 0) & (one_based <= count[events])
    return offsets(count)[events[good]] + one_based[good].astype(np.int64) - 1, good


def shared(events, refs):
    duplicate = np.zeros(len(events), bool)
    for col in refs:
        positive = col > 0
        # Pair each component with the original entry, independent of row ordering.
        _, i, counts = np.unique(events[positive] * 65536 + col[positive],
                                 return_inverse=True, return_counts=True)
        duplicate[positive] |= counts[i] > 1
    return duplicate


def tracks(a):
    """Return one aligned table per detector, with explicit invalid associations."""
    e, slot = slots(a['Nass_3'])
    typ = a['Itipo_track']
    b, bar, cyl = a['Iass_3'].T
    bgo, has_bgo = lookup(a['Nbclus'], e, b)
    barrel, has_bar = lookup(a['Nbar'], e, bar)
    physical = np.zeros(len(e), dtype=int)
    physical[has_bar] = a['Ibar'][barrel]
    valid = (has_bgo & (physical == a['I_bar_track']) & (physical <= 32)
             & (cyl >= 0) & (cyl <= a['Nb_traces_cyl'][e])
             & ~shared(e, (b, bar, cyl, physical)))
    charged = np.isin(typ, (13, 14))
    valid &= ((charged & has_bar & (physical > 0) & ((typ == 14) == (cyl > 0)))
              | ((typ == 11) & (bar == 0) & (cyl == 0)))
    c = dict(e=e, slot=slot, code=typ, valid=valid, charged=charged,
             theta=a['Thet_centr_track'], phi=a['Phi_centr_track'],
             energy=a['Eclusc_track'], dedx=a['Dedx_track'], tof=a['T_bar_track'])
    for name in FEATURES['central'][3:]:
        c[name] = np.full(len(e), np.nan, np.float32)
        if name == 'Ebar':
            c[name][has_bar] = a[name][barrel]
        else:
            c[name][has_bgo] = a[name][bgo]

    e, slot = slots(a['Nparf'])
    ids, good = lookup(a['N_traf'], e, a['Index_trf'])
    code = np.full(len(e), -1, dtype=int)
    code[good] = a['Iass_trf'][ids]
    refs = np.zeros((len(e), 3), dtype=int)
    refs[good] = a['Ind_traf'][ids]
    pc, ow, rw = refs.T
    wall, has_wall = lookup(a['M_wal'], e, ow)
    valid = (good & (pc <= a['Nppln2'][e]) & (rw >= 0) & (rw <= a['Nshow'][e])
             & ~shared(e, (a['Index_trf'], pc, ow, rw)))
    charged = np.isin(code, (6, 7))
    valid &= ((charged & has_wall & (pc > 0) & ((code == 7) == (rw > 0)))
              | ((code == 1) & (rw > 0) & (pc == 0) & (ow == 0)))
    f = dict(e=e, slot=slot, code=code, valid=valid, charged=charged,
             theta=a['Theta_trf'], phi=a['Phi_trf'], dedx=a['De_trf'], tof=a['Tof_trf'])
    for col, name in enumerate(FEATURES['forward'][2:6], 2):
        f[name] = np.full(len(e), np.nan, np.float32)
        f[name][has_wall] = a['Wal_par'][wall, col]
    missing = np.zeros(len(e), bool)
    missing[has_wall] = a['Iass_track'][wall] == 10
    f['wall_missing'] = missing
    f['wall_t2'][missing] = f['wall_a2'][missing] = 0.
    return c, f


def angles(track):
    return np.deg2rad(np.column_stack((track['theta'], track['phi'])).astype(float))


def ordered(events, mask):
    selected = np.flatnonzero(mask)
    return selected[np.argsort(events[selected], kind='stable')]


def two_body(eg, charged, neutral):
    """Angular closure for gamma p -> pi+ n without either track's PID signals."""
    s, t = charged[:, 0], neutral[:, 0]
    denom = np.sin(s + t)
    pc = eg * np.sin(t) / np.where(denom > 0, denom, np.nan)
    pn = eg * np.sin(s) / np.where(denom > 0, denom, np.nan)
    residual = np.hypot(pc, q.MPI) + np.hypot(pn, M_NEUTRON) - eg - M_PROTON
    coplanar = np.cos(charged[:, 1] - neutral[:, 1]) < -np.cos(np.deg2rad(6))
    return (pc > 0) & (pn > 0) & coplanar & (np.abs(residual) < .035)


def recoil(eg, photon1, photon2, direction, target):
    """Two central photons and one charged recoil. Compare both recoil masses on D."""
    p1, p2 = photon1, photon2
    p = -(p1 + p2)
    p[:, 2] += eg
    norm = np.linalg.norm(p, axis=1)
    aligned = np.sum(p * direction, axis=1) > norm * np.cos(np.deg2rad(6))
    energy = np.linalg.norm(p1, axis=1) + np.linalg.norm(p2, axis=1)
    mass2 = energy**2 - np.sum((p1 + p2)**2, axis=1)
    base = aligned & (np.abs(np.sqrt(np.maximum(0, mass2)) - M_PI0) < .020)
    rp = np.abs(eg - energy + M_PROTON - np.hypot(norm, M_PROTON))
    rd = np.abs(eg - energy + M_DEUTERON - np.hypot(norm, M_DEUTERON))
    if target == 'P':
        return base & (rp < .04), np.zeros(len(eg), bool)
    return base & (rp < .035) & (rd > .08), base & (rd < .035) & (rp > .08)


def three_roles(eg, direction, target):
    """Compare one baryon and two pions, with a stationary-nucleon proxy on D."""
    coords = np.column_stack((eg, direction.reshape(len(eg), 6)))
    sol = q._replay_batch('three_charged', coords)
    residuals = sol['assignment_signed_gev']
    if target == 'D':
        p = sol['momenta_gev']
        shift = (np.hypot(p, M_DEUTERON) - M_DEUTERON) - (np.hypot(p, q.MP) - q.MP)
        residuals = np.hstack((residuals, residuals + shift))
    rank = np.sort(np.abs(residuals), axis=1)
    best = np.argmin(np.abs(residuals), axis=1)
    keep = (sol['positive'] & (rank[:, 0] < RESIDUAL_MAX_GEV)
            & (rank[:, 1] - rank[:, 0] > GAP_MIN_GEV))
    roles = np.full((len(eg), 3), '', dtype='U12')
    roles[keep] = 'three_pi'
    roles[keep, best[keep] % 3] = np.where(best[keep] < 3, 'three_p', 'three_d')
    return roles


def controls(a, c, f, target):
    """Exclusive among admitted central 11/13/14 and forward 1/6/7 slots only."""
    n = len(a['Idrun'])
    nc = len(c['e'])
    e = np.r_[c['e'], f['e']]
    direction = np.vstack((angles(c), angles(f)))
    charged = np.r_[c['charged'], f['charged']]
    gamma = np.r_[c['code'] == 11, np.zeros(len(f['e']), bool)]
    neutral = np.r_[np.zeros(nc, bool), f['code'] == 1]
    good = (np.r_[c['valid'], f['valid']] & np.isfinite(direction).all(axis=1)
            & (direction[:, 0] > 0) & (direction[:, 0] < np.pi)
            & (direction[:, 1] >= 0) & (direction[:, 1] <= 2 * np.pi))
    beam = np.full(n, np.nan)
    single = a['Ncstrip'] == 1
    beam[single] = a['Eg_tag_strip'][offsets(a['Ncstrip'])[single]]
    clean = np.isfinite(beam) & (beam > 0) & (a['Idevt'] >= 0)
    clean[e[(charged | gamma | neutral | (np.arange(len(e)) >= nc)) & ~good]] = False
    count = lambda m: np.bincount(e[m], minlength=n)
    cn, gn, nn = map(count, (charged, gamma, neutral))
    tags = np.full(len(e), '', dtype='U12')

    def group(ch, g, neu):
        choose = clean & (cn == ch) & (gn == g) & (nn == neu)
        rows = [ordered(e, choose[e] & mask).reshape(choose.sum(), size)
                for mask, size in ((charged, ch), (gamma, g), (neutral, neu))]
        return beam[choose], *rows

    eg, idx, _, _ = group(3, 0, 0)
    if len(eg):
        tags[idx] = three_roles(eg, direction[idx], target)

    if target == 'P':
        eg, ch, _, fn = group(1, 0, 1)
        accept = two_body(eg, direction[ch[:, 0]], direction[fn[:, 0]])
        tags[fn[accept, 0]] = 'npi_n'
        tags[ch[accept, 0]] = 'npi_pi'

        # gamma p -> p pi0 with one central and one forward photon.
        # Solve from the three directions. The forward TOF and energy are hidden.
        eg, ch, cg, fn = group(1, 1, 1)
        if len(eg):
            idx = np.hstack((ch, cg, fn))
            sol = q._replay_batch('three_charged', np.column_stack((eg, direction[idx].reshape(-1, 6))))
            pp, k1, k2 = sol['momenta_gev'].T
            u = q._units_from_radians(direction[idx])
            mass2 = 2 * k1 * k2 * (1 - np.sum(u[:, 1] * u[:, 2], axis=1))
            accept = (sol['positive'] & (c['energy'][cg[:, 0]] > 0)
                      & (np.abs(np.hypot(pp, M_PROTON) + k1 + k2 - eg - M_PROTON) < .055)
                      & (np.abs(np.sqrt(np.maximum(0, mass2)) - M_PI0) < .025)
                      & (np.abs(k1 - c['energy'][cg[:, 0]]) < .06))
            tags[fn[accept, 0]] = 'pi0_gamma'

    eg, ch, cg, _ = group(1, 2, 0)
    photons = q._units_from_radians(direction[cg]) * c['energy'][cg, None]
    p, d = recoil(eg, photons[:, 0], photons[:, 1],
                  q._units_from_radians(direction[ch[:, 0]]), target)
    positive = (c['energy'][cg] > 0).all(axis=1)
    tags[ch[p & positive, 0]] = 'gg_p'
    tags[ch[d & positive, 0]] = 'gg_d'
    return tags[:nc], tags[nc:]


def extract_chunk(a, period, run, target, first, counts, *, inclusive=False):
    if not np.all(a['Idrun'] == run):
        raise ValueError('embedded run mismatch')
    c, f = tracks(a)
    tc, tf = controls(a, c, f, target)
    out = {}
    for name, t, tags, mask in (
        ('central', c, tc, c['charged']), ('forward', f, tf, f['charged']),
        ('neutral', f, tf, f['code'] == 1),
    ):
        features = FEATURES[name]
        meas = np.column_stack([t[k] for k in features])
        tagged = a['Ncstrip'][t['e']] > 0
        accepted = mask & t['valid'] & tagged & np.isfinite(meas).all(axis=1)
        accepted &= (t['dedx'] > 0) & (t['tof'] > 0)
        if name == 'central':
            accepted &= (t['energy'] > 0) & (t['Mclus'] > 0)
        counts[f'{name}_initial'] += int(mask.sum())
        counts[f'{name}_tagged'] += int((mask & tagged).sum())
        counts[f'{name}_usable'] += int(accepted.sum())
        # Preserve a deterministic inclusive slice independent of the control labels.
        sample = ((t['e'] + first) % 100 == 0)
        rows = accepted if inclusive else accepted & ((tags != '') | sample)
        ref = reference_masks(period, 'central' if name == 'central' else 'forward', run,
                              t['code'][rows], dedx=t['dedx'][rows], tof=t['tof'][rows],
                              energy=t['energy'][rows] if name == 'central' else None)
        out[name] = dict(entry=t['e'][rows] + first, slot=t['slot'][rows], code=t['code'][rows],
                         tag=tags[rows], sample=sample[rows], X=meas[rows].astype(np.float32),
                         **{s: ref[s] for s in SPECIES})
    counts['forward_other_codes'] += int((~f['charged'] & (f['code'] != 1)).sum())
    counts['central_other_codes'] += int((~c['charged'] & (c['code'] != 11)).sum())
    counts['wall_missing'] += int(f['wall_missing'].sum())
    return out


def extract(path, destination, stop=None, *, inclusive=False):
    catalog = list(csv.DictReader((SUPPORT / 'run_manifest.csv').read_text().splitlines()))
    hits = [r for r in catalog if r['source_file'] == '/'.join(path.parts[-2:])]
    if len(hits) != 1:
        raise ValueError('expected a unique period/run in run_manifest')
    record = hits[0]
    period, run, target = record['source_period'], int(record['run_number']), record['target']
    excluded = json.loads((SUPPORT / 'run_quality_exclusions.json').read_text())['excluded_runs']
    if (run in {r['run'] for r in excluded} or target not in ('P', 'D') or period == '2005_d1'
            or (stop is not None and stop < 1)):
        raise ValueError('excluded run, unsupported target/period or invalid entry count')
    started = time.monotonic()
    identity = sha256_file(path)
    counts, chunks = Counter(), []
    with uproot.open(path) as source:
        tree = source['h70']
        entries = tree.num_entries
        first = 0
        for arrays in tree.iterate(BRANCHES, step_size=50000, entry_stop=stop, library='ak', how=dict):
            a = flatten(arrays)
            chunks.append(extract_chunk(a, period, run, target, first, counts, inclusive=inclusive))
            first += len(a['Idrun'])
    if first != min(entries, stop or entries) or not first or sha256_file(path) != identity:
        raise ValueError('empty, changed or incomplete input')
    with atomic_output_directory(destination, overwrite=False) as stage:
        tags, hashes = {}, {}
        for name in FEATURES:
            data = {k: np.concatenate([chunk[name][k] for chunk in chunks]) for k in chunks[0][name]}
            tags[name] = dict(Counter(data['tag'].tolist()))
            product = stage / f'{name}.npz'
            np.savez_compressed(product, **data)
            hashes[name] = sha256_file(product)
        info = dict(period=period, run=run, target=target, sha256=identity, entries=entries,
                    processed=first, source=str(path), counts=counts, tags=tags, hashes=hashes,
                    features=FEATURES, seconds=round(time.monotonic() - started, 3),
                    interpretation='exploratory kinematic controls, no independent species truth')
        if inclusive:
            info['inclusive'] = True
        (stage / 'receipt.json').write_text(json.dumps(info, indent=2) + '\n')
    return info


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('destination', type=Path)
    p.add_argument('--stop', type=int)
    p.add_argument('--inclusive', action='store_true', help='retain every usable track')
    args = p.parse_args()
    print(json.dumps(extract(args.source, args.destination, args.stop, inclusive=args.inclusive)))
