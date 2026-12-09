"""Offline PAW-to-JSON conversion. Archived sources are used only here/tests.

Coordinates are quantized once to IEEE binary32 and serialized as exact decimal
values. Axis labels in PAW are reversed relative to its numerical X/Y pairs;
the modern format names the coordinates actually consumed by CUT_2D.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import struct


def convert_contour(path, region, species):
    lines = path.read_text().splitlines()
    labels = ('de_trf(1)', 'tof_trf(1)') if region == 'ow' else ('dedx_track(1)', 'eclusc_track(1)')
    if (len(lines) < 6 or lines[0].strip() != '# Paw Cut File V1.0'
            or not re.fullmatch(r'CUT\s+\d+\s+GRAF', lines[1].strip())
            or lines[2].strip() != '2' or tuple(s.strip() for s in lines[3:5]) != labels):
        raise ValueError(f'Invalid PAW contour header: {path}')
    count = int(lines[5])
    if not 3 <= count <= 100 or any(s.strip() for s in lines[6+count:]) or len(lines) < 6+count:
        raise ValueError(f'Invalid PAW contour size: {path}')
    points = []
    for line in lines[6:6+count]:
        tokens = line.split()
        if len(tokens) != 2:
            raise ValueError(f'Invalid PAW coordinate pair: {path}')
        pair = [struct.unpack('!f', struct.pack('!f', float(token)))[0] for token in tokens]
        if not all(math.isfinite(value) for value in pair):
            raise ValueError(f'Nonfinite PAW coordinate: {path}')
        points.append(pair)
    if min(x for x, _ in points) == max(x for x, _ in points):
        raise ValueError(f'Degenerate PAW contour: {path}')
    return dict(format='graal-pid-contour', schema=1, profile=f'{species}_{region}_sim',
                coordinates=dict(x=dict(observable=labels[1], unit='ns' if region == 'ow' else 'GeV'),
                                 y=dict(observable=labels[0], unit='MeV')), points=points)


def convert(archive, output):
    archive, output = Path(archive), Path(output)
    payloads = {}
    for region, classifier in (('ow', 'forw'), ('bgo', 'centr')):
        for species in ('proton', 'pion'):
            name = f'{species}_{region}_sim'
            sources = [f'cut/{name}.cut', 'src/cut_2d.F', f'src/check_cut_2d_{region}.F',
                       f'src/track_{classifier}_classify.F', 'src/define_cut_2d.F', 'include/out_cut2d.inc']
            if region == 'bgo':
                sources.append('include/etadeu_const.inc')
            value = convert_contour(archive/sources[0], region, species)
            value['reference_sources'] = [dict(path=p, sha256=hashlib.sha256((archive/p).read_bytes()).hexdigest())
                                          for p in sources]
            payloads[name+'.json'] = json.dumps(value, indent=2, allow_nan=False) + '\n'
    # Validate all inputs before creating a new bundle. Never overwrite one.
    output.mkdir(parents=True, exist_ok=False)
    for name, text in payloads.items():
        (output/name).write_text(text)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    convert(args.archive, args.output)
