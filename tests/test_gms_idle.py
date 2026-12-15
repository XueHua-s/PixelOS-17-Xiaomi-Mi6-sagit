import unittest

from tools.gms_idle import PACKAGE, configure


class GmsIdle(unittest.TestCase):
    def setUp(self):
        self.device = "sagit"
        self.whitelist = {PACKAGE: 10021, "com.google.android.ims": 10088}
        self.actions = []

    def shell(self, *cmd):
        if cmd == ("getprop", "ro.product.device"):
            return self.device
        if cmd == ("getprop", "ro.build.version.sdk"):
            return "37"
        self.assertEqual(cmd[:3], ("cmd", "deviceidle", "sys-whitelist"))
        if len(cmd) == 3:
            return "\n".join(f"{app},{uid}" for app, uid in self.whitelist.items())
        op = cmd[3]
        self.assertEqual(op[1:], PACKAGE)
        self.actions.append(op)
        if op[0] == "+":
            self.whitelist[PACKAGE] = 10021
        elif op[0] == "-":
            del self.whitelist[PACKAGE]
        else:
            self.fail("unexpected allowlist action")
        return ""

    def test_idempotent_roundtrip(self):
        initial = self.whitelist.copy()
        self.assertTrue(configure("status", self.shell))
        for _ in range(2):
            self.assertFalse(configure("extreme", self.shell))
        self.assertTrue(configure("balanced", self.shell))
        self.assertEqual(self.whitelist, initial)
        self.assertEqual(self.actions, ["-" + PACKAGE, "+" + PACKAGE])

    def test_wrong_device(self):
        self.device = "other"
        with self.assertRaises(ValueError):
            configure("extreme", self.shell)
        self.assertFalse(self.actions)

    def test_denied(self):
        def denied(*cmd):
            if cmd[0] == "cmd":
                return "Permission Denial"
            return self.shell(*cmd)
        with self.assertRaises(ValueError):
            configure("extreme", denied)
        self.assertFalse(self.actions)
