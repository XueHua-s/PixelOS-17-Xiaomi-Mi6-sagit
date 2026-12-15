import re
import subprocess
import unittest

from tools.probe_sagit import report, PROBE


class Probe(unittest.TestCase):
    def test_read_only(self):
        subprocess.run(["bash", "-n"], input=PROBE, text=True, check=True)
        self.assertIsNone(re.search(r">|\b(?:su|setprop|reboot|stop|start|tee|rm)\b",
                                   PROBE.replace("2>/dev/null", "")))

    def test_missing(self):
        result = report("")
        self.assertFalse(result["cutoff_verified"])
        self.assertGreaterEqual(len(result["warnings"]), 5)

    def test_visible_trip_is_not_proof(self):
        result = report("zone /zone1 tsens_tz_sensor1\nnode /zone1/temp 315\n"
                        "node /zone1/trip_point_0_type critical\nnode /zone1/trip_point_0_temp 970\n"
                        "node /sys/class/kgsl/kgsl-3d0/max_gpuclk 767000000\n")
        self.assertFalse(result["cutoff_verified"])
        self.assertTrue(any("max_gpuclk" in w for w in result["warnings"]))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            report("selinux mode Enforcing\nselinux mode Permissive\n")
