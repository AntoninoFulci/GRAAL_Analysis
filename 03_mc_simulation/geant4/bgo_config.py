"""Explicit initialized LSIMUL BGO/barrel reconstruction configuration.

Runtime STHRES/CTHRES/ABGIU and CA RCNT/TDE are never guessed. Measured ADC
scales belong to legacy09 response, independently of selected26 geometry.
"""
import json
from mc_simulation.geant4.response_data import load_profile, verify_sources
import math
import os
from pathlib import Path
import struct
import tempfile


SCALE_RECORDS={
    'bgo_adc_channels':(2,'SCBGO'), 'bgo_adc_fullscale_gev':(3,'VSCBGO'),
    'barrel_adc_channels':(40,'SCDEB'), 'barrel_adc_fullscale_gev':(41,'VSCDEB'),
    'barrel_tdc_channels':(152,'SDETOF'), 'barrel_tdc_fullscale_seconds':(153,'VDETOF')}


def _real(value):
    if isinstance(value,bool): raise ValueError('Boolean is not a REAL parameter')
    if isinstance(value,str): value=value.replace('D','E').replace('d','e')
    try: value=struct.unpack('f',struct.pack('f',float(value)))[0]
    except (OverflowError,ValueError,TypeError,struct.error) as error:
        raise ValueError('Parameter outside binary32 domain') from error
    if not math.isfinite(value): raise ValueError('Nonfinite binary32 parameter')
    return value


def source_selected26_xba1(data_directory):
    return load_profile('xba1', data_directory)['values']


def read_modern_prean_profile(data_directory, *, enable_sp=True):
    """Load named initialization, including the converted declared environment.

    This profile preserves the exact supplied 2026-11-10 environment evidence.
    Different initializations must use read_bgo_config with explicit parameters.
    """
    if type(enable_sp) is not bool:
        raise ValueError('enable_sp must be boolean')
    config = load_profile('bgo_modern', data_directory)
    config['scalars']['enable_sp'] = enable_sp
    config['baseline'][1] = 'GRAAL_BGO_SP' if enable_sp else 'NO_GRAAL_BGO_SP'
    return config


def read_bgo_config(data_directory, *, crystal_threshold, cluster_threshold,
                    barrel_energy_threshold_mev, ca_rcnt, ca_tde, xba1,
                    initialization_claim, enable_sp=True):
    """Modern tables plus explicitly declared initialization; no guessed defaults."""
    if not isinstance(initialization_claim, str) or not initialization_claim.strip():
        raise ValueError('Explicit initialization_claim is required')
    if type(enable_sp) is not bool:
        raise ValueError('enable_sp must be boolean')
    scalars = {key: _real(value) for key,value in dict(crystal_threshold=crystal_threshold,
        cluster_threshold=cluster_threshold, barrel_energy_threshold_mev=barrel_energy_threshold_mev,
        ca_rcnt=ca_rcnt, ca_tde=ca_tde).items()}
    if any(scalars[k] < 0 for k in ('crystal_threshold','cluster_threshold','barrel_energy_threshold_mev')):
        raise ValueError('Thresholds must be nonnegative')
    attenuation = [_real(v) for v in xba1]
    if len(attenuation) != 32:
        raise ValueError('Exactly 32 explicit XBA1 values required')
    config = load_profile('bgo', data_directory)
    config['scalars'].update(scalars, enable_sp=enable_sp)
    config['phi']['xba1'] = attenuation
    config['initialization_claim'] = initialization_claim
    config['baseline'] = ['LSIMUL', 'GRAAL_BGO_SP' if enable_sp else 'NO_GRAAL_BGO_SP', 'April1998_energy_correction']
    return config


def write_bgo_config(data_directory,output_root,**settings):
    """Write fresh typed config, atomically; never replace an existing file."""
    output=Path(output_root)
    if output.exists() or output.is_symlink(): raise FileExistsError(output)
    return _write_config(output,read_bgo_config(data_directory,**settings))


def write_modern_prean_profile(data_directory, output_root, *, enable_sp=True):
    return _write_config(Path(output_root), read_modern_prean_profile(data_directory, enable_sp=enable_sp))


def _write_config(output,config):
    import numpy as np
    import uproot
    if output.exists() or output.is_symlink(): raise FileExistsError(output)
    fd,name=tempfile.mkstemp(prefix=f'.{output.name}.',suffix='.partial',dir=output.parent)
    os.close(fd); partial=Path(name)
    try:
        with uproot.recreate(partial,compression=uproot.ZSTD(5)) as root:
            types={key:('bool' if key=='enable_sp' else 'float32') for key in config['scalars']}
            root.mktree('scalars',types).extend({key:np.asarray([value],dtype=types[key]) for key,value in config['scalars'].items()})
            for name in ('theta','phi','corrections'):
                types={key:('int32' if key=='index' else 'float32') for key in config[name]}
                root.mktree(name,types).extend({key:np.asarray(value,dtype=types[key]) for key,value in config[name].items()})
            root['metadata']=json.dumps(config,sort_keys=True,allow_nan=False)
        with partial.open('rb') as stream: os.fsync(stream.fileno())
        verify_sources(config)
        os.link(partial,output)
    finally: partial.unlink(missing_ok=True)
    return config


def migrate_config(source, output, data_directory):
    """Regenerate an archived ROOT config without reopening any old reference.

    The declared initialization and every typed numerical table must agree.
    Neither the original ROOT file nor its referenced archive is modified.
    """
    import hashlib
    import numpy as np
    import uproot
    source, output = Path(source).resolve(strict=True), Path(output)
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    payload_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    with uproot.open(source) as root:
        old = json.loads(str(root['metadata']))
        if old.get('mode') != 'selected26_central_reconstruction_diagnostic':
            raise ValueError('Unsupported central configuration mode')
        settings = {key: old['scalars'][key] for key in ('crystal_threshold', 'cluster_threshold',
                    'barrel_energy_threshold_mev', 'ca_rcnt', 'ca_tde', 'enable_sp')}
        config = read_bgo_config(data_directory, **settings, xba1=old['phi']['xba1'],
                                 initialization_claim=old['initialization_claim'])
        for name in ('scalars', 'theta', 'phi', 'corrections'):
            arrays = root[name].arrays(library='np')
            if set(arrays) != set(config[name]):
                raise ValueError(f'Configuration table fields differ: {name}')
            for key, actual in arrays.items():
                expected_type = np.dtype('bool' if key == 'enable_sp' else
                                         ('int32' if key == 'index' else 'float32'))
                if actual.dtype != expected_type:
                    raise ValueError(f'Configuration table type differs: {name}.{key}')
                values = config[name][key] if name != 'scalars' else [config[name][key]]
                if not np.array_equal(actual, np.asarray(values, dtype=actual.dtype)):
                    raise ValueError(f'Configuration values differ: {name}.{key}')
        for key in ('modern_initialization', 'initialization_policy'):
            if key in old:
                config[key] = old[key]
    config['migration_reference'] = dict(path=str(source), sha256=payload_hash,
                                         policy='declared initialization and exact typed tables preserved')
    if hashlib.sha256(source.read_bytes()).hexdigest() != payload_hash:
        raise RuntimeError('Original ROOT configuration changed during conversion')
    return _write_config(output, config)


if __name__ == '__main__':
    import argparse
    from mc_simulation.geant4.response_data import DEFAULT_DATA
    parser = argparse.ArgumentParser(description='Regenerate BGO ROOT configuration from modern tables')
    parser.add_argument('--from-config', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--response-data', type=Path, default=DEFAULT_DATA)
    args = parser.parse_args()
    migrate_config(args.from_config, args.output, args.response_data)
