"""Recover measured clusters through the immutable h85 → h70 → native chain.

No angular matching, photon-slot overrides, truth-derived features or event
filtering are allowed. The caller binds each source file's bytes explicitly.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np

NUMERIC_FIELDS = ('multiplicity', 'problem_index', 'flag', 'status', 'raw_energy_GeV',
                  'maximum_energy_GeV', 'corrected_energy_GeV', 'theta_deg', 'phi_deg',
                  'corrected_theta_deg', 'corrected_phi_deg', 'sx1', 'sy1', 'sx2', 'sy2')
MASK_FIELDS = ('available', 'old_shape_available', 'new_shape_available')
SOURCE_ROLES = ('observed', 'h70', 'h70_ledger', 'h70_provenance', 'beam_ledger', 'central')


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _json(root, name):
    _require(name in root, f'missing ROOT provenance object {name}')
    return json.loads(str(root[name]))


def _table(root, name, fields):
    _require(name in root, f'missing native table {name}')
    _require(all(k in root[name] for k in fields), f'missing columns in {name}')
    table = root[name].arrays(list(fields), library='np', how=dict)
    for key, values in table.items():
        _require(values.ndim == 1, f'non-scalar native column {name}.{key}')
        if not key.endswith(('GeV','deg')) and key not in ('sx1','sy1','sx2','sy2'):
            _require(values.dtype.kind in 'iu', f'native integer column required: {name}.{key}')
    return table


def _index(table, fields, label):
    result = {}
    for row, values in enumerate(zip(*(table[k] for k in fields))):
        key = tuple(int(v) for v in values)
        _require(all(float(v) == int(v) for v in values), f'noninteger key in {label}')
        _require(key not in result, f'duplicate {label} key {key}')
        result[key] = row
    return result


def _group(table, fields):
    result = {}
    for row, values in enumerate(zip(*(table[k] for k in fields))):
        result.setdefault(tuple(int(v) for v in values), []).append(row)
    return result


def _native(path):
    """Validate actual native object, member and grid keys before any selection."""
    import uproot
    with uproot.open(path) as root:
        event = _table(root, 'central_events', ('run','event','source_entry','good_bgo','sp_bgo',
                                               'associations','bgo_measurements_available'))
        association = _table(root, 'central_associations', ('run','event','association_index','bgo',
                                                          'type','bgo_energy_GeV','theta_deg','phi_deg'))
        cluster = _table(root, 'central_bgo_clusters', ('run','event','kind','object_index',
                         'source_cluster','old_shape_available','new_shape_available',*NUMERIC_FIELDS))
        member = _table(root, 'central_ca_members', ('run','event','cluster_index','member_index',
                                                    'crystal_id','channel','digit_index'))
        grid = _table(root, 'central_bgo_grid', ('run','event','channel','digit_index','theta','phi',
                                                'adc','energy_GeV','problem'))
    ei = _index(event, ('run','event'), 'native event')
    _index(event, ('source_entry',), 'native source entry')
    ai = _index(association, ('run','event','association_index'), 'association')
    ci = _index(cluster, ('run','event','kind','object_index'), 'cluster')
    _index(cluster, ('run','event','source_cluster'), 'source cluster')
    _index(member, ('run','event','cluster_index','member_index'), 'member')
    _index(member, ('run','event','channel'), 'member channel')
    gi = _index(grid, ('run','event','digit_index'), 'grid digit')
    _index(grid, ('run','event','channel'), 'grid channel')
    ag = _group(association, ('run','event'))
    cg = _group(cluster, ('run','event','kind'))
    mg = _group(member, ('run','event','cluster_index'))
    for table in (association, cluster, member, grid):
        _require(all(k in ei for k in _group(table, ('run','event'))), 'native object has unknown event reference')
    for key, row in ei.items():
        indices = [int(association['association_index'][i]) for i in ag.get(key, [])]
        _require(sorted(indices) == list(range(int(event['associations'][row]))), 'noncontiguous native associations')
        for kind, field in ((0,'good_bgo'), (1,'sp_bgo')):
            indices = [int(cluster['object_index'][i]) for i in cg.get((*key,kind), [])]
            _require(sorted(indices) == list(range(int(event[field][row]))), 'cluster object count/reference mismatch')
    for i in range(len(grid['run'])):
        theta, phi = int(grid['theta'][i]), int(grid['phi'][i])
        _require(1 <= theta <= 15 and 1 <= phi <= 32 and
                 int(grid['channel'][i]) == 32*(theta-1)+phi, 'invalid native grid geometry/channel')
    for i in range(len(member['run'])):
        key = int(member['run'][i]), int(member['event'][i]), int(member['digit_index'][i])
        _require(key in gi and int(grid['channel'][gi[key]]) == int(member['channel'][i]),
                 'member has dangling/mismatched grid reference')
        g = gi[key]
        _require(int(member['crystal_id'][i]) == 100*int(grid['theta'][g])+int(grid['phi'][g]),
                 'member crystal identity disagrees with grid geometry')
    for key, rows in mg.items():
        _require(sorted(int(member['member_index'][i]) for i in rows) == list(range(len(rows))),
                 'noncontiguous member index')
    for key, row in ci.items():
        _require(key[2] in (0,1) and key[3] >= 0, 'invalid cluster object reference')
        source = int(cluster['source_cluster'][row])
        rows = mg.get((*key[:2],source-1), [])
        # The maintained GOOD producer clips the persisted multiplicity at50;
        # CA membership remains complete. SP multiplicity is not clipped.
        expected_multiplicity = min(len(rows),50) if key[2] == 0 else len(rows)
        _require(source > 0 and expected_multiplicity == int(cluster['multiplicity'][row]) and len(rows) > 0,
                 'cluster multiplicity/member mismatch')
        _require(event['bgo_measurements_available'][ei[key[:2]]] == 1,
                 'cluster present when native measurements unavailable')
        for mask, fields in (('old_shape_available', ('sx1','sy1')), ('new_shape_available', ('sx2','sy2'))):
            _require(cluster[mask][row] in (0,1), f'invalid {mask}')
            _require(not cluster[mask][row] or all(np.isfinite(cluster[f][row]) for f in fields),
                     'available cluster shape is nonfinite')
        _require(all(np.isfinite(cluster[f][row]) for f in NUMERIC_FIELDS if not f.startswith(('sx','sy'))),
                 'nonfinite native cluster measurement')
    for key, row in ai.items():
        bgo = int(association['bgo'][row]); ev = ei[key[:2]]
        good, special = int(event['good_bgo'][ev]), int(event['sp_bgo'][ev])
        _require(0 <= bgo <= good+special, 'association BGO reference out of range')
        if bgo:
            target = (*key[:2],0,bgo-1) if bgo <= good else (*key[:2],1,bgo-good-1)
            _require(target in ci, 'dangling association cluster reference')
    return dict(events=event, associations=association, clusters=cluster,
                event_index=ei, association_index=ai, cluster_index=ci,
                counts=dict(events=len(ei), associations=len(ai), clusters=len(ci),
                            members=len(member['run']), grid=len(gi)))


def audit_native_clusters(path):
    """Read-only integrity/count audit of one native measured-central product."""
    native = _native(path)
    c = native['clusters']
    return dict(native['counts'], old_shape_available=int(np.count_nonzero(c['old_shape_available'])),
                new_shape_available=int(np.count_nonzero(c['new_shape_available'])))


def _bound(record, base):
    _require(isinstance(record, dict) and set(record) == {'path','sha256'}, 'file requires path and SHA-256')
    path = Path(record['path'])
    path = (base/path).resolve() if not path.is_absolute() else path.resolve()
    digest = str(record['sha256'])
    _require(len(digest) == 64 and all(c in '0123456789abcdef' for c in digest), 'invalid SHA-256')
    _require(path.is_file() and _sha(path) == digest, f'input SHA-256 mismatch: {path}')
    return dict(path=str(path), sha256=digest)


def _proof_source(files):
    import uproot
    with uproot.open(files['beam_ledger']['path']) as root:
        beam = _table(root, 'beam_events', ('run','event','source_entry'))
        bm = _json(root, 'metadata')
    identity = bm.get('source_identity', {})
    digest = str(identity.get('source_sha256', ''))
    _require(len(digest) == 64 and all(c in '0123456789abcdef' for c in digest), 'invalid beam source hash identity')
    with uproot.open(files['h70_ledger']['path']) as root:
        ledger = _table(root, 'h70_events', ('run','event','source_entry','h70_entry'))
        config = _json(root, 'metadata')
    with uproot.open(files['h70_provenance']['path']) as root:
        proof = _json(root, 'metadata')
    inputs = {str(Path(k).resolve()):v for k,v in proof.get('input_sha256', {}).items()}
    _require(proof.get('configuration') == config and config.get('generation_provenance') == bm,
             'h70 configuration/beam provenance mismatch')
    for role in ('central','beam_ledger'):
        _require(inputs.get(files[role]['path']) == files[role]['sha256'], f'h70 {role} provenance mismatch')
    outputs = proof.get('output_sha256', {})
    _require(outputs.get('ledger.root') == files['h70_ledger']['sha256'] and
             files['h70']['sha256'] in outputs.values(), 'h70 output provenance mismatch')
    _require(all(np.array_equal(ledger[k],beam[k]) for k in ('run','event','source_entry')),
             'h70/beam ledger identity/order mismatch')
    _index(ledger, ('run','event'), 'ledger event')
    _index(ledger, ('source_entry',), 'ledger source entry')
    present = ledger['h70_entry'] >= 0
    _require(np.all(ledger['h70_entry'] >= -1) and np.array_equal(np.sort(ledger['h70_entry'][present]),
                 np.arange(int(present.sum()))), 'h70 ledger entries not a contiguous unique inverse')
    inverse = {int(ledger['h70_entry'][i]):i for i in np.flatnonzero(present)}
    return ledger, config, identity, inverse


def _vec(vector):
    return np.array([vector.Px(),vector.Py(),vector.Pz(),vector.E()], dtype=np.float64)


def _join_source(files, source_index, retained, lookup, seen, extra):
    import ROOT
    ledger, config, identity, inverse = _proof_source(files)
    native = _native(files['central']['path'])
    ne = native['events']; ai = native['association_index']; associations = native['associations']
    ci = native['cluster_index']; nc = native['clusters']; ei = native['event_index']
    _require(set(ei) == set(zip(map(int,ledger['run']),map(int,ledger['event']))), 'native/ledger event set mismatch')
    for row in range(len(ledger['run'])):
        key = int(ledger['run'][row]),int(ledger['event'][row])
        _require(int(ne['source_entry'][ei[key]]) == int(ledger['source_entry'][row]), 'native/ledger source entry mismatch')
    raw = ROOT.TFile.Open(files['h70']['path'])
    observed = ROOT.TFile.Open(files['observed']['path'])
    _require(bool(raw) and not raw.IsZombie() and bool(observed) and not observed.IsZombie(), 'cannot open h70/h85 ROOT input')
    count = 0; h85seen = set()
    try:
        rt, ot = raw.Get('h70'), observed.Get('h85')
        pp = observed.Get('preanalysis_provenance')
        _require(bool(rt) and bool(ot) and bool(pp), 'h85 requires preanalysis provenance and h70/h85 trees')
        _require(not observed.Get('reconstruction_provenance'), 'h85 must precede reconstruction')
        preproof = json.loads(pp.GetTitle())
        _require(any(str(Path(r.get('path','')).resolve()) == files['h70']['path'] and
                     r.get('sha256') == files['h70']['sha256'] for r in preproof.get('inputs', [])),
                 'h85 preanalysis input provenance mismatch')
        _require(rt.GetEntries() == len(inverse), 'raw h70/ledger count mismatch')
        for event in ot:
            _require(str(Path(str(event.RawSourceFile)).resolve()) == files['h70']['path'], 'h85 raw source mismatch')
            entry = int(event.RawSourceEntry)
            _require(entry in inverse and entry not in h85seen, 'h85 entry duplicate or missing ledger reference')
            h85seen.add(entry)
            row = inverse[entry]; source_entry = int(ledger['source_entry'][row])
            origin = f'{identity["source_sha256"]}:{source_entry}'
            target = lookup.get(origin)
            if target is None:
                continue
            _require(not seen[target], 'retained origin has duplicate source observations')
            _require(event.gammas.size() == 4 and event.protons.size() == 1, 'h85 requires four retained photons and one proton')
            photons = np.array([_vec(event.gammas[k]) for k in range(4)])
            _require(np.array_equal(photons, retained['photons'][target]), 'retained/h85 photon order or four-vector parity mismatch')
            _require(np.array_equal(_vec(event.protons[0]),retained['proton'][target]) and
                     event.beam.E() == retained['beam_energy'][target], 'retained/h85 proton or beam parity mismatch')
            _require(source_entry == retained['source_entry'][target] and
                     int(event.RunNumber) == int(retained['response_run'][target]) == int(config['acquisition_run']),
                     'retained/h85 origin or acquisition run mismatch')
            _require(rt.GetEntry(entry) > 0, 'cannot read raw h70 row')
            _require(int(rt.Idrun) == int(event.RunNumber), 'raw h70/h85 run mismatch')
            count_tracks = int(rt.Nass_3)
            _require(0 <= count_tracks <= 291, 'invalid raw association count')
            slots = [k for k in range(count_tracks) if int(rt.Itipo_track[k]) == 11]
            _require(len(slots) == 4, 'raw h70 must contain exactly four central photon slots')
            key = int(ledger['run'][row]),int(ledger['event'][row]); nev = ei[key]
            _require(int(ne['associations'][nev]) == count_tracks, 'native/raw h70 association count mismatch')
            for j, slot in enumerate(slots):
                _require((*key,slot) in ai, 'native photon association reference missing')
                a = ai[(*key,slot)]
                _require(int(associations['type'][a]) == int(rt.Itipo_track[slot]), 'native/raw h70 photon type mismatch')
                for raw_field,native_field in (('Eclusc_track','bgo_energy_GeV'),('Thet_centr_track','theta_deg'),('Phi_centr_track','phi_deg')):
                    _require(float(getattr(rt,raw_field)[slot]) == float(np.float32(associations[native_field][a])),
                             'native/raw h70 measured photon parity mismatch')
                energy,theta,phi = (float(getattr(rt,k)[slot]) for k in ('Eclusc_track','Thet_centr_track','Phi_centr_track'))
                theta = theta/180.*math.pi; phi = phi/180.*math.pi
                reconstructed = [energy*math.sin(theta)*math.cos(phi),energy*math.sin(theta)*math.sin(phi),energy*math.cos(theta),energy]
                _require(np.allclose(reconstructed,photons[j],rtol=2e-14,atol=2e-15), 'raw h70/h85 photon order or four-vector parity mismatch')
                extra['cluster_slot'][target,j] = slot
                extra['cluster_source_index'][target,j] = source_index
                bgo = int(associations['bgo'][a]); good = int(ne['good_bgo'][nev])
                if bgo == 0:
                    continue
                kind, obj = (0,bgo-1) if bgo <= good else (1,bgo-good-1)
                c = ci[(*key,kind,obj)]
                extra['cluster_available'][target,j] = True
                for field in NUMERIC_FIELDS:
                    extra['cluster_'+field][target,j] = nc[field][c]
                for mask in ('old_shape_available','new_shape_available'):
                    extra['cluster_'+mask][target,j] = bool(nc[mask][c])
                for mask,fields in (('old_shape_available',('sx1','sy1')),('new_shape_available',('sx2','sy2'))):
                    if not nc[mask][c]:
                        for field in fields: extra['cluster_'+field][target,j] = np.nan
                for name,value in (('kind',kind),('object_index',obj),('source_cluster',int(nc['source_cluster'][c]))):
                    extra['cluster_'+name][target,j] = value
            seen[target] = True; count += 1
    finally:
        raw.Close(); observed.Close()
    return dict(source_identity=identity, selected=count, native_counts=native['counts'],
                photon_parity='retained_h85_exact; raw_float32_native_exact; recomputed_trig_rtol2e-14_atol2e-15')


def _counts(extra, rows):
    available = extra['cluster_available'][rows]
    return dict(events=int(np.count_nonzero(rows)), photons=int(available.size),
                available_photons=int(available.sum()),missing_photons=int((~available).sum()),
                complete_events=int(np.all(available,axis=1).sum()),
                old_shape_available=int(extra['cluster_old_shape_available'][rows].sum()),
                new_shape_available=int(extra['cluster_new_shape_available'][rows].sum()),
                missing_by_numeric_field={field:int(np.isnan(extra['cluster_'+field][rows]).sum()) for field in NUMERIC_FIELDS})


def export_clusters(manifest_path, output_dir):
    """Publish a fresh aligned NPZ plus bound provenance/completeness sidecars.

    Manifest schema 1: ``retained:{path,sha256}``, ``sources:[{cohort,
    files:{observed,h70,h70_ledger,h70_provenance,beam_ledger,central}}]``.
    Each file record requires path and SHA-256; relative paths use the manifest
    directory. Native path/hash must occur in the bound h70 producer provenance.
    Existing output directories and already-enriched retained files are rejected.
    """
    from graal_common.io.filesystem import atomic_output_directory
    manifest_path, output_dir = Path(manifest_path).resolve(), Path(output_dir).resolve()
    if output_dir.exists():
        raise FileExistsError(output_dir)
    manifest_hash = _sha(manifest_path)
    manifest = json.loads(manifest_path.read_text())
    _require(manifest.get('schema') == 1, 'unsupported cluster source manifest schema')
    retained_file = _bound(manifest['retained'],manifest_path.parent)
    with np.load(retained_file['path'],allow_pickle=False) as source:
        retained = {k:source[k] for k in source.files}
    _require(not any(k.startswith('cluster_') for k in retained), 'retained input already contains cluster fields')
    n = len(retained['origin_id'])
    for key,shape in (('origin_id',(n,)),('source_entry',(n,)),('split',(n,)),('response_run',(n,)),
                      ('photons',(n,4,4)),('proton',(n,4)),('beam_energy',(n,))):
        _require(key in retained and retained[key].shape == shape, f'invalid retained {key} shape')
    _require(n > 0 and all(np.isfinite(retained[k]).all() for k in ('photons','proton','beam_energy')), 'empty/nonfinite retained measurements')
    lookup = {str(o):i for i,o in enumerate(retained['origin_id'])}
    _require(len(lookup) == n, 'duplicate retained origin identity')
    for origin,i in lookup.items():
        sha,sep,entry = origin.partition(':')
        _require(sep and len(sha) == 64 and all(c in '0123456789abcdef' for c in sha) and
                 entry.isdecimal() and int(entry) == int(retained['source_entry'][i]), 'invalid retained origin/source entry identity')
    sources = manifest.get('sources', [])
    _require(isinstance(sources,list) and sources, 'source manifest is empty')
    seen = np.zeros(n,dtype=bool)
    extra = {'cluster_'+k:np.full((n,4),np.nan) for k in NUMERIC_FIELDS}
    extra.update({'cluster_'+k:np.zeros((n,4),dtype=bool) for k in MASK_FIELDS})
    extra.update({'cluster_'+k:np.full((n,4),-1,dtype=np.int64) for k in ('source_index','slot','kind','object_index','source_cluster')})
    records=[]; cohort_names=set()
    for index,source in enumerate(sources):
        cohort=source.get('cohort')
        _require(isinstance(cohort,str) and cohort and cohort not in cohort_names, 'cohort names must be unique and nonempty')
        cohort_names.add(cohort)
        _require(set(source.get('files', {})) == set(SOURCE_ROLES), 'source manifest requires every explicit source role')
        files={role:_bound(source['files'][role],manifest_path.parent) for role in SOURCE_ROLES}
        record=_join_source(files,index,retained,lookup,seen,extra)
        records.append(dict(cohort=cohort,files=files,**record))
    _require(seen.all(), f'missing {int((~seen).sum())} retained origins in source observations')
    total=_counts(extra,np.ones(n,dtype=bool))
    by_cohort_split={}
    for index,source in enumerate(sources):
        rows=extra['cluster_source_index'][:,0] == index
        by_cohort_split[source['cohort']]={str(int(split)):_counts(extra,rows & (retained['split']==split))
                                          for split in np.unique(retained['split'][rows])}
    completeness=dict(schema=1,total=total,by_cohort_split=by_cohort_split,
                      denominator_policy='every retained event; unavailable photons retained explicitly')
    provenance=dict(schema=1,kind='stage2_measured_cluster_export',
        manifest=dict(path=str(manifest_path),sha256=manifest_hash),retained=retained_file,sources=records,
        numeric_fields=list(NUMERIC_FIELDS),masks=list(MASK_FIELDS),
        units=dict(energy='GeV',angles='degree',shapes='native legacy descriptors; not calibrated uncertainties'),
        missingness='NaN for absent cluster; unavailable old/new shapes NaN even if native defaults finite',
        deployable=False,bulk_qualified=False)
    extra['cluster_export_provenance_json']=np.array(json.dumps(provenance,sort_keys=True,allow_nan=False))
    with atomic_output_directory(output_dir,overwrite=False) as staging:
        np.savez_compressed(staging/'predictions.npz',**retained,**extra)
        (staging/'completeness.json').write_text(json.dumps(completeness,indent=2,sort_keys=True,allow_nan=False)+'\n')
        provenance.update(output=dict(path='predictions.npz',sha256=_sha(staging/'predictions.npz')),
                          completeness=dict(path='completeness.json',sha256=_sha(staging/'completeness.json')))
        (staging/'provenance.json').write_text(json.dumps(provenance,indent=2,sort_keys=True,allow_nan=False)+'\n')
        _require(_sha(manifest_path) == manifest_hash, 'source manifest changed during export')
        for bound in (retained_file,*(f for r in records for f in r['files'].values())):
            _require(_sha(bound['path']) == bound['sha256'], f'immutable input SHA-256 changed during export: {bound["path"]}')
    return provenance
