"""One-time reference conversion: python -m mc_simulation.geant4.tests.reference_import.convert OUTPUT.

Original inputs are read only. Output must be a new directory. No timestamp or
host-specific path enters the bundle; repeat conversion produces identical bytes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from . import legacy_response, forward_config, forward_reconstruction_config
from . import cylinder_config, bgo_config, trigger, tagger

ROOT = Path(__file__).resolve().parents[4]
ARCHIVE = ROOT / 'docs/reference/fortran/prog'


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def profiles():
    data = ARCHIVE / 'data'
    result = {f'response09_{run}': legacy_response.read_legacy09_response(data, run)
              for run in (1321, 1324)}
    result.update(newplan=legacy_response.read_selected26_newplan(data),
                  cylinders=cylinder_config.read_selected26_cylinder(data),
                  forward=forward_config.read_selected26_forward(data),
                  forward_reconstruction=forward_reconstruction_config.read_selected26_forward_reconstruction(data, source_run=1321))
    result['forward_reconstruction']['reconstruction'].pop('source_run')
    modern = bgo_config.read_modern_prean_profile(data,
        environment_evidence=ROOT/'docs/reference/fortran/prean-environment-20261110.txt')
    result['bgo_modern'] = modern
    base = bgo_config.read_bgo_config(data, crystal_threshold=0, cluster_threshold=0,
        barrel_energy_threshold_mev=0, ca_rcnt=1, ca_tde=1, xba1=[1]*32,
        initialization_claim='offline conversion template')
    for key in ('crystal_threshold', 'cluster_threshold', 'barrel_energy_threshold_mev', 'ca_rcnt', 'ca_tde', 'enable_sp'):
        base['scalars'].pop(key)
    base['phi'].pop('xba1')
    base.pop('initialization_claim')
    base.pop('baseline')
    result['bgo'] = base
    result['xba1'] = dict(values=bgo_config.source_selected26_xba1(data),
                         sources=[dict(path=str(data/'base/data26.base'), sha256=sha256(data/'base/data26.base'))])
    for period in ('09', '26'):
        config = trigger.read_trigger_config(data, period, 1321)
        config.pop('historical_run')
        config['reference_database_sha256'] = config.pop('source_sha256')
        config['sources'] = [dict(path=config.pop('source_path'), sha256=config['reference_database_sha256'])]
        for item in ('trig.F', 'bgod.F', 'dedx.F', 'wall.F', 'constan.F'):
            path = ARCHIVE/'lagdig/src'/item
            config['sources'].append(dict(path=str(path), sha256=sha256(path)))
        config['units'] = dict(threshold_GeV='GeV')
        result['trigger'+period] = config
    config = tagger.read_config(1321)
    config.pop('acquisition_run'); config.pop('swap_odd_even')
    config['sources'] = [dict(path=p, sha256=h) for p,h in config['sources'].items()]
    histogram = ARCHIVE/'data/simul_beam/tag.hist'
    config['histogram_reference_sha256'] = sha256(histogram)
    config['sources'].append(dict(path=str(histogram), sha256=sha256(histogram)))
    result['tagger'] = config
    return result


def _portable(value):
    if isinstance(value, dict):
        return {key: _portable(item) for key,item in value.items()}
    if isinstance(value, list):
        return [_portable(item) for item in value]
    if isinstance(value, str) and value.startswith(str(ROOT)+'/'):
        return value[len(str(ROOT))+1:]
    return value


def convert(output):
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    configs = profiles()
    origins = {}
    for config in configs.values():
        config['sources'] = [dict(row) for row in config['sources']]
        for row in config['sources']:
            path = Path(row['path'])
            if not path.is_absolute():
                path = (ARCHIVE/'data'/path if path.parts[0] in ('base','calib_bgo','calib_barrel','calib_tag','calib_tof')
                        else ARCHIVE/path)
                if not path.exists():
                    path = ARCHIVE/'data'/row['path']
            if sha256(path) != row['sha256']:
                raise RuntimeError(f'Original changed during conversion: {path}')
            row['path'] = str(path.relative_to(ROOT))
            origins[row['path']] = row['sha256']
    output.parent.mkdir(parents=True, exist_ok=True)
    pending = Path(tempfile.mkdtemp(prefix='.'+output.name+'-', dir=output.parent))
    try:
        hashes = {}
        for name, config in configs.items():
            references = config.pop('sources')
            profile = dict(schema=1, profile=name, data=_portable(config), reference_sources=references)
            path = pending/(name+'.json')
            path.write_text(json.dumps(profile, indent=2, sort_keys=True, allow_nan=False)+'\n')
            hashes[name] = sha256(path)
        manifest = dict(format='graal-response-data', schema=1, bundle_id='selected26_legacy09_v1',
                        profiles=hashes, origin_sources=origins,
                        converter_sources={str(p.relative_to(ROOT)): sha256(p)
                                           for p in [*sorted(Path(__file__).parent.glob('*.py')),
                                                     ROOT/'03_mc_simulation/legacy_calibration.py']})
        (pending/'manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True)+'\n')
        for path, digest in origins.items():
            if sha256(ROOT/path) != digest:
                raise RuntimeError(f'Original changed before publication: {path}')
        # Reserve destination exclusively; never replace any existing bundle.
        output.mkdir()
        for path in pending.iterdir():
            path.rename(output/path.name)
    finally:
        shutil.rmtree(pending)
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    print(convert(parser.parse_args().output))
