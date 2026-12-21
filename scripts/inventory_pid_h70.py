#!/usr/bin/env python3
"""Inventory raw h70 files against the run catalog and whole-run quality policy.

File size and nanosecond mtime are provisional identity, not content hashes.
Use --hash-period PERIOD to SHA-256 files only in a selected acquisition period.
Idrun checks sample the first and last entries and do not certify every entry.
"""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

# ROOT leaf types and dimensions in RawTrackContract.h, plus the event ID.
# Units are assumed from the established source contract; ROOT leaves do not certify units.
FIELDS = {
    'Idrun': ('uint32_t', None), 'Idevt': ('uint32_t', None), 'Ipol': ('uint8_t', None),
    'Ncstrip': ('int32_t', None), 'Eg_tag_strip': ('float[]', 'Ncstrip'),
    'Xstrip': ('float[]', 'Ncstrip'), 'Nass_3': ('int32_t', None),
    'Nparf': ('int32_t', None), 'N_traf': ('int32_t', None),
    'Nparf_strange': ('uint8_t', None), 'Itipo_track': ('int32_t[]', 'Nass_3'),
    'Index_trf': ('uint8_t[]', 'Nparf'), 'Iass_trf': ('uint8_t[]', 'N_traf'),
    **{n: ('float[]', 'Nass_3') for n in ('Eclusc_track', 'Dedx_track',
         'T_bar_track', 'Thet_centr_track', 'Phi_centr_track')},
    **{n: ('float[]', 'Nparf') for n in ('De_trf', 'Tof_trf', 'Theta_trf', 'Phi_trf')},
}
REQUIRED_BRANCHES = tuple(FIELDS)
ROLES = {1321: 'training', 1324: 'tuning', 1325: 'calibration',
         1326: 'calibration', 1328: 'test', 1329: 'test', 1322: 'excluded'}
RUN_FILE = re.compile(r'^run([0-9]+)\.root$')


def check_schema(tree):
    branches, errors = {}, []
    for name, (expected_type, expected_count) in FIELDS.items():
        if name not in tree:
            errors.append('missing branch: ' + name)
            continue
        branch = tree[name]
        typename = str(branch.typename)
        count = getattr(branch.count_branch, 'name', None)
        leaves = branch.member('fLeaves')
        length = int(leaves[0].member('fLen')) if len(leaves) == 1 else None
        branches[name] = {'typename': typename, 'count': count, 'static_length': length}
        if (typename, count, length) != (expected_type, expected_count, 1):
            errors.append(f'incompatible branch {name}: type={typename}, count={count}, static_length={length}; expected {expected_type}, {expected_count}, 1')
    return branches, errors


def read_root_header(path):
    import uproot
    with uproot.open(path) as root:
        kind = 'data'
        metadata_mode = None
        if 'metadata' in root:
            marker = root['metadata']
            if marker.classname != 'TObjString':
                raise ValueError('invalid h70 metadata class: ' + marker.classname)
            metadata = json.loads(str(marker))
            if not isinstance(metadata, dict):
                raise ValueError('invalid h70 metadata: expected JSON object')
            metadata_mode = metadata.get('mode', '')
            if not isinstance(metadata_mode, str):
                raise ValueError('invalid h70 metadata mode: expected string')
            if metadata_mode == 'measured_h70_diagnostic':
                kind = 'geant4_mc'
        tree = root['h70']
        branches, errors = check_schema(tree)
        entries = int(tree.num_entries)
        if entries == 0:
            errors.append('empty h70 tree')
        sample = []
        if entries and 'Idrun' in branches and not any('Idrun' in error for error in errors):
            for entry in sorted({0, entries - 1}):
                values = tree['Idrun'].array(entry_start=entry, entry_stop=entry + 1, library='np')
                sample.append({'entry': entry, 'run': int(values[0])})
        return {'entries': entries, 'uuid': str(root.file.uuid), 'branches': branches,
                'source_kind': kind, 'metadata_mode': metadata_mode,
                'idrun_samples': sample, 'errors': errors}


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def inventory(raw_root, catalog, quality, *, read_header=read_root_header, hash_period=None):
    raw_root = Path(raw_root)
    if not raw_root.is_dir():
        raise ValueError('raw root is not a directory: ' + str(raw_root))
    catalog_before, quality_before = sha256(Path(catalog)), sha256(Path(quality))
    with Path(catalog).open(newline='') as stream:
        records = list(csv.DictReader(stream))
    indexed = {}
    for record in records:
        if not record.get('source_period') or not record.get('target') or not record.get('beam_type'):
            raise ValueError('malformed catalog row: missing period, target or beam')
        key = (record['source_period'], int(record['run_number']))
        if key in indexed:
            raise ValueError('duplicate catalog key: ' + str(key))
        indexed[key] = record
    with Path(quality).open() as stream:
        excluded = {(str(x['period']), int(x['run'])) for x in json.load(stream)['excluded_runs']}
    observed = {}
    for period in sorted(raw_root.iterdir()):
        if not period.is_dir():
            continue
        for path in sorted(period.glob('run*.root')):
            match = RUN_FILE.fullmatch(path.name)
            if match:
                key = (period.name, int(match.group(1)))
                if key in observed:
                    raise ValueError('duplicate raw run key: ' + str(key))
                observed[key] = path
    rows = []
    for period, run in sorted(set(indexed) | set(observed)):
        key = (period, run)
        record, path = indexed.get(key), observed.get(key)
        issues = []
        target = record.get('target') if record else None
        beam = record.get('beam_type') if record else None
        if record is None:
            issues.append('not_in_catalog')
        else:
            if target != 'P':
                issues.append('unsupported_target' if target == 'D' else 'unknown_target')
            if beam not in ('UV', 'VIS'):
                issues.append('unsupported_beam')
        if key in excluded:
            issues.append('quality_excluded')
        row = {'period': period, 'run': run, 'target': target, 'beam_type': beam,
               'split_role': ROLES.get(run) if period == '1998_uv' else None,
               'path': str(path.absolute()) if path else None, 'issues': issues}
        if path is None:
            issues.append('missing_file')
        else:
            try:
                before = path.stat()
                row.update(size_bytes=before.st_size, mtime_ns=before.st_mtime_ns,
                           identity_strength='stat_provisional')
                header = read_header(path)
                row['header'] = header
                if header.get('errors'):
                    issues.append('schema_error')
                if header.get('entries') == 0:
                    issues.append('empty_h70')
                if header.get('source_kind') == 'geant4_mc':
                    issues.append('mc_not_measured_data')
                if any(item['run'] != run for item in header.get('idrun_samples', [])):
                    issues.append('sampled_idrun_mismatch')
                if hash_period == period:
                    row['sha256'] = sha256(path)
                    row['identity_strength'] = 'sha256'
                after = path.stat()
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    issues.append('file_changed_during_inventory')
            except Exception as exc:
                row['read_error'] = f'{type(exc).__name__}: {exc}'
                issues.append('read_error')
        row['eligible'] = not issues
        rows.append(row)
    catalog_after, quality_after = sha256(Path(catalog)), sha256(Path(quality))
    if (catalog_before, quality_before) != (catalog_after, quality_after):
        raise ValueError('catalog or quality policy changed during inventory')
    return {'schema_version': 1, 'catalog_sha256_before': catalog_before,
            'catalog_sha256_after': catalog_after, 'quality_sha256_before': quality_before,
            'quality_sha256_after': quality_after, 'generated_utc': datetime.now(timezone.utc).isoformat(),
            'raw_root': str(raw_root.absolute()), 'catalog': str(Path(catalog).absolute()),
            'quality': str(Path(quality).absolute()), 'hash_period': hash_period,
            'identity_note': 'Size and mtime are provisional; Idrun samples are not exhaustive.',
            'units_note': 'Units follow the established raw-branch contract and are not verified from ROOT headers.',
            'files': rows}


def write_output(path, result):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write('\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw-root', type=Path, required=True)
    parser.add_argument('--catalog', type=Path, required=True)
    parser.add_argument('--quality', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--hash-period', help='Hash only files in this period; default is no content hashing')
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    result = inventory(args.raw_root, args.catalog, args.quality, hash_period=args.hash_period)
    write_output(args.output, result)
    print(f"Inventoried {len(result['files'])} catalog/observed entries to {args.output}")


if __name__ == '__main__':
    main()
