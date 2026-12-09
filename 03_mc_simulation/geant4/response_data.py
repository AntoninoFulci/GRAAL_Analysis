"""Versioned detector reference data; archived sources are documentary only."""
import hashlib
import json
import math
from pathlib import Path
import re

DEFAULT_DATA = Path(__file__).resolve().parents[2] / 'data/geant4_response/selected26_legacy09_v1'


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON key: {key}')
        result[key] = value
    return result


def _float(token):
    value = float(token)
    if not math.isfinite(value):
        raise ValueError('Nonfinite JSON number')
    return value


def _constant(token):
    raise ValueError(f'Invalid JSON constant: {token}')


def read_json(payload):
    return json.loads(payload, object_pairs_hook=_object, parse_float=_float,
                      parse_constant=_constant)


def _read(directory, name):
    path = directory / name
    if path.resolve().parent != directory:
        raise ValueError(f'Profile outside bundle (symlink): {path}')
    payload = path.read_bytes()
    return read_json(payload), dict(path=str(path), sha256=hashlib.sha256(payload).hexdigest())


def load_profile(name, data_directory=DEFAULT_DATA):
    """Load a fresh profile, pinning exactly the bytes parsed for provenance."""
    if not isinstance(name, str) or not re.fullmatch(r'[a-z0-9_]+', name):
        raise ValueError('Invalid bundle profile name')
    directory = Path(data_directory).resolve(strict=True)
    manifest, manifest_source = _read(directory, 'manifest.json')
    if (not isinstance(manifest, dict) or manifest.get('format') != 'graal-response-data'
            or type(manifest.get('schema')) is not int or manifest['schema'] != 1
            or not isinstance(manifest.get('bundle_id'), str) or not manifest['bundle_id']
            or not isinstance(manifest.get('profiles'), dict)):
        raise ValueError('Unsupported response data bundle manifest')
    digest = manifest['profiles'].get(name)
    if not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest):
        raise ValueError(f'Unlisted or invalid bundle profile: {name}')
    profile, profile_source = _read(directory, name + '.json')
    if profile_source['sha256'] != digest:
        raise ValueError(f'Profile SHA256 mismatch: {name}')
    if (not isinstance(profile, dict) or type(profile.get('schema')) is not int
            or profile['schema'] != 1 or profile.get('profile') != name
            or not isinstance(profile.get('data'), dict)
            or not isinstance(profile.get('reference_sources'), list)):
        raise ValueError(f'Invalid response profile: {name}')
    config = profile['data']
    if any(key in config for key in ('sources', 'reference_sources', 'configuration_bundle')):
        raise ValueError('Reserved provenance field in profile data')
    for source in profile['reference_sources']:
        if (not isinstance(source, dict) or not isinstance(source.get('path'), str)
                or not isinstance(source.get('sha256'), str)
                or not re.fullmatch('[0-9a-f]{64}', source.get('sha256', ''))):
            raise ValueError('Invalid documentary reference identity')
    config.update(sources=[manifest_source, profile_source],
                  reference_sources=profile['reference_sources'],
                  configuration_bundle=dict(id=manifest['bundle_id'], profile=name,
                                            manifest_sha256=manifest_source['sha256']))
    return config


def verify_sources(config):
    """Reject modification of actual modern inputs before publication."""
    for source in config['sources']:
        if hashlib.sha256(Path(source['path']).read_bytes()).hexdigest() != source['sha256']:
            raise RuntimeError(f"Configuration source changed: {source['path']}")


def validate_configuration(config):
    """Reject old ROOT configs before any archived source can be opened."""
    bundle = config.get('configuration_bundle')
    if not isinstance(bundle, dict):
        raise ValueError('Archived configuration: regenerate with bgo_config --from-config; '
                         'original declared initialization will be preserved')
    sources = config.get('sources')
    if not isinstance(sources, list) or len(sources) != 2:
        raise ValueError('Invalid modern configuration sources')
    current = load_profile(bundle.get('profile'), Path(sources[0]['path']).parent)
    if current['sources'] != sources or current['configuration_bundle'] != bundle:
        raise ValueError('Modern configuration bundle identity mismatch')
    verify_sources(config)
