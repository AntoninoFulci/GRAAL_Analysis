"""Audit full generated cohorts and h85 source joins; write manifest without copying ROOTs."""
from pathlib import Path
import argparse, hashlib, json
import numpy as np
import uproot
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]

def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def md(p, key='metadata'):
    with uproot.open(p) as f:
        o = f[key]
        return json.loads(o.member('fTitle') if o.classname == 'TNamed' else str(o))

def arrays(p, key, fields=None):
    with uproot.open(p) as f:
        return f[key].arrays(fields, library='np')

def validate_selected_source(files, entries, expected):
    if len(files) != len(entries):
        raise RuntimeError('selected source column length mismatch')
    if len(entries) and set(map(str, files)) != {str(expected)}:
        raise RuntimeError('selected source mismatch')


def cohort(b, observed, channel, period, run):
    b = b.resolve()
    observed = observed.resolve()
    paths = {'observed': observed, 'h70': b / 'h70/raw' / period / f'run{run}.root', 'h70_ledger': b / 'h70/ledger.root', 'h70_provenance': b / 'h70/provenance.root', 'beam_ledger': (b / 'beam.root').resolve(strict=True), 'transport': b / 'transport/events/transport.root'}
    hashes = {k: sha(p) for k, p in paths.items()}
    beam = md(paths['beam_ledger'])
    hp = md(paths['h70_provenance'])
    cfg = hp['configuration']
    if cfg['period'] != period or cfg['acquisition_run'] != run or cfg['response_source']['run'] != 1321 or cfg['response_source']['period'] != '1998_uv':
        raise RuntimeError('h70 acquisition or response-source identity mismatch')
    hm = md(paths['h70_ledger'])
    pp = md(observed, 'preanalysis_provenance')
    native = md(paths['transport'], 'summary')
    identity = beam['source_identity']
    n = identity['events']
    if not (identity['channel'] == channel and identity['source_events'] == n):
        raise RuntimeError('audit check failed at source line 22')
    source = Path(identity['source'])
    if not sha(source) == identity['source_sha256']:
        raise RuntimeError('audit check failed at source line 23')
    if not (native['events'] == native['attempted_events'] == n and native['aborted'] == 0):
        raise RuntimeError('audit check failed at source line 24')
    if not (native['storage_mode'] == 'compact' and native['hit_schema_version'] == 3):
        raise RuntimeError('audit check failed at source line 25')
    if not (beam['events'] == beam['exported_events'] == n and beam['source_events'] == n):
        raise RuntimeError('audit check failed at source line 26')
    if not beam['transport_sha256'] == hashes['transport']:
        raise RuntimeError('audit check failed at source line 27')
    if not sha(beam['truth_path']) == beam['truth_sha256']:
        raise RuntimeError('audit check failed at source line 28')
    for role in ['h70', 'h70_ledger']:
        if not hp['output_sha256'][str(paths[role].relative_to(b / 'h70'))] == hashes[role]:
            raise RuntimeError('audit check failed at source line 29')
    if not hm['generation_ledger_sha256'] == hashes['beam_ledger']:
        raise RuntimeError('audit check failed at source line 30')
    if not hp['input_sha256'][str(paths['beam_ledger'])] == hashes['beam_ledger']:
        raise RuntimeError('audit check failed at source line 31')
    if not hp['configuration']['generation_ledger_sha256'] == hashes['beam_ledger']:
        raise RuntimeError('audit check failed at source line 32')
    if not any((row['path'] == str(paths['h70']) and row['sha256'] == hashes['h70'] for row in pp['inputs'])):
        raise RuntimeError('audit check failed at source line 33')
    if not pp['central_pid_policy']['name'] == 'legacy_mc_etadeu_bgo':
        raise RuntimeError('audit check failed at source line 34')
    if not pp['forward_pid_policy']['name'] == 'legacy_mc_etadeu_ow':
        raise RuntimeError('audit check failed at source line 35')
    led = arrays(paths['h70_ledger'], 'h70_events')
    bl = arrays(paths['beam_ledger'], 'beam_events')
    tr = arrays(paths['transport'], 'events', ['event', 'aborted'])
    if not len(led['event']) == len(bl['event']) == len(tr['event']) == n:
        raise RuntimeError('audit check failed at source line 37')
    for a in [led, bl]:
        if not np.array_equal(a['source_entry'], np.arange(n)):
            raise RuntimeError('audit check failed at source line 39')
        if not np.array_equal(a['event'], tr['event']):
            raise RuntimeError('audit check failed at source line 40')
        if not np.all(a['generation_weight'] == 1):
            raise RuntimeError('audit check failed at source line 41')
    if not not np.any(tr['aborted']):
        raise RuntimeError('audit check failed at source line 42')
    valid = led['h70_entry'] >= 0
    h70entries = led['h70_entry'][valid]
    if not np.array_equal(np.sort(h70entries), np.arange(len(h70entries))):
        raise RuntimeError('audit check failed at source line 45')
    obs = arrays(observed, 'h85', ['RawSourceFile', 'RawSourceEntry'])
    if not len(set(zip(map(str, obs['RawSourceFile']), map(int, obs['RawSourceEntry'])))) == len(obs['RawSourceEntry']):
        raise RuntimeError('audit check failed at source line 47')
    validate_selected_source(obs['RawSourceFile'], obs['RawSourceEntry'], paths['h70'])
    if not (np.all(obs['RawSourceEntry'] >= 0) and np.all(obs['RawSourceEntry'] < len(h70entries))):
        raise RuntimeError('audit check failed at source line 49')
    map_to_origin = np.full(len(h70entries), -1, dtype=np.int64)
    map_to_origin[h70entries] = led['source_entry'][valid]
    origins = map_to_origin[obs['RawSourceEntry']]
    if not (np.all(origins >= 0) and len(np.unique(origins)) == len(origins)):
        raise RuntimeError('audit check failed at source line 51')
    with uproot.open(source) as f:
        if not f['mc'].num_entries == identity['source_events']:
            raise RuntimeError('audit check failed at source line 52')
    proof = {'status': 'audited_complete_cohort', 'channel': channel, 'generated_origins': n, 'h70_rows': len(h70entries), 'h85_rows': len(origins), 'original_truth_sha256': identity['source_sha256'], 'original_truth': str(source), 'canonical_identity': 'original_truth_SHA256:entry', 'native_aborted': native['aborted'], 'native_seed': native['seed'], 'native_threads': native['threads'], 'beam_window_gev': identity['beam_window_GeV'], 'pid_policy_names': [pp['central_pid_policy']['name'], pp['forward_pid_policy']['name']]}
    return ({k: {'path': str(p), 'sha256': hashes[k]} for k, p in paths.items()}, proof)
