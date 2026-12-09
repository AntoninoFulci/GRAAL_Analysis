"""Focused scalar writer contract checks; run with the installed PyROOT Python."""
from pathlib import Path
import struct
import tempfile
import unittest

import ROOT
import uproot

from translate import Tree


class NumericWriterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "writer.root"

    def test_compiled_order_widths_bits_empty_and_lifetime(self):
        layout = dict(signed32="i", unsigned64="Q", signed64="q", real="d")
        rows = [(-2**31, 0, -2**63, -0.0), (2**31-1, 2**64-1, 2**63-1, 1.25),
                (0, 2**63+1, -1, float("inf")),
                (1, 1, 0, struct.unpack("d", struct.pack("Q", 0xFFF8000000001234))[0]),
                (2, 2, 1, 5e-324)]
        with ROOT.TFile(str(self.path), "CREATE") as target:
            scalar = Tree(ROOT, "scalar", layout)
            compiled = Tree(ROOT, "compiled", layout, compiled=True)
            empty = Tree(ROOT, "empty", layout, compiled=True)
            # No batching: every successful call is already visible in the TTree.
            for index, row in enumerate(rows):
                scalar.fill(*row)
                compiled.fill(*row)
                self.assertEqual(compiled.tree.GetEntries(), index+1)
            self.assertEqual(empty.tree.GetEntries(), 0)
            target.Write()
        with uproot.open(self.path) as output:
            self.assertEqual(output["empty"].num_entries, 0)
            self.assertEqual(output["compiled"].typenames(), {
                "signed32": "int32_t", "unsigned64": "uint64_t",
                "signed64": "int64_t", "real": "double"})
            for field in layout:
                before = output["scalar"][field].array(library="np")
                after = output["compiled"][field].array(library="np")
                self.assertEqual(before.dtype, after.dtype)
                self.assertEqual(before.tobytes(), after.tobytes())

    def test_bad_numeric_rows_are_not_filled(self):
        layout = dict(signed32="i", unsigned64="Q", signed64="q", real="d")
        with ROOT.TFile(str(self.path), "CREATE"):
            table = Tree(ROOT, "compiled", layout, compiled=True)
            for row in [(2**31, 0, 0, 0.), (-2**31-1, 0, 0, 0.), (0, -1, 0, 0.),
                        (0, 2**64, 0, 0.), (0, 0, -2**63-1, 0.), (0, 0, 2**63, 0.),
                        (1.5, 0, 0, 0.), (0, 0, 0, "bad"), (0, 0, 0), (0, 0, 0, 0., 0)]:
                with self.subTest(row=row), self.assertRaises((TypeError, OverflowError, ValueError)):
                    table.fill(*row)
                self.assertEqual(table.tree.GetEntries(), 0)

    def test_compiled_strings_are_rejected(self):
        with ROOT.TFile(str(self.path), "CREATE"):
            with self.assertRaisesRegex(ValueError, "numeric"):
                Tree(ROOT, "strings", {"text": "s"}, compiled=True)

    def test_compiled_fill_failure_is_reported(self):
        with ROOT.TFile(str(self.path), "CREATE") as target:
            target.Write()
        with ROOT.TFile(str(self.path), "READ"):
            table = Tree(ROOT, "readonly", {"value": "i"}, compiled=True)
            table.tree.SetBasketSize("*", 100)
            table.tree.SetAutoFlush(0)
            with self.assertRaisesRegex(ValueError, "ROOT fill error in readonly"):
                for value in range(1024):
                    table.fill(value)


if __name__ == "__main__":
    unittest.main()
