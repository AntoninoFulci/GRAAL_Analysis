#!/usr/bin/env python3
"""Stream one declared complete h70 source into provisional weak PID candidates.

The campaign owner supplies an acquisition/role manifest and eligible P UV/VIS
sources. This producer does not infer roles or certify independent species truth.
Historical bounded readers, selections and physics implementations are unchanged.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.metadata
import json
from pathlib import Path
import sqlite3
import sys
import time

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import awkward as ak
import numpy as np
import uproot

from graal_common.io.filesystem import atomic_output_directory
from scripts import build_pid_weak_dataset as weak

q = weak.q
owner = weak.owner
ROLES = {'training', 'tuning', 'calibration', 'test'}
REQUIRED_SCALARS = ('Idrun','Idevt','Nass_3','Nparf','N_traf','Ncstrip')
REQUIRED_ARRAYS = ('Itipo_track','Index_trf','Iass_trf','Eg_tag_strip')
REQUIRED_FIELDS = (*REQUIRED_SCALARS,*REQUIRED_ARRAYS)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def hash_file(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024),b''):
            result.update(block)
    return result.hexdigest()


def stat_identity(path):
    stat = Path(path).stat()
    return stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns


def _unchanged(path, expected):
    require(stat_identity(path)==expected,'source changed since identity verification')


def validate_source(record):
    require(isinstance(record,dict),'source-record must be an object')
    for name in ('run','size_bytes','mtime_ns','entries'):
        require(type(record.get(name)) is int and record[name]>=0,'invalid source '+name)
    require(record['run']>0 and record.get('role') in ROLES,'invalid source run or role')
    require(isinstance(record.get('period'),str) and bool(record['period']),'missing acquisition period')
    require(isinstance(record.get('path'),str) and Path(record['path']).is_absolute(),
            'source path must be absolute')
    require(not 4577<record['run']<4606,'unsupported period-specific forward exclusion')
    expected = record.get('expected_sha256',record.get('sha256'))
    if expected is not None:
        require(isinstance(expected,str) and len(expected)==64
                and all(c in '0123456789abcdef' for c in expected),'invalid expected source SHA-256')
        require(record.get('sha256',expected)==expected,'conflicting expected source SHA-256')
    return Path(record['path']).resolve(),expected


def schema(tree):
    missing = [name for name in q.CONTROL_FIELDS if name not in tree]
    require(not set(REQUIRED_FIELDS).intersection(missing),
            'missing required h70 branches: '+str(sorted(set(REQUIRED_FIELDS).intersection(missing))))
    branches = [name for name in q.CONTROL_FIELDS if name in tree]
    return dict(branches=branches,missing_branches=missing,
                branch_types={name:str(tree[name].typename) for name in branches},
                required_branches=list(REQUIRED_FIELDS),
                policy='Missing nonrequired audit fields quarantine via existing event/candidate audits; missing signals retain explicit statuses.')


def prefilter(arrays):
    """Vectorized necessary conditions only; numerical physics remains rowwise."""
    for name in REQUIRED_SCALARS:
        values=ak.to_numpy(arrays[name])
        require(values.ndim==1 and values.dtype.kind in 'iu','incompatible integer scalar branch '+name)
    for name in REQUIRED_ARRAYS:
        values=arrays[name]
        require(values.ndim==2,'incompatible array rank for '+name)
        flat=ak.to_numpy(ak.flatten(values))
        require(flat.dtype.kind in ('iuf' if name=='Eg_tag_strip' else 'iu'),
                'incompatible numeric array branch '+name)
    nc,nf,na=arrays['Nass_3'],arrays['Nparf'],arrays['N_traf']
    central,indices,masks=arrays['Itipo_track'],arrays['Index_trf'],arrays['Iass_trf']
    shapes=((ak.num(central)==nc)&(ak.num(indices)==nf)&(ak.num(masks)==na))
    counts=(nc>=0)&(nc<=291)&(nf>=0)&(nf<=90)&(na>=0)&(na<=90)
    index_ok=(indices>=1)&(indices<=ak.num(masks))
    # Pad empty association lists and replace unsafe indices before jagged lookup.
    padded=ak.pad_none(masks,1,axis=1)
    associations=ak.fill_none(padded[ak.where(index_ok,indices-1,0)],0)
    topology=shapes&counts&ak.all(index_ok,axis=1)&ak.all((associations>=0)&(associations<=255),axis=1)
    charged=ak.sum((central==13)|(central==14),axis=1)+ak.sum(index_ok&(associations!=1),axis=1)
    energy=ak.fill_none(ak.firsts(arrays['Eg_tag_strip']),np.nan)
    tagger=((arrays['Ncstrip']==1)&(ak.num(arrays['Eg_tag_strip'])==1)&np.isfinite(energy)&(energy>0))
    exact=charged==3
    accepted=topology&exact&tagger
    return ak.to_numpy(accepted),dict(events=len(arrays),passed_events=int(ak.sum(accepted)),
        rejected_events=int(ak.sum(~accepted)),invalid_topology_events=int(ak.sum(~topology)),
        reasons=dict(invalid_topology=int(ak.sum(~topology)),
                     charged_multiplicity_not_three=int(ak.sum(~exact)),
                     tagger_not_exactly_one_valid=int(ak.sum(~tagger))))


def select_raw(raw, source, entry):
    """Reuse the frozen selector/join; suppress unrelated control combinations."""
    audits=q.audit_event(raw,source,entry)
    event=q.EventKey(source.sha256,source.run,entry,
                     raw['Idevt'] if q.integer(raw.get('Idevt')) and raw['Idevt']>=0 else None)
    charged=[a for a in audits if (a.key.detector=='central'
        and q._at(raw,'Itipo_track',a.key.original_slot) in (13,14)) or
        (a.key.detector=='forward' and q.integer(q._association(raw,a)) and q._association(raw,a)!=1)]
    controls=q.build_controls(raw,charged) if len(charged)==3 else []
    record=owner.json_value(dict(event=event,role=source.role,
        event_issues=(*q.event_issues(raw,source,entry),*q.control_event_issues(raw)),
        audits=audits,controls=controls,signals=q.signal_inventory(raw,audits),
        kinematic_inputs=q.kinematic_inputs(raw,audits),angular_proximity=q.angular_proximity(raw,charged)))
    decision=weak.select_event(record)
    return decision,weak.join_candidates(record['event'],source.role,decision,raw)


def _write(stream,value):
    stream.write(json.dumps(value,allow_nan=False,separators=(',',':'))+'\n')


def build(record, output_dir, *, entry_stop=None, chunk_size=16384):
    """Publish one per-source shard atomically; a pilot limit is always explicit."""
    started=time.monotonic()
    path,expected_digest=validate_source(record)
    output=Path(output_dir).resolve()
    require(output!=path and output not in path.parents,'output cannot contain the source')
    if output.exists():
        raise FileExistsError(output)
    require(type(chunk_size) is int and 1<=chunk_size<=1048576,'invalid chunk size')
    require(entry_stop is None or (type(entry_stop) is int and 0<entry_stop<=record['entries']),
            'explicit pilot entry stop must be in (0,full entries]')
    before=stat_identity(path)
    require((before[2],before[3])==(record['size_bytes'],record['mtime_ns']),
            'source size/mtime differs from declared metadata')
    source_digest=hash_file(path)
    _unchanged(path,before)
    require(expected_digest is None or source_digest==expected_digest,'source SHA-256 mismatch')
    source=q.InputIdentity(source_digest,str(path),(),record['run'],record['role'],record['size_bytes'],
                           'explicit full-statistics acquisition declaration; prior exposure owned by campaign manifest')
    source_files=[Path(__file__),Path(weak.__file__),Path(owner.__file__),Path(q.__file__)]
    source_hashes={str(p.resolve()):hash_file(p) for p in source_files}
    stop=record['entries'] if entry_stop is None else entry_stop
    counters=dict(processed_entries=0,selected_events=0,candidate_rows=0)
    pre=dict(events=0,passed_events=0,rejected_events=0,invalid_topology_events=0,reasons=Counter())
    physics=dict(evaluated_events=0,rejected_events=0,rejection_reasons=Counter(),
                 event_issues=Counter(),candidate_issues=Counter(),roles=Counter())
    strata={}
    missing_numbers=0
    with atomic_output_directory(output,overwrite=False) as staging:
        db=sqlite3.connect(staging/'event_numbers.sqlite')
        try:
            db.execute('PRAGMA journal_mode=OFF')
            db.execute('PRAGMA cache_size=-8192')
            db.execute('CREATE TABLE numbers (number INTEGER PRIMARY KEY, n INTEGER NOT NULL)')
            with uproot.open(path) as root, (staging/'weak_candidates.jsonl').open('x') as candidates, \
                    (staging/'label_decisions.jsonl').open('x') as decisions:
                require('h70' in root,'missing h70 tree')
                tree=root['h70']
                require(int(tree.num_entries)==record['entries'],'h70 entry count differs from declared metadata')
                certified=schema(tree)
                for begin in range(0,stop,chunk_size):
                    _unchanged(path,before)
                    end=min(begin+chunk_size,stop)
                    arrays=tree.arrays(certified['branches'],entry_start=begin,entry_stop=end,library='ak')
                    require(len(arrays)==end-begin,'short h70 chunk read')
                    require(bool(ak.all(arrays['Idrun']==source.run)),'Idrun mismatch within h70 source')
                    eligible,summary=prefilter(arrays)
                    # Event numbers are audit-only; the authoritative namespace
                    # remains source digest + original entry + detector/slot.
                    numbers=ak.to_numpy(arrays['Idevt'])
                    missing_numbers+=int(np.count_nonzero(numbers<0))
                    with db:
                        db.executemany('INSERT INTO numbers VALUES (?,1) ON CONFLICT(number) DO UPDATE SET n=n+1',
                                       ((int(number),) for number in numbers if number>=0))
                    for key in ('events','passed_events','rejected_events','invalid_topology_events'):
                        pre[key]+=summary[key]
                    pre['reasons'].update(summary['reasons'])
                    for offset,raw in zip(np.flatnonzero(eligible),ak.to_list(arrays[eligible])):
                        decision,joined=select_raw(raw,source,begin+int(offset))
                        physics['evaluated_events']+=1
                        physics['event_issues'].update(decision['event_issues'])
                        physics['candidate_issues'].update(decision['candidate_issues'])
                        physics['rejection_reasons'].update(decision['reasons'])
                        if decision['status']==weak.LABEL_STATUS:
                            counters['selected_events']+=1
                        else:
                            physics['rejected_events']+=1
                        _write(decisions,dict(event=dict(sha256=source_digest,run=source.run,
                            source_entry=begin+int(offset),event_number=raw['Idevt']),
                            acquisition=record['period'],**{k:v for k,v in decision.items() if k!='candidates'}))
                        for row in joined:
                            row['acquisition']=record['period']
                            _write(candidates,row)
                            weak._update_stratum(strata,row)
                            physics['roles'][row['weak_role']]+=1
                            counters['candidate_rows']+=1
                    counters['processed_entries']+=len(arrays)
                    _unchanged(path,before)
                reused,reused_rows=db.execute('SELECT COUNT(*),COALESCE(SUM(n),0) FROM numbers WHERE n>1').fetchone()
                distinct=db.execute('SELECT COUNT(*) FROM numbers').fetchone()[0]
                tree_uuid=str(root.file.uuid)
            require(counters['processed_entries']==stop and pre['events']==stop,'entry denominator does not close')
            require(pre['passed_events']==physics['evaluated_events'],'prefilter/physics denominator does not close')
            require(counters['candidate_rows']==3*counters['selected_events'],'weak role event/track totals do not close')
            _unchanged(path,before)
            require(all(hash_file(p)==value for p,value in source_hashes.items()),'extractor source changed during execution')
            artifacts={name:hash_file(staging/name) for name in ('weak_candidates.jsonl','label_decisions.jsonl')}
            audit=dict(schema=1,status='complete',label_status=weak.LABEL_STATUS,acquisition=record['period'],
                run=source.run,run_role=source.role,source_sha256=source_digest,source_path=str(path),
                source_record=dict(record),source_size_bytes=before[2],source_mtime_ns=before[3],
                source_ctime_ns=before[4],
                full_entries=record['entries'],explicit_entry_stop=entry_stop,full_coverage=stop==record['entries'],
                **counters,rejected_events=stop-counters['selected_events'],schema_contract='full-entry-h70-weak-candidates-v1',
                prefilter=pre,physics=physics,features=strata,
                feature_contract=weak.FEATURES,critical_features=weak.CRITICAL_FEATURES,
                event_identity=dict(reused_event_numbers=reused,rows_with_reused_event_numbers=reused_rows,
                    distinct_valid_event_numbers=distinct,missing_event_number_events=missing_numbers,
                    namespace='source_sha256,run,source_entry,detector,detector_index; Idevt audit only'),
                input_schema=certified,root_uuid=tree_uuid,artifacts=artifacts,
                input_stat_unchanged=True,input_digest_verified_before_read=True,
                input_identity_guarantee='One full-source SHA-256 pass before reading, with device/inode/size/mtime/ctime checks around hashing and each chunk and before publication. Stat checks are not post-read cryptographic verification; changes that evade the recorded stat identity are not detected.',
                extractor_sources_sha256=source_hashes,
                runtime={name:importlib.metadata.version(name) for name in ('numpy','awkward','uproot')},
                elapsed_seconds=time.monotonic()-started,
                interpretation='Provisional weak kinematic roles; no independent species, response or physical uniqueness qualification.')
            with (staging/'audit.json').open('x') as stream:
                json.dump(audit,stream,allow_nan=False,sort_keys=True,indent=2)
                stream.write('\n')
            _unchanged(path,before)
        finally:
            db.close()
            (staging/'event_numbers.sqlite').unlink(missing_ok=True)
    return audit


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-record',type=Path,required=True)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--entry-stop',type=int,help='Explicit pilot only; default processes every entry')
    parser.add_argument('--chunk-size',type=int,default=16384)
    args=parser.parse_args(argv)
    try:
        record=json.loads(args.source_record.read_text())
        audit=build(record,args.output_dir,entry_stop=args.entry_stop,chunk_size=args.chunk_size)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        parser.exit(1,f'build_pid_full_dataset: {exc}\n')
    print(json.dumps({key:audit[key] for key in ('status','run','acquisition','processed_entries',
                                               'full_entries','full_coverage','candidate_rows','elapsed_seconds')}))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
