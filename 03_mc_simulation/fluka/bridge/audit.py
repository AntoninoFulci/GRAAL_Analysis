"""Reconcile native FLUKA region scores with the compact ROOT response."""
import csv
import json
from pathlib import Path
import re

import numpy as np
import uproot


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit(directory, *, histories, seed):
    directory = Path(directory)
    with (directory / 'map.csv').open() as stream:
        regions = list(csv.DictReader(stream))
    output = (directory / 'transport001.out').read_text()
    errors = (directory / 'transport001.err').read_text()
    require('End of FLUKA' in output and 'FULLY ANALOGUE RUN' in output,
            'Missing normal analogue FLUKA completion')
    initialized = re.search(r'^\s*FLRM64 INITIALIZED.*?\s(\d+)\s*$', output, re.M)
    require(initialized is not None and int(initialized[1]) == seed, 'Native seed mismatch')
    ref = {}
    require('ALL-PART Star Density' in output, 'Missing native regional score table')
    for line in output.split('ALL-PART Star Density', 1)[1].splitlines():
        columns = line.split()
        if len(columns) != 7:
            continue
        try:
            idx = int(columns[0])
            qty, energy = (float(columns[i].replace('D', 'E')) for i in (2, 5))
        except ValueError:
            continue
        require(columns[1] not in ref, 'Duplicate native region score')
        ref[columns[1]] = (idx, qty * energy)
        if len(ref) == len(regions):
            break
    require(len(ref) == len(regions), 'Incomplete native regional score table')
    with uproot.open(directory / 'transport001_dump.root') as native, uproot.open(directory / 'transport.root') as compact:
        n = native['Source'].num_entries
        require(n == histories * 5, 'Expected proton plus four photons per eta_pi0 origin')
        require(np.all(native['Source']['Weight'].array(library='np') == 1), 'Non-unit primary weights')
        ledger = native['GraalLedger'].arrays(library='np')
        require(np.array_equal(ledger['Origin'], np.arange(histories)) and np.all(ledger['Closed']),
                'Missing, reordered or aborted origins')
        summary = json.loads(str(compact['summary']))
        require(summary['events'] == summary['attempted_events'] == histories and summary['aborted'] == 0,
                'Compact event count mismatch')
        sums = np.zeros(max(int(row['region_id']) for row in regions) + 1)
        for part in native['GraalCallbacks'].iterate(['Region', 'Deposit'], library='np'):
            sums += np.bincount(part['Region'], weights=part['Deposit'], minlength=len(sums))
        deposited = compact['events']['total_edep_MeV'].array(library='np')
        require(np.isclose(sums.sum() * 1000, deposited.sum(), rtol=1e-12), 'Compact deposit mismatch')
        bgo = compact['bgo_hits']['edep_MeV'].array(library='np')
        bgo_score = sum(sums[int(row['region_id'])] for row in regions if row['subsystem'] == 'bgo')
        require(np.isclose(bgo_score * 1000, bgo.sum(), rtol=1e-12), 'BGO sum mismatch')
    deltas = []
    for row in regions:
        idx, expected = ref[row['region_name']]
        require(idx == int(row['region_id']), 'Native region ordinal mismatch')
        if row['region_name'] != 'BLKHOLE':
            deltas.append(abs(sums[idx] - expected * n))
    tolerance = max(1e-8, n * 1e-10)  # Native printed regional table has finite precision.
    require(np.isfinite(deltas).all() and max(deltas) <= tolerance, 'Native/callback regional energy mismatch')
    return dict(events=histories, primaries=n, aborted=0, seed=seed,
                geometry_errors=errors.count('Geofar: Particle'),
                geometry_recoveries=errors.count('We succeeded in saving the particle'),
                max_material_region_delta_GeV=max(deltas), tolerance_GeV=tolerance,
                blackhole_escape_GeV=ref['BLKHOLE'][1] * n,
                discarded_energy_diagnostic=next(line.strip() for line in output.splitlines() if 'GeV particles discarded' in line),
                missing_energy_diagnostic=next(line.strip() for line in output.splitlines() if 'GeV missing' in line),
                physics_validation=False)
