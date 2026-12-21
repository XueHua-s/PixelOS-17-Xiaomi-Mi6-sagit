import io
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_upgrade as check


class UpgradeTests(unittest.TestCase):
    def release(self, stamp="1797454076"):
        return dict(files={"releasekey.x509.pem": "public",
                           "boot.img": check.hashlib.sha256(b"boot").hexdigest()},
                    metadata={"pre-device": "sagit", "ota-type": "BLOCK", "post-sdk-level": "37",
                              "post-timestamp": stamp, "post-build-incremental": stamp,
                              "post-build": "Xiaomi/sagit/sagit:8.0.0/test:user/release-keys",
                              "post-security-patch-level": "2026-12-01"})

    def inspect(self, edit=lambda x: x, extra=None, trailer="", boot=b"boot"):
        info = self.release()
        m = info["metadata"]
        m.update(extra or {})
        script = (check.EDIFY.replace("@STAMP@", m["post-timestamp"])
                  .replace("@DATE@", "Thu Dec 17 04:47:56 +08 2026").replace("@TARGET@", m["post-build"]))
        with ZipFile(io.BytesIO(), "w") as ota:
            ota.writestr(check.META, "".join(f"{k}={v}\n" for k, v in m.items()) + trailer)
            ota.writestr(check.SCRIPT, edit(script))
            ota.writestr(check.BINARY, b"updater")
            ota.writestr("boot.img", boot)
            for part in ("system", "vendor"):
                n = check.LIMITS[part] // check.BLOCK
                ota.writestr(part + ".transfer.list", f"4\n{n}\n0\n0\nnew 2,0,{n}\n")
                ota.writestr(part + ".new.dat.br", b"data")
                ota.writestr(part + ".patch.dat", b"")
            return check.inspect_ota(ota, info)

    def test_complete_program_and_matching_identity(self):
        self.assertEqual(self.inspect(), check.hashlib.sha256(b"updater").hexdigest())
        check.compare(self.release(), self.release("1797460000"))

    def test_reject_additional_writes_or_commands(self):
        for edit in [lambda x: x + 'format("f2fs", "EMMC", "userdata");\n',
                     lambda x: x.replace("/data/system/package_cache", "/data"),
                     lambda x: x.replace("/by-name/cust", "/by-name/userdata"),
                     lambda x: x.replace("/by-name/boot", "/by-name/recovery"),
                     lambda x: x.replace("04:47:56", '"); run_program("bad"); ("')]:
            with self.subTest(edit=edit), self.assertRaisesRegex(ValueError, "未审查"):
                self.inspect(edit)

    def test_metadata_and_boot_binding(self):
        for change in ({"ota-wipe": "yes"}, {"ota-downgrade": "yes"}, {"pre-device": "other"},
                       {"pre-build-incremental": "1797200000"}, {"post-sdk-level": "36"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.inspect(extra=change)
        with self.assertRaisesRegex(ValueError, "元数据"):
            self.inspect(trailer="pre-device=sagit\n")
        with self.assertRaisesRegex(ValueError, "独立 boot"):
            self.inspect(boot=b"different")

    def test_no_rollback_or_key_change(self):
        for stamp in ("1797454076", "1797254076"):
            with self.assertRaisesRegex(ValueError, "未递增"):
                check.compare(self.release(), self.release(stamp))
        for area, field in (("files", "releasekey.x509.pem"), ("metadata", "post-security-patch-level"),
                            ("metadata", "post-build")):
            new = self.release("1797460000")
            new[area][field] = "0"
            with self.subTest(field=field), self.assertRaises(ValueError):
                check.compare(self.release(), new)

    def test_reject_future_clock_skew(self):
        now = 1797860000
        check.compare(self.release(), self.release(str(now + check.MAX_FUTURE_SKEW_SECONDS)), now=now)
        with self.assertRaisesRegex(ValueError, "超前"):
            check.compare(self.release(), self.release(str(now + check.MAX_FUTURE_SKEW_SECONDS + 1)), now=now)
