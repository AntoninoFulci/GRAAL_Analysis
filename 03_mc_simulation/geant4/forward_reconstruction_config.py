"""Explicit selected26 measured-forward reconstruction profile.

IDRUN is a caller-supplied source condition, independent of both calibration
run selectors and the G4 event key. No default simulation IDRUN is inferred.
"""
import json
from mc_simulation.geant4.response_data import load_profile, verify_sources
import os
from pathlib import Path
import tempfile

GEOMETRY_RECORDS={'zp1_cm':(86,'ZP1'),'zp2_cm':(87,'ZP2'),'zp3_cm':(165,'ZP3')}


def read_selected26_forward_reconstruction(data_directory, *, source_run):
    if type(source_run) is not int or not 0 <= source_run <= 65535:
        raise ValueError('source_run must be an explicitly supplied unsigned16 source IDRUN')
    config = load_profile('forward_reconstruction', data_directory)
    config['reconstruction']['source_run'] = source_run
    return config


def write_forward_reconstruction_config(data_directory, output_root, *, source_run):
    """Publish fresh response+reconstruction tables with reviewable metadata."""
    import numpy as np
    import uproot
    output=Path(output_root)
    if output.exists() or output.is_symlink():raise FileExistsError(output)
    config=read_selected26_forward_reconstruction(data_directory,source_run=source_run)
    fd,name=tempfile.mkstemp(prefix=f'.{output.name}.',suffix='.partial',dir=output.parent);os.close(fd);partial=Path(name)
    try:
        with uproot.recreate(partial,compression=uproot.ZSTD(5)) as root:
            def table(name,values):
                tree=root.mktree(name,{k:'float32' for k in values});tree.extend({k:np.asarray(v,dtype='float32') for k,v in values.items()})
            table('wall',config['wall'])
            table('shower',{k:v for k,v in config['shower'].items() if k!='ay'})
            table('simulation_rw',{k:v for k,v in config['simulation_rw'].items() if k!='ay'})
            table('scalars',{'shower_ay':[config['shower']['ay']],'simulation_rw_ay':[config['simulation_rw']['ay']]})
            for key,values in config['attenuation'].items():table(key,{'coefficient':values})
            types={k:'float32' for k in GEOMETRY_RECORDS};types.update(source_run='int32',rf_bunch='int32',simulation='bool')
            root.mktree('reconstruction',types).extend({k:np.asarray([v],dtype=types[k]) for k,v in config['reconstruction'].items()})
            root['metadata']=json.dumps(config,sort_keys=True,allow_nan=False)
        with partial.open('rb') as stream:os.fsync(stream.fileno())
        verify_sources(config)
        os.link(partial,output)
    finally:partial.unlink(missing_ok=True)
    return config
