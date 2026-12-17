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

    def test_sagit_thermal_and_oem_isolation(self):
        out = ("prop init.svc.vendor.sagit-thermal \nservice sagit-thermal 1451\n"
               "hal thermal_hal_ready false\nnode /sys/class/kgsl/kgsl-3d0/max_gpuclk unreadable\n")
        result = report(out)
        self.assertFalse(result["cutoff_verified"])
        self.assertFalse(any("sagit-thermal" in w for w in result["warnings"]))
        self.assertFalse(any("OEM" in w for w in result["warnings"]))
        self.assertIn("Android Thermal HAL not ready", result["warnings"])
        self.assertIn("GPU frequency unavailable at max_gpuclk", result["warnings"])
        stopped = out.replace("thermal \n", "thermal stopped\n").replace("ready false", "ready true")
        alarms = report(stopped)["warnings"]
        self.assertIn("sagit-thermal daemon not confirmed running", alarms)
        self.assertNotIn("Android Thermal HAL not ready", alarms)
        oem_running = out + "service thermal-engine 1452\n"
        self.assertTrue(any("OEM thermal-engine" in w for w in report(oem_running)["warnings"]))

    def test_invalid_service_pid(self):
        for invalid in ("0", "1", "-2", "unknown", "3 4"):
            with self.assertRaises(ValueError):
                report("service sagit-thermal " + invalid + "\n")

    def test_default_zero_swap_is_clean(self):
        sample = ("prop ro.sagit.memory_expand.supported true\nprop sys.sagit.zram_gb 0\n"
                  "prop sys.sagit.flash_swap_state off\nprop sys.boot_completed 1\n"
                  "metric SwapTotal_kib 0\nmetric SwapFree_kib 0\n"
                  "metric use_freezer true\nmetric freeze_debounce_ms 5000\nmetric apps_frozen 11\n")
        result = report(sample)
        self.assertEqual(result["readings"]["apps_frozen"], "11")
        self.assertFalse(any("ZRAM" in w or "Flash" in w or "swap" in w.lower()
                             for w in result["warnings"]))

    def test_invalid_aggregate(self):
        for line in ("use_freezer 1", "apps_frozen -1", "SwapTotal_kib unknown", "package 1"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                report("metric " + line + "\n")

    def test_boot_status_checks_zram_and_flash(self):
        base = ("prop ro.sagit.memory_expand.supported true\n"
                "prop sys.sagit.zram_gb 2\n"
                "prop sys.sagit.flash_swap_state active_4g\n"
                "node /sys/block/zram0/disksize 2147483648\n"
                "node /sys/block/zram0/io_stat 0 0 0 48\n")
        self.assertFalse(any("ZRAM" in w or "Flash" in w for w in report(base)["warnings"]))
        for field, value, text in (
                ("0 0 0 48", "0 1 0 48", "failed writes"),
                ("0 0 0 48", "unreadable", "error counters unavailable"),
                ("2147483648", "3221225472", "capacity does not match"),
                ("sys.sagit.zram_gb 2", "sys.sagit.zram_gb ", "ZRAM boot status unavailable"),
                ("sys.sagit.flash_swap_state active_4g", "sys.sagit.flash_swap_state ",
                 "Flash swap boot status unavailable")):
            with self.subTest(value=value):
                self.assertTrue(any(text in w for w in report(base.replace(field, value))["warnings"]))
