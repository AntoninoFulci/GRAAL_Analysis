#!/usr/bin/env python3
"""Export source-bound measured clusters without dropping retained events."""
import argparse
import json

from bdt_training.dataset.stage2_clusters import export_clusters


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True, help='schema-1 source manifest with SHA-256-bound inputs')
    parser.add_argument('--output', required=True, help='fresh directory for NPZ and provenance/completeness JSON')
    args = parser.parse_args(argv)
    receipt = export_clusters(args.manifest, args.output)
    print(json.dumps(receipt, sort_keys=True, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
