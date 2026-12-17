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

    def test_oem_engine_and_framework_hal_are_independent(self):
        out = ("prop init.svc.vendor.thermal-engine \nservice thermal-engine 1451\n"
               "hal thermal_hal_ready false\nnode /sys/class/kgsl/kgsl-3d0/max_gpuclk unreadable\n")
        result = report(out)
        self.assertFalse(result["cutoff_verified"])
        self.assertFalse(any("OEM" in w for w in result["warnings"]))
        self.assertIn("Android Thermal HAL not ready", result["warnings"])
        self.assertIn("GPU frequency unavailable at max_gpuclk", result["warnings"])
        stopped = out.replace("engine \n", "engine stopped\n").replace("ready false", "ready true")
        alarms = report(stopped)["warnings"]
        self.assertIn("OEM thermal engine not confirmed running", alarms)
        self.assertNotIn("Android Thermal HAL not ready", alarms)

    def test_invalid_service_pid(self):
        for invalid in ("0", "1", "-2", "unknown", "3 4"):
            with self.assertRaises(ValueError):
                report("service thermal-engine " + invalid + "\n")

    def test_restricted_shell_only_reports_aggregates(self):
        sample = ("prop ro.sagit.memory_expand.supported \nprop sys.sagit.memory_expand \n"
                  "prop sys.boot_completed 1\nmetric SwapTotal_kib 3145724\n"
                  "metric SwapFree_kib 3000000\nmetric use_freezer true\n"
                  "metric freeze_debounce_ms 5000\nmetric apps_frozen 11\n")
        result = report(sample)
        self.assertEqual(result["readings"]["apps_frozen"], "11")
        self.assertEqual(result["readings"]["sys.sagit.memory_expand"], "")
        self.assertTrue(any("hidden or unavailable" in w for w in result["warnings"]))
        self.assertFalse(any("No active swap" in w for w in result["warnings"]))
        empty = report(sample.replace("3145724", "0").replace("3000000", "0"))
        self.assertTrue(any("No active swap" in w for w in empty["warnings"]))

    def test_invalid_aggregate(self):
        for line in ("use_freezer 1", "apps_frozen -1", "SwapTotal_kib unknown", "package 1"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                report("metric " + line + "\n")

    def test_boot_status_does_not_mask_io_failures(self):
        base = ("prop ro.sagit.memory_expand.supported true\n"
                "prop sys.sagit.memory_expand active\n"
                "node /sys/block/zram0/disksize 4294967296\n"
                "node /sys/block/zram0/backing_dev /dev/block/loop44\n"
                "node /sys/block/zram0/bd_stat 10 3 13\n"
                "node /sys/block/zram0/io_stat 0 0 0 48\n")
        self.assertFalse(any("ZRAM" in w for w in report(base)["warnings"]))
        for field, value, text in (
                ("0 0 0 48", "0 1 0 48", "failed writes"),
                ("0 0 0 48", "unreadable", "error counters unavailable"),
                ("10 3 13", "0 0 0", "not yet been observed"),
                ("10 3 13", "unreadable", "backing I/O counters unavailable"),
                ("4294967296", "3221225472", "capacity does not match"),
                ("/dev/block/loop44", "none", "backing device not confirmed"),
                ("active", "", "boot status unavailable")):
            with self.subTest(value=value):
                self.assertTrue(any(text in w for w in report(base.replace(field, value))["warnings"]))
