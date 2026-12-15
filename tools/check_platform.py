"""Run host-side tests of code from the patched sources. No Android libraries required."""
from pathlib import Path
import os
import re
import subprocess
import tempfile

# These stand-ins only model the property service, uname and fstab lookup.
# The BPF header and vold function come directly from the applied patches.
PROPERTIES = r"""
#define PROP_VALUE_MAX 92
static int __system_property_get(const char* name, char* value) {
    const char* prop = getenv(!strcmp(name, "ro.bpf.kver_override") ? "OVERRIDE" : "DEVICE");
    return snprintf(value, PROP_VALUE_MAX, "%s", prop ? prop : "");
}
"""
HARNESS = r"""
#include <sys/utsname.h>
#include <cstdio>
#include <cstdlib>
#include <cassert>
static int test_uname(struct utsname* info) {
    snprintf(info->release, sizeof(info->release), "%s", getenv("RELEASE"));
    return 0;
}
#define uname test_uname
#include <bpf/KernelUtils.h>
#undef uname
struct Entry { struct { bool wrapped_key; } fs_mgr_flags; };
static Entry* fstab_default;
static const char METADATA_MNT_POINT[] = "/metadata";
static Entry* GetEntryForMountPoint(Entry** entry, const char* path) {
    assert(!strcmp(path, "/metadata"));
    return *entry;
}
"""
CHECKS = r"""
int main(int argc, char**) {
    using namespace android::bpf;
    if (argc == 2) {
        assert(isSagitBpfBackport() && isKernelVersion(4, 4));
        assert(kernelVersion() == KVER(4, 4, 302));
        assert(bpfObjectVersion() == KVER(4, 19, 0));
        assert(hasBpfFeatures(4, 19) && !hasBpfFeatures(5, 4));
        assert(!isAtLeastKernelVersion(4, 19) && !isAtLeastKernelVersion(5, 10));
    } else {
        assert(!isSagitBpfBackport() && bpfObjectVersion() == kernelVersion());
    }
    assert(!is_metadata_wrapped_key_supported());
    Entry e = {};
    fstab_default = &e;
    assert(!is_metadata_wrapped_key_supported());
    e.fs_mgr_flags.wrapped_key = true;
    assert(is_metadata_wrapped_key_supported());
    return 0;
}
"""


def check(root: Path):
    conn = root / "packages/modules/Connectivity"
    freetype = (root / "external/freetype/Android.bp").read_text()
    camera = '"//device/xiaomi/msm8998-common/camera"'
    if freetype.count(camera) != 1 or camera not in freetype.split("}", 1)[0]:
        raise ValueError("missing FreeType visibility for libcamera_shim")
    vold = (root / "system/vold/FsCrypt.cpp").read_text()
    definition, = re.findall(r"^bool is_metadata_wrapped_key_supported\(\) \{.*?^\}", vold, re.S | re.M)
    with tempfile.TemporaryDirectory() as temp:
        host = Path(temp)
        (host / "sys").mkdir()
        (host / "sys/system_properties.h").write_text(PROPERTIES)
        (host / "sys/personality.h").touch()
        (host / "test.cpp").write_text(HARNESS + definition + CHECKS)
        for flags in (["-D__ANDROID_API__=31", "-D__ANDROID_APEX__"], ["-D__ANDROID_API__=37"]):
            subprocess.run(["clang++", "-std=c++17", "-Wall", "-Werror", "-I", host,
                            "-I", conn / "bpf/headers/include", *flags, host / "test.cpp",
                            "-o", host / "test"], check=True)
            for device, release, override, expected in (
                ("sagit", "4.4.302-perf", "", True),
                ("capricorn", "4.4.302-perf", "", False),
                ("sagit", "4.4.301", "", False),
                ("sagit", "5.10.199", "4.4.302", False),
                ("sagit", "5.10.199", "", False),
            ):
                subprocess.run([host / "test"] + (["legacy"] if expected else []), cwd=host,
                               env=dict(os.environ, RELEASE=release, DEVICE=device, OVERRIDE=override),
                               check=True)
    print("Host checks passed for BPF device/version selection and vold metadata handling", flush=True)
