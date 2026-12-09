#!/usr/bin/env python3
"""PID-control metadata gate, bounded I/O and synthetic diagnostic records.

Development payload access is limited to the frozen run/window policy. Empirical
qualification and explicit physical-identifiability gaps are diagnostic products.
No species labels or training inputs are published.
"""
import argparse
from dataclasses import asdict, fields, is_dataclass
import hashlib
import importlib.util
import json
import math
from collections.abc import Mapping
from pathlib import Path
import re
import sys
import time
import subprocess

INVOCATION_STARTED = time.monotonic()
REPO = Path(__file__).resolve().parents[1]
# Load the repository owner explicitly; an installed same-name module must never
# substitute a stale scientific implementation.
_SPEC = importlib.util.spec_from_file_location('_graal_pid_label_qualification',
                                             REPO / '01_pre_analysis/pid_label_qualification.py')
q = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = q
_SPEC.loader.exec_module(q)
InputIdentity = q.InputIdentity
_AUTHORIZED_STATS = {}


def _check_deadline(deadline):
    if deadline is not None and time.monotonic() >= deadline:
        raise TimeoutError('whole-invocation runtime budget exceeded')


def _lexical_path(path):
    path = Path(path).expanduser()
    return path if path.is_absolute() else REPO / path


def _resolve(path):
    return _lexical_path(path).resolve()


def _check_filename_run(path, run):
    named = re.search(r'run(\d+)(?:\D|$)', path.name, re.IGNORECASE)
    if named and int(named.group(1)) != run:
        raise ValueError('run disagreement between filename and manifest')


def _stat_identity(path):
    info = path.stat()
    if not path.is_file():
        raise ValueError(f'input is not a regular file: {path}')
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def load_split(path: Path) -> dict:
    """Load explicit split metadata only, without discovering or opening ROOT."""
    with Path(path).open(encoding='utf-8') as stream:
        manifest = json.load(stream)
    q.validate_split(manifest)
    return manifest


def _prepare_inputs(manifest, paths):
    """Gate every requested path/run/role before any payload hashing or ROOT."""
    q.validate_split(manifest)
    by_path = {}; by_content = {}
    for item in manifest['inputs']:
        digest = item['sha256']
        canonical = _resolve(item['canonical_path'])
        names = [_lexical_path(p) for p in (item['canonical_path'], *item.get('aliases', []))]
        aliases = [canonical, *(_resolve(p) for p in names)]
        for name in names:
            _check_filename_run(name, item['run'])
        for alias in aliases:
            _check_filename_run(alias, item['run'])
            previous = by_path.get(alias)
            if previous and (previous['sha256'], previous['run'], previous['role']) != (digest, item['run'], item['role']):
                raise ValueError('resolved path has conflicting content identity/run/role')
            by_path[alias] = item
        group = by_content.setdefault(digest, dict(item=item, paths=set(), names=set()))
        group['paths'].update(aliases)
        group['names'].update(names)
    if not paths:
        raise ValueError('explicit input list must be nonempty')
    selected = {}
    for given in paths:
        resolved = _resolve(given)
        item = by_path.get(resolved)
        if item is None:
            raise ValueError(f'input path is not declared in frozen manifest: {resolved}')
        if item['role'] not in q.ALLOWED_ROLES or item['run'] not in (1321, 1324):
            raise ValueError(f'protected or excluded input role: run {item["run"]} / {item["role"]}')
        _check_filename_run(_lexical_path(given), item['run'])
        selected[item['sha256']] = by_content[item['sha256']]
        selected[item['sha256']]['names'].add(_lexical_path(given))
    result = []
    for digest, group in selected.items():
        item = group['item']; canonical = _resolve(item['canonical_path'])
        # Declared aliases are a content-identity claim, not path discovery.
        # Verify all members before collapsing them into one namespace.
        verified_paths = group['paths']
        stats = {path: _stat_identity(path) for path in verified_paths}
        if any(stat[2] != item['size_bytes'] for stat in stats.values()):
            raise ValueError('input size mismatch against frozen manifest')
        source = InputIdentity(digest, str(canonical), tuple(sorted(map(str, group['paths'] | group['names']))),
                               item['run'], item['role'], item['size_bytes'], item['prior_pid_use'])
        result.append((source, stats))
    return result


def _hash_file(path, deadline=None):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        while True:
            _check_deadline(deadline)
            block = stream.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def authorize_inputs(manifest: dict, paths: list[Path], *, deadline=None) -> list[InputIdentity]:
    """Collapse same-content copies, verify approved development bytes once.

    Unlisted aliases fail before hashing. Declared copies must independently
    match the frozen digest; hard/symbolic aliases of one inode are hashed once.
    Protected inputs are never hashed by qualification.
    """
    prepared = _prepare_inputs(manifest, paths)
    seen_files = {}
    for source, stats in prepared:
        for path, before in stats.items():
            _check_deadline(deadline)
            physical = before[:2]
            digest = seen_files.get(physical)
            if digest is None:
                digest = _hash_file(path, deadline)
                seen_files[physical] = digest
            if _stat_identity(path) != before:
                raise ValueError('input mutation during hash verification')
            if digest != source.sha256:
                raise ValueError('input hash mismatch against frozen manifest')
        _AUTHORIZED_STATS[source] = stats
    return [source for source, _ in prepared]


def assert_inputs_unchanged(sources):
    """Compare stat identities captured around the one streamed byte hash.

    This detects ordinary replacement/mutation; it is not an adversarial
    filesystem attestation. Frozen SHA values remain the content namespace.
    """
    for source in sources:
        if source not in _AUTHORIZED_STATS:
            raise ValueError('input identity has not passed byte authorization')
        for path, before in _AUTHORIZED_STATS[source].items():
            if _stat_identity(path) != before:
                raise ValueError('input mutation since authorization')


def _open_root(path):
    import uproot
    return uproot.open(path)


def _validate_ranges(windows, entries, chunk_size):
    if not q.integer(entries) or entries < 0:
        raise ValueError('invalid declared entry count')
    if not q.integer(chunk_size) or not 1 <= chunk_size <= 1024:
        raise ValueError('chunk size must be in 1..1024')
    if len(windows) > 4 or not windows:
        raise ValueError('bounded reader requires 1..4 windows')
    previous = 0; total = 0
    for start, stop in windows:
        if (not q.integer(start) or not q.integer(stop) or start < previous or
                not 0 <= start < stop <= entries or stop - start > 8192):
            raise ValueError('invalid/overlapping bounded entry range')
        previous = stop; total += stop - start
    if total > 32768:
        raise ValueError('bounded entry budget exceeded')


def _read_chunks(source, windows, *, expected_entries, requested_fields, chunk_size=1024,
                 provenance=None, deadline=None):
    """Yield (source-entry start, rows) for approved bounded branch allowlists.

    This lower-level primitive is exercised only on synthetic ROOT in Tasks 1/2.
    Real pilot callers must pass the frozen windows/counts from the split.
    Missing branches remain missing so audit_event records unaudited domains.
    """
    if source.role not in q.ALLOWED_ROLES or source.run not in (1321, 1324):
        raise ValueError('protected or excluded input role')
    _validate_ranges(windows, expected_entries, chunk_size)
    if (expected_entries == q.KNOWN_ENTRY_COUNTS[str(source.run)] and
            [list(window) for window in windows] != q.PILOT_WINDOWS[str(source.run)]):
        raise ValueError('production entry count requires frozen pilot windows')
    assert_inputs_unchanged([source]); _check_deadline(deadline)
    details = provenance if provenance is not None else {}
    details.update(root_payload_opened=False, historical_build_link='unestablished',
                   hbook_conversion_link='unestablished', completed_ranges=[])
    with _open_root(source.canonical_path) as root:
        details['root_payload_opened'] = True
        tree = root['h70']
        if tree.num_entries != expected_entries:
            raise ValueError('ROOT entry count differs from declared input metadata')
        fields = [field for field in requested_fields if field in tree.keys()]
        details.update(entries=int(tree.num_entries), root_uuid=str(root.file.uuid),
                       branches=fields, branch_types={field: tree[field].typename for field in fields},
                       missing_branches=[f for f in requested_fields if f not in fields])
        if 'Idrun' not in fields or 'Idevt' not in fields:
            raise ValueError('missing ROOT run/event identity schema')
        for start, stop in windows:
            for begin in range(start, stop, chunk_size):
                _check_deadline(deadline); assert_inputs_unchanged([source])
                end = min(begin + chunk_size, stop)
                import awkward as ak
                values = tree.arrays(fields, entry_start=begin, entry_stop=end, library='ak')
                rows = ak.to_list(values)
                if len(rows) != end - begin:
                    raise ValueError('short bounded ROOT read')
                if any(row['Idrun'] != source.run for row in rows):
                    raise ValueError('run disagreement between ROOT and manifest')
                _check_deadline(deadline); assert_inputs_unchanged([source])
                details['completed_ranges'].append([begin, end])
                yield begin, rows
    _check_deadline(deadline); assert_inputs_unchanged([source])


def read_identity_chunks(source, windows, *, expected_entries, chunk_size=1024,
                         provenance=None, deadline=None):
    """Task 1 identity-only reader, preserving its original branch contract."""
    yield from _read_chunks(source, windows, expected_entries=expected_entries,
        requested_fields=q.IDENTITY_FIELDS, chunk_size=chunk_size,
        provenance=provenance, deadline=deadline)


def read_control_chunks(source, windows, *, expected_entries, chunk_size=1024,
                        provenance=None, deadline=None):
    """Bounded Task 2 branches under the same pre-open identity/role gate.

    Used only with synthetic ROOT until Tasks 1–3 and review are complete.
    Shared signals are inventoried after independent hypotheses are built.
    """
    yield from _read_chunks(source, windows, expected_entries=expected_entries,
        requested_fields=q.CONTROL_FIELDS, chunk_size=chunk_size,
        provenance=provenance, deadline=deadline)


def diagnostic_records(source, chunks, *, deadline=None):
    """Append-only event records retaining audits, controls and missingness.

    The owning future caller must exhaust this iterator, check unchanged inputs
    and collision evidence before any final publication. No label is emitted.
    """
    identity_audit = q.EventIdentityAudit()
    for start, rows in chunks:
        for entry, row in enumerate(rows, start):
            _check_deadline(deadline)
            reasons = (*q.event_issues(row, source, entry), *q.control_event_issues(row))
            number = row.get('Idevt')
            event = q.EventKey(source.sha256, source.run, entry,
                              number if q.integer(number) and number >= 0 else None)
            identity_audit.add(event)
            audits = q.audit_event(row, source, entry)
            controls = q.build_controls(row, audits)
            signals = q.signal_inventory(row, audits)
            _check_deadline(deadline)
            yield dict(schema=1, event=event, role=source.role, event_issues=reasons,
                       audits=audits, controls=controls, signals=signals,
                       kinematic_inputs=q.kinematic_inputs(row, audits),
                       angular_proximity=q.angular_proximity(row, audits),
                       identity_diagnostics=identity_audit.report(),
                       qualification_performed=False, labels_published=False)


def json_value(value):
    """Serialize immutable audit mappings without dataclasses' deep-copy path.

    Undefined numbers must already have an explicit issue/status and None in
    the maintained kinematic result. Reject accidental nonfinite JSON numbers.
    """
    if is_dataclass(value):
        return {field.name: json_value(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, Mapping):
        return {key: json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [json_value(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError('nonfinite diagnostic number requires explicit status and null')
    return value


def _output_path(path, manifest_path, sources):
    output = _resolve(path)
    forbidden = {_resolve(manifest_path)}
    for source in sources:
        forbidden.update(_resolve(p) for p in (source.canonical_path, *source.aliases))
    if any(output == p or output in p.parents for p in forbidden):
        raise ValueError('output aliases or contains source/manifest paths')
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError('output root must be new or empty; refusing overwrite')
    if output.with_name(output.name + '.failed').exists():
        raise ValueError('existing failure evidence; use a new output root')
    return output


def _write_new(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write('\n')



HISTORICAL_METADATA = tuple(REPO/'results_test/pid_label_feasibility_20261113/data_controls'/name
                            for name in ('aggregates.json','three_direction_aggregates.json'))


def historical_overlap(run, windows):
    """Intersect approved ranges with retained historical metadata, without ROOT."""
    evidence = []
    historical = None
    for path in HISTORICAL_METADATA:
        data = json.loads(path.read_text())
        row = next(row for row in data['files'] if row['run']==run)
        ranges = row['entry_ranges_half_open']
        if historical is not None and historical!=ranges:
            raise ValueError('historical diagnostic range metadata disagree')
        historical = ranges
        evidence.append(dict(path=str(path.relative_to(REPO)),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    intersection = [[max(start,old_start),min(stop,old_stop)] for start,stop in windows
                    for old_start,old_stop in historical if max(start,old_start)<min(stop,old_stop)]
    overlap = sum(stop-start for start,stop in intersection)
    total = sum(stop-start for start,stop in windows)
    return dict(historical_windows=historical,intersection_windows=intersection,
        overlapping_entries=overlap,declared_entries=total,additional_declared_entries=total-overlap,
        metadata_evidence=evidence,historical_counts='retained_unchanged_different_windows')

def _pilot_protocol(manifest_path, manifest, sources, runtime):
    import numpy
    import uproot
    return dict(status='declared_before_payload_reads', branch=subprocess.run(['git','branch','--show-current'],cwd=REPO,capture_output=True,text=True,check=True).stdout.strip(), seed=20261113, bootstrap_replicas=q.BOOTSTRAP_REPLICAS,
        propagation_replicas=q.PROPAGATION_REPLICAS, chunk_size=1024, max_runtime_seconds=runtime,
        versions=dict(python=sys.version,numpy=numpy.__version__,uproot=uproot.__version__),
        source_sha256={str(path.relative_to(REPO)):hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (Path(__file__),REPO/'01_pre_analysis/pid_label_qualification.py')},
        manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        inputs=[asdict(source) for source in sources], pilot=manifest['pilot'],
        requested_branches=list(q.CONTROL_FIELDS), histogram_edges=q.HISTOGRAM_EDGES,
        exploratory_three_cuts=q.EXPLORATORY_THREE_CUTS, gamma_matching_degrees=q.GAMMA_MATCH_DEGREES,
        diagnostic_mass_bands=q.DIAGNOSTIC_MASS_BANDS,
        mixing=dict(order='original_event_key',donors='first original-slot candidate of next distinct active physical event within run and charged topology/direction source',
            slots='each triple slot separately; gamma charged slot only',
            resampling='paired run-stratified bootstrap over all audited events including zero-hypothesis events; donor pools rebuilt per replica',
            normalization='each slot nominal and mixed share base hypotheses and event weights',
            interpretation='accidental compatibility stress; no physical background normalization or purity'),
        historical_metadata_sha256={str(path.relative_to(REPO)):hashlib.sha256(path.read_bytes()).hexdigest() for path in HISTORICAL_METADATA},
        response_inventory_sha256=hashlib.sha256((REPO/'results_test/pid_label_qualification_20261113/response_evidence.md').read_bytes()).hexdigest(),
        response_propagation='omitted_no_applicable_joint_measurement',labels_published=False)


def run_pilot(sources, manifest, staging, deadline, progress):
    """Bounded diagnostic stream followed by batch event-correlated inference."""
    hypotheses=[]
    event_universe=[]
    combined_identity=q.EventIdentityAudit()
    provenance={}
    overlap={}
    run_audits={}
    channel_events={}
    with (staging/'candidate_hypotheses.jsonl').open('x',encoding='utf-8') as stream:
        for source in sources:
            progress['stage']='bounded_reads'
            details={}; provenance[str(source.run)]=details
            run_audit=dict(events=0,candidates=0,hypotheses=0,event_issues={},candidate_issues={},channel_hypotheses={})
            run_audits[str(source.run)]=run_audit
            windows=manifest['pilot']['windows'][str(source.run)]
            overlap[str(source.run)]=historical_overlap(source.run,windows)
            chunks=read_control_chunks(source,windows,
                expected_entries=manifest['pilot']['known_entry_counts'][str(source.run)],
                chunk_size=1024,provenance=details,deadline=deadline)
            for record in diagnostic_records(source,chunks,deadline=deadline):
                combined_identity.add(record['event'])
                event_universe.append(record['event'])
                hypotheses.extend(record['controls'])
                progress['counters']['events']+=1
                progress['counters']['hypotheses']+=len(record['controls'])
                progress['counters']['candidates']=progress['counters'].get('candidates',0)+len(record['audits'])
                run_audit['events']+=1
                run_audit['candidates']+=len(record['audits'])
                run_audit['hypotheses']+=len(record['controls'])
                for issue in record['event_issues']:
                    run_audit['event_issues'][issue]=run_audit['event_issues'].get(issue,0)+1
                for candidate in record['audits']:
                    for issue in candidate.issues:
                        run_audit['candidate_issues'][issue]=run_audit['candidate_issues'].get(issue,0)+1
                for hypothesis in record['controls']:
                    channel=hypothesis.channel
                    run_audit['channel_hypotheses'][channel]=run_audit['channel_hypotheses'].get(channel,0)+1
                    channel_events.setdefault((source.run,channel),set()).add(record['event'])

                progress['completed_ranges']=dict((run,entry.get('completed_ranges',[])) for run,entry in provenance.items())
                stream.write(json.dumps(json_value(record),allow_nan=False,separators=(',',':'))+'\n')
                _check_deadline(deadline)
            print(json.dumps(dict(stage='run_read_complete',run=source.run,**run_audit)),flush=True)
    assert_inputs_unchanged(sources)
    progress['stage']='event_bootstrap_and_mixing'
    print(json.dumps(dict(stage=progress['stage'],**progress['counters'])),flush=True)
    summary=q.summarize_controls(hypotheses,20261113,event_universe=event_universe,check_deadline=lambda:_check_deadline(deadline))
    progress['stage']='qualification'
    qualified=q.qualify_domains(summary,{})
    qualified.update(historical_gamma_diagnostic=q.historical_gamma_diagnostic(hypotheses),identity_diagnostics=json_value(combined_identity.report()),
        provenance=provenance,historical_overlap=overlap,status='complete',
        qualification_performed=True,labels_published=False)
    _check_deadline(deadline)
    _write_new(staging/'summary.json',json_value(summary))
    _check_deadline(deadline)
    _write_new(staging/'qualification.json',json_value(qualified))
    _check_deadline(deadline)
    for run,run_audit in run_audits.items():
        run_audit['channel_events']={channel:len(events) for (number,channel),events in channel_events.items() if str(number)==run}
    audit=dict(status='complete',counters=progress['counters'],runs=run_audits,
        completed_ranges=progress['completed_ranges'],identity=qualified['identity_diagnostics'],
        inputs_unchanged_after_read=True,labels_published=False)
    _write_new(staging/'audit.json',audit)
    _check_deadline(deadline)
    with (staging/'report.md').open('x',encoding='utf-8') as stream:
        stream.write(_pilot_report(summary,qualified,audit))
    _check_deadline(deadline)
    return qualified



def _pilot_report(summary, qualification, audit):
    lines=['# Bounded PID control qualification', '',
        'The frozen development pilot completed with 256 paired within-run event-bootstrap replicas and seed 20261113. All observed hypotheses and failure reasons are retained in candidate_hypotheses.jsonl.', '',
        '| Run | Channel | Distinct events | Hypotheses |',
        '| --- | --- | --- | --- |']
    for run,counts in audit['runs'].items():
        for channel,count in counts['channel_hypotheses'].items():
            lines.append(f"| {run} | {channel} | {counts['channel_events'][channel]} | {count} |")
    lines.extend(['','## Domain support and exploratory compatibility','',
        'Three-body count order follows residual thresholds 0.02, 0.05 and 0.10 GeV, each with gap thresholds 0.02 and 0.05 GeV. Gamma-gamma count order follows matching angles 5, 10 and 20 degrees. The compatibility column is angle-only across all pair masses. summary.json separately retains mass-band-times-angle counts without the historical missing-mass and nearest-pair reduction. Positive three-body momenta are required for these diagnostic compatibility counts. Complete signed residual distributions include nonpositive-momentum solutions. Physical uniqueness remains unproven.', '',
        '| Run and topology | Events | Hypotheses | Numerically admissible | Positive or defined | Compatibility counts |',
        '| --- | --- | --- | --- | --- | --- |'])
    for name,domain in summary['domains'].items():
        lines.append(f"| {name.replace('|',' / ')} | {domain['events']} | {domain['hypotheses']} | {domain.get('admissible_hypotheses','unavailable')} | {domain.get('positive_hypotheses','unavailable')} | {domain.get('compatible_counts','unavailable')} |")
    lines.extend(['','## Paired mixing stress','',
        'Each triple slot is replaced separately. Gamma-gamma retains the neutral pair and replaces its charged direction. The donor is the first original-slot candidate of the next distinct active physical event in the same run and charged topology/direction-source family, cycling in original event-key order. Bootstrap event multiplicities weight all hypotheses from that event together. The resampling universe includes every audited event, including zero-hypothesis events. Compatibility rates are conditional on common base-hypothesis support. Repeated copies of the same physical event cannot donate to one another. Donors are rebuilt from active distinct physical events inside each replica.', '',
        'Every slot comparison uses common base-hypothesis support and identical event weights for nominal and mixed counts. summary.json records point counts, denominators, rates, paired 2.5/97.5 percentile intervals, joint-residual mean differences, unavailable replicas and original parent/donor keys. Pools with fewer than two active distinct events are unavailable. Sparse single-event domain intervals remain null.', '',
        'Mixing measures accidental compatibility and dependent-selection sensitivity. Component purity, true-background normalization/closure and physical wrong-assignment frequency remain unidentifiable without independent anchors. The synthetic correlated-background counterexample has the same observable kinematics as its signal fixture and therefore the same mixing stress.', '',
        '## Response and identifiability','',
        'Empirical residual covariance describes the observed convolution including contamination. Separate charged, neutral, tagger and common-vertex error covariances are unavailable. response_evidence.json binds the local inventory and explicit source hashes to domain, units, calibration method, producer/build linkage and correlation limitations. Real Gaussian covariance propagation was omitted because no applicable joint measurement was established. The pure 128-replica conditional helper is covered by zero/known-covariance synthetic fixtures.', '',
        'The next required evidence comprises historical producer/build and HBOOK linkage, physical-uniqueness controls, independently measured joint detector response with correlations and applicable kinematic domains, independently normalized backgrounds, and independent species/assignment anchors. Probability calibration and acceptance rules require a future frozen protocol.', '',
        '## Input accounting and execution','',
        'audit.json records all input ranges and event/candidate/hypothesis counters. execution.json records elapsed runtime immediately before atomic publication and the 300-second whole-invocation budget. protocol.json binds the frozen split, source/input identities, branch allowlist, versions, histograms and bootstrap/mixing settings before payload reads. Historical metadata records four 1024-entry windows at the same starts as the four approved 8192-entry windows. Each original window is fully nested, yielding 4096 overlapping and 28672 additional entries per real pilot run. qualification.json records the exact intersections and both historical metadata source hashes. Historical diagnostic outputs are preserved.', '',
        'Two development runs provide run-separated conditional estimates. Run-population uncertainty remains unavailable. This phase publishes quantitative limitations and candidate hypotheses. No species truth, training input, acceptance freeze or M3 claim is produced.', ''])
    lines.extend(['## Original diagnostic bands with missing mass and nearest-pair reduction','',
        'The following diagnostic counts apply each original pi0 or eta mass band, missing-proton mass in [0.8,1.1) GeV and nearest charged angle within each photon pair and detector. Each event may supply multiple retained photon pairs. Event and pair counts remain separately named. All candidate hypotheses remain available. Differences from earlier historical tables also reflect the larger distributed windows and retained current audit failures.', '',
        '| Run | Detector | Band | Events at 5/10/20 degrees | Photon-pair combinations at 5/10/20 degrees |',
        '| --- | --- | --- | --- | --- |'])
    for run,detectors in qualification['historical_gamma_diagnostic']['runs'].items():
        for detector,bands in detectors.items():
            for band in ('pi0','eta'):
                counts=bands[band]
                lines.append(f"| {run} | {detector} | {band} | {counts['events']} | {counts['pair_combinations']} |")
    lines.append('')
    return '\n'.join(lines)

def main(argv=None):
    started=time.monotonic() if argv is not None else INVOCATION_STARTED
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--inputs', type=Path, nargs='+', required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--metadata-only', action='store_true')
    parser.add_argument('--max-runtime-seconds', type=float, default=300)
    args = parser.parse_args(argv)
    output=None; staging=None; published=False
    progress=dict(stage='argument_validation',completed_ranges={},counters=dict(events=0,hypotheses=0))
    try:
        if not 0 < args.max_runtime_seconds <= 300:
            raise ValueError('runtime budget must be positive and at most 300 seconds')
        deadline=started+args.max_runtime_seconds
        progress['stage']='manifest'; manifest=load_split(args.manifest)
        progress['stage']='role_gate'; prepared=_prepare_inputs(manifest,args.inputs)
        sources=[source for source,_ in prepared]
        output=_output_path(args.output_dir,args.manifest,sources)
        _check_deadline(deadline)
        if args.metadata_only:
            result=dict(stage='task1_metadata_only',status='metadata_complete',
                input_verification='manifest_and_stat_only',root_payload_opened=False,
                inputs=[asdict(source) for source in sources],
                manifest_sha256=hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
                pilot=manifest['pilot'],physical_uniqueness='unproven',
                historical_build_link='unestablished',hbook_conversion_link='unestablished',
                qualification_performed=False,labels_published=False)
            progress['stage']='publication'; _check_deadline(deadline)
            output.mkdir(parents=True,exist_ok=True); _write_new(output/'metadata.json',result)
            published=True; _check_deadline(deadline)
            return 0
        staging_path=output.with_name(output.name+'.incomplete')
        staging_path.mkdir(parents=True,exist_ok=False)
        staging=staging_path
        progress['stage']='protocol'
        protocol=_pilot_protocol(args.manifest,manifest,sources,args.max_runtime_seconds)
        _write_new(staging/'protocol.json',protocol)
        response_path=REPO/'results_test/pid_label_qualification_20261113/task3-response-audit.json'
        response=json.loads(response_path.read_text())
        if response['inventory_sha256']!=protocol['response_inventory_sha256']:
            raise ValueError('response evidence inventory changed since source audit')
        _write_new(staging/'response_evidence.json',response)
        print(json.dumps(dict(stage='protocol_before_payload_reads',**protocol)),flush=True)
        _check_deadline(deadline)
        progress['stage']='hash_authorization'
        sources=authorize_inputs(manifest,args.inputs,deadline=deadline)
        run_pilot(sources,manifest,staging,deadline,progress)
        progress['stage']='publication'; _check_deadline(deadline); assert_inputs_unchanged(sources)
        _write_new(staging/'execution.json',dict(status='complete_ready_for_atomic_publication',
            elapsed_seconds=time.monotonic()-started,whole_invocation_budget_seconds=args.max_runtime_seconds,
            counters=progress['counters'],completed_ranges=progress['completed_ranges'],
            seed=20261113,bootstrap_replicas=q.BOOTSTRAP_REPLICAS,labels_published=False))
        _check_deadline(deadline)
        if output.exists(): output.rmdir()
        staging.rename(output); staging=None; published=True
        _check_deadline(deadline)
        print(json.dumps(dict(status='complete',elapsed_seconds=time.monotonic()-started,**progress['counters'])),flush=True)
        return 0
    except (ValueError,OSError,TimeoutError) as exc:
        if output is not None and (isinstance(exc,TimeoutError) or staging is not None or published):
            if published:
                for name in ('metadata.json','qualification.json','summary.json','report.md','audit.json','execution.json'):
                    if (output/name).exists(): (output/name).unlink()
            failed=output.with_name(output.name+'.failed')
            if staging is not None and staging.exists():
                for name in ('qualification.json','summary.json','report.md','audit.json','execution.json'):
                    if (staging/name).exists(): (staging/name).unlink()
                staging.rename(failed)
            elif published and output.exists() and any(output.iterdir()):
                output.rename(failed)
            else:
                failed.mkdir(parents=True,exist_ok=False)
            _write_new(failed/'failure.json',dict(status='incomplete',reason=str(exc),
                elapsed_seconds=time.monotonic()-started,qualification_performed=False,labels_published=False,**progress))
            if output.exists() and not any(output.iterdir()): output.rmdir()
        print(f'PID qualification: {exc}',file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
