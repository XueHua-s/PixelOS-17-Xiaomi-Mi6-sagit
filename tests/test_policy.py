"""Regression tests for early SELinux rule matching, before the full policy build."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from check_policy import screen


BASE = """
type init, domain;
type hal_device, domain;
type config_file, file_type;
typeattribute hal_device vendor_domain;
neverallow { domain -init } file_type:{ dir file } { { write append } setattr };
neverallow * self:capability sys_admin;
neverallow vendor_domain ~file_type:file read;
"""


class PolicyCheck(unittest.TestCase):
    def test_exclusions_and_complements(self):
        self.assertEqual(screen(BASE, """
allow init config_file:file write;
allow hal_device config_file:file read;
"""), (2, 3))

    def test_nested_sets_and_attributes(self):
        with self.assertRaisesRegex(ValueError, "conflicts"):
            screen(BASE, "allow hal_device config_file:file { read append };")

    def test_self_permission(self):
        with self.assertRaisesRegex(ValueError, "conflicts"):
            screen(BASE, "allow hal_device self:capability sys_admin;")

    def test_complement_target(self):
        with self.assertRaisesRegex(ValueError, "conflicts"):
            screen(BASE, "allow hal_device other_file:file read;")

    def test_wildcard_grant(self):
        with self.assertRaisesRegex(ValueError, "unbounded"):
            screen(BASE, "allow hal_device config_file:file *;")
