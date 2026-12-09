"""Executable regression for the FLUKA adapter using an explicit callback fixture."""
import csv
import json
import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import uproot

from translate import CALLBACK, LEDGER, REGIONS, SOURCE, MAP_FIELDS, Tree, translate


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.dump = self.base / "dump.root"
        self.mapping = self.base / "map.csv"
        self.output = self.base / "transport.root"
        with self.mapping.open("w") as stream:
            out = csv.writer(stream)
            out.writerow(MAP_FIELDS)
            out.writerows([
                ("PASSIVE", 1, "", "", "", "", 0, "", "", "", "", ""),
                ("BGO1", 2, "bgo", 1, 1, "/LAGR:1/BGO:1", 1, "BGO", "legacy_scintillator", "BGO", 1, 1),
                ("CYL1", 3, "cyl_surface_1", 1, 1, "/LAGR:1/CYL1:1", 6, "CYL1", "chamber_surface", "AIR", 2, 2),
            ])

    def write_dump(self, *, closed=True, last_case=2, summary=True):
        def write(root, name, types, rows):
            tree = root.mktree(name, types)
            tree.extend({key: list(values) if types[key] == "string" else np.array(values, dtype=types[key])
                         for key, values in zip(types, zip(*rows))})

        with uproot.recreate(self.dump) as root:
            if summary:
                write(root, "RunSummary", {"TotEvents": "int32"}, [(2,)])
            root["GraalScoring"] = "graal_fluka_scoring_v1"
            write(root, "GraalRegions", REGIONS, [(1, "PASSIVE"), (2, "BGO1"), (3, "CYL1")])
            write(root, "GraalLedger", LEDGER, [(1, 42, True), (last_case, 105, closed)])
            write(root, "Source", SOURCE, [
                (1, 7, .5, .5, 1., 2., 3., 1., 0., 0., 1.),
                (1, 1, .1, .4446, 1., 2., 3., 0., 1., 0., 1.),
                (2, 7, .5, .5, 1., 2., 3., 0., 0., 1., 1.),
            ])
            write(root, "GraalCallbacks", CALLBACK, [
                (1, 1, 1, 1, 7, 0., 0., 1., 2., 3., 2., 2., 3., 2e-9),
                (1, 1, 1, 2, 7, 0., .025, 2., 2., 3., 3., 2., 3., 4e-9),
                (1, 2, 1, 2, 7, 0., .075, 3., 2., 3., 3., 2., 3., 3e-9),
                (1, 3, 2, 3, 1, 1., 0., 2., 3., 4., 2., 3., 4., 5e-9),
            ])

    def test_energy_time_cylinders_and_empty_event(self):
        self.write_dump()
        translate(self.dump, self.mapping, self.output, "1998_uv")
        with uproot.open(self.output) as root:
            self.assertEqual(root["events"]["event"].array().tolist(), [0, 1])
            self.assertEqual(root["events"]["hit_steps"].array().tolist(), [3, 0])
            self.assertEqual(root["origin_map"]["origin"].array().tolist(), [42, 105])
            self.assertEqual(root["events"]["bgo_edep_MeV"].array().tolist(), [100., 0.])
            self.assertEqual(root["bgo_hits"]["first_time_ns"].array().tolist(), [3.])
            self.assertEqual(root["detector_steps"]["pre_x_mm"].array().tolist(), [20.])
            self.assertEqual(root["detector_steps"]["edep_MeV"].array().tolist(), [0.])
            self.assertEqual(root["cylinder_step_context"]["callback_index"].array().tolist(), [3])
            self.assertEqual(root["cylinder_step_context"]["passive_epoch"].array().tolist(), [1])
            self.assertEqual(root["primaries"]["pdg"].array().tolist(), [22, 2212, 22])

    def test_abort_is_accounted_and_missing_close_is_not_published(self):
        self.write_dump(closed=False)
        translate(self.dump, self.mapping, self.output, "1998_uv")
        with uproot.open(self.output) as root:
            self.assertEqual(root["events"]["aborted"].array().tolist(), [0, 1])
        self.output.unlink()
        self.write_dump(summary=False)
        with self.assertRaises(ValueError):
            translate(self.dump, self.mapping, self.output, "1998_uv")
        self.assertFalse(self.output.exists())

    def test_autosave_checkpoints_publish_one_complete_cycle(self):
        self.write_dump()
        original_fill = Tree.fill

        def checkpoint_fill(table, *values):
            if table.tree.GetName() == "primaries":
                # Trigger Fill's automatic checkpoint path without a 300 MB fixture.
                table.tree.SetAutoFlush(1)
                table.tree.SetAutoSave(-1)
            original_fill(table, *values)

        with patch.object(Tree, "fill", checkpoint_fill):
            translate(self.dump, self.mapping, self.output, "1998_uv")
        with uproot.open(self.output) as root:
            names = [key.rsplit(";", 1)[0] for key in root.keys(cycle=True)]
            self.assertEqual(len(names), len(set(names)))
            self.assertEqual(root["primaries"]["event"].array().tolist(), [0, 0, 1])
            self.assertEqual(root["primaries"]["pdg"].array().tolist(), [22, 2212, 22])

    def test_swapped_region_ids_are_rejected(self):
        self.write_dump()
        self.mapping.write_text(self.mapping.read_text().replace("BGO1,2,", "WRONG,2,"))
        with self.assertRaisesRegex(ValueError, "region inventory disagree"):
            translate(self.dump, self.mapping, self.output, "1998_uv")
        self.assertFalse(self.output.exists())

    def test_orphan_source_is_rejected(self):
        self.write_dump(last_case=3)
        with self.assertRaises(ValueError):
            translate(self.dump, self.mapping, self.output, "1998_uv")
        self.assertFalse(self.output.exists())

    def test_existing_output_is_preserved(self):
        self.write_dump()
        self.output.write_bytes(b"existing output")
        with self.assertRaisesRegex(ValueError, "Refusing to replace"):
            translate(self.dump, self.mapping, self.output, "1998_uv")
        self.assertEqual(self.output.read_bytes(), b"existing output")

    def test_changed_input_is_not_published(self):
        self.write_dump()
        original_fill = Tree.fill

        def mutate_mapping(table, *values):
            original_fill(table, *values)
            if table.tree.GetName() == "origin_map":
                with self.mapping.open("a") as stream:
                    stream.write("\n")

        with patch.object(Tree, "fill", mutate_mapping):
            with self.assertRaisesRegex(ValueError, "inputs changed"):
                translate(self.dump, self.mapping, self.output, "1998_uv")
        self.assertFalse(self.output.exists())

    def test_publication_race_preserves_other_output(self):
        self.write_dump()
        original_link = os.link

        def competing_output(source, destination):
            self.output.write_bytes(b"competing output")
            original_link(source, destination)

        with patch("translate.os.link", competing_output):
            with self.assertRaises(FileExistsError):
                translate(self.dump, self.mapping, self.output, "1998_uv")
        self.assertEqual(self.output.read_bytes(), b"competing output")


class BridgeV2Test(BridgeTest):
    def write_v2(self, *, bad_parent=False, nonunit=False):
        self.write_dump()
        # Two stack branches, with a delayed EM daughter and an unavailable
        # hadronic birth age. Callback order deliberately switches tracks.
        tracks = [
            (1, 1, 0, 7, 1, -1, 1, 1., 2., 3., 0.),
            (1, 2, 1, 3, 3, -1, 1, 2., 2., 3., 2e-9),
            (1, 3, 99 if bad_parent else 2, 1, 2, -1, 0, 5., 2., 3., 0.),
            (2, 1, 0, 7, 1, -1, 1, 1., 2., 3., 0.),
        ]
        # Existing fields, followed by ICode, OldRegion, NewRegion, NativeEnergy.
        callbacks = [
            (1, 1, 2, 3, 3, -1., .001, 2., 2., 3., 3., 2., 3., 3e-9, 21, 3, 3, .001),
            (1, 1, 3, 3, 1, 1., .001, 5., 2., 3., 6., 2., 3., 9e-9, 1, 3, 3, .001),
            (1, 3, 2, 3, 3, -1., 0., 3., 2., 3., 3., 2., 3., 3e-9, 29, 1, 3, 0.),
            (1, 1, 2, 3, 3, -1., .002, 3., 2., 3., 4., 2., 3., 4e-9, 21, 3, 3, .002),
            (1, 1, 2, 3, 3, -1., .003, 8., 2., 3., 9., 2., 3., 5e-9, 21, 3, 3, .003),
            (1, 4, 2, 1, 3, -1., 0., 9., 2., 3., 9., 2., 3., 5e-9, 23, 1, 1, .4),
            (1, 5, 1, 1, 7, 0., 0., 2., 2., 3., 2., 2., 3., 2e-9, 101, 1, 1, 0.),
            (2, 1, 1, 3, 7, 0., 0., 4., 2., 3., 5., 2., 3., 1e-9, 11, 3, 3, 0.),
        ]
        with uproot.update(self.dump) as root:
            root['GraalScoring'] = 'graal_fluka_scoring_v2'
            for name, types, data in [('Source', SOURCE, [(1, 7, .5, .5, 1., 2., 3., 1., 0., 0., 1.), (2, 7, .5, .5, 1., 2., 3., 0., 0., 1., 1.)]), ('GraalTracks', dict.fromkeys(('NCase', 'Track', 'Parent', 'ParticleID', 'BirthKind', 'BirthProcess', 'BirthTimeAvailable'), 'int32') | dict.fromkeys(('BirthX', 'BirthY', 'BirthZ', 'BirthTime'), 'float64'), tracks),
                                      ('GraalCallbacks', CALLBACK | dict.fromkeys(('ICode', 'OldRegion', 'NewRegion'), 'int32') | {'NativeEnergy': 'float64', 'Weight': 'float64'}, [row + (2. if nonunit else 1.,) for row in callbacks])]:
                tree = root.mktree(name, types)
                tree.extend({key: np.array(values, dtype=types[key])
                             for key, values in zip(types, zip(*data))})

    def test_v2_direct_parent_timing_and_lifecycle(self):
        self.write_v2()
        translate(self.dump, self.mapping, self.output, '1998_uv')
        with uproot.open(self.output) as root:
            steps = root['detector_steps'].arrays(library='np')
            self.assertEqual(steps['parent'].tolist(), [1, 2, 1, 1, 1, 0])
            np.testing.assert_allclose(steps['pre_time_ns'], [2., 9., 3., 3., 5., 1.])
            self.assertEqual(root['fluka_native_callbacks']['pre_time_status'].array().tolist(),
                             [3, 0, 1, 2, 0, 1, 1, 0])
            self.assertAlmostEqual(root['events']['total_edep_MeV'].array()[0], 7.)
            self.assertEqual(root['cylinder_step_context']['passive_epoch'].array().tolist(), [0]*6)
            self.assertEqual(root['fluka_native_callbacks']['old_region'].array()[2], 1)
            self.assertEqual(root['fluka_native_callbacks']['new_region'].array()[2], 3)
            meta = json.loads(str(root['fluka_bridge_metadata']))
            self.assertEqual(meta['schema_version'], 2)
            self.assertEqual(meta['track_parent'], 'native_direct_parent')

    def test_v2_nonunit_secondary_rejected(self):
        self.write_v2(nonunit=True)
        with self.assertRaisesRegex(ValueError, 'weight'):
            translate(self.dump, self.mapping, self.output, '1998_uv')
        self.assertFalse(self.output.exists())

    def test_v2_point_cannot_reuse_birth_time(self):
        self.write_v2()
        with uproot.open(self.dump) as root:
            types = {key: str(value.dtype) for key, value in root['GraalCallbacks'].arrays(library='np').items()}
            columns = root['GraalCallbacks'].arrays(library='np')
            data = list(zip(*(columns[key].tolist() for key in types)))
        # A point deposit precedes this primary's first trajectory. Its birth
        # no longer proves the start of that later trajectory.
        data[0:0] = [
            (1, 2, 1, 3, 7, 0., 0., 1., 2., 3., 1., 2., 3., 1e-9, 12, 3, 3, 0., 1.),
            (1, 1, 1, 3, 7, 0., 0., 1., 2., 3., 2., 2., 3., 2e-9, 11, 3, 3, 0., 1.),
        ]
        with uproot.update(self.dump) as root:
            tree = root.mktree('GraalCallbacks', types)
            tree.extend({key: np.array(values, dtype=types[key]) for key, values in zip(types, zip(*data))})
        translate(self.dump, self.mapping, self.output, '1998_uv')
        with uproot.open(self.output) as root:
            self.assertEqual(root['fluka_native_callbacks']['pre_time_status'].array()[1], 0)
            self.assertEqual(root['detector_steps']['pre_time_ns'].array()[1], 2.)

    def test_v2_orphan_parent_rejected_without_publication(self):
        self.write_v2(bad_parent=True)
        with self.assertRaisesRegex(ValueError, 'parent'):
            translate(self.dump, self.mapping, self.output, '1998_uv')
        self.assertFalse(self.output.exists())

    def test_v2_native_autosave_keeps_order_and_one_cycle(self):
        self.write_v2()
        original_fill = Tree.fill

        def checkpoint_fill(table, *values):
            if table.tree.GetName().startswith("fluka_native_"):
                table.tree.SetAutoFlush(1)
                table.tree.SetAutoSave(-1)
            original_fill(table, *values)

        with patch.object(Tree, "fill", checkpoint_fill):
            translate(self.dump, self.mapping, self.output, "1998_uv")
        with uproot.open(self.output) as root:
            names = [key.rsplit(";", 1)[0] for key in root.keys(cycle=True)]
            self.assertEqual(len(names), len(set(names)))
            self.assertEqual(root["fluka_native_callbacks"]["callback_index"].array().tolist(), list(range(8)))
            self.assertEqual(root["fluka_native_tracks"]["track"].array().tolist(), [1, 2, 3, 1])


if __name__ == "__main__":
    unittest.main()
