import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from huli_dict import files


class WriteTogetherTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.a, self.b, self.new = (self.root / name for name in ("a", "b", "new"))
        self.a.write_bytes(b"a\r\n")
        self.b.write_bytes(b"b\n")

    def test_all_files_are_written_exactly(self) -> None:
        files.write_together({self.a: "1\r\n", self.new: "2\n"})
        self.assertEqual((self.a.read_bytes(), self.new.read_bytes()), (b"1\r\n", b"2\n"))
        self.assertEqual(sorted(os.listdir(self.root)), ["a", "b", "new"])

    def test_a_failure_leaves_every_file_as_it_was(self) -> None:
        replace = os.replace

        def fail_on_b(source: str, target: Path) -> None:
            if target == self.b:
                raise PermissionError("in use")
            replace(source, target)

        with mock.patch("os.replace", fail_on_b), self.assertRaises(PermissionError):
            files.write_together({self.a: "1", self.new: "2", self.b: "3"})
        self.assertEqual((self.a.read_bytes(), self.b.read_bytes()), (b"a\r\n", b"b\n"))
        self.assertEqual(sorted(os.listdir(self.root)), ["a", "b"])
