#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check the sagit Settings memory expansion patch (0106) with Python 3 and JDK 17+.

Compiles and executes all four Java classes (fragment + entry + ZRAM + flash swap
controllers) against small Android test doubles and validates all XML layouts,
SettingsGateway registration, and en/zh-rCN/zh-rHK/zh-rTW resources.
"""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


PATCH = Path("patches/phase5-tuned/0106-settings-memory-expansion.patch")
KEY = "sagit_memory_expansion"
FRAGMENT = "com.android.settings.system.SagitMemoryExpansionSettings"
ENTRY_CTL = "com.android.settings.system.SagitMemoryExpansionPreferenceController"
ZRAM_CTL = "com.android.settings.system.SagitZramPreferenceController"
FLASH_CTL = "com.android.settings.system.SagitFlashSwapPreferenceController"
GATEWAY = "src/com/android/settings/core/gateway/SettingsGateway.java"
SUBPAGE_XML = "res/xml/sagit_memory_expansion_settings.xml"
LAYOUTS = {"res/xml/system_dashboard_fragment" + suffix + ".xml" for suffix in ("", "_desktop")}
JAVA_SOURCES = {
    "src/" + cls.replace(".", "/") + ".java"
    for cls in (FRAGMENT, ENTRY_CTL, ZRAM_CTL, FLASH_CTL)
}
LOCALES = {
    "": ("Memory expansion", "slower", "writes", "restart", "4 GiB"),
    "-zh-rCN": ("内存扩展", "速度", "写入", "重启", "4 GiB"),
    "-zh-rHK": ("記憶體擴充", "速度", "寫入", "重新啟動", "4 GiB"),
    "-zh-rTW": ("記憶體擴充", "速度", "寫入", "重新啟動", "4 GiB"),
}
STRINGS = {f"res/values{suffix}/{KEY}.xml": values for suffix, values in LOCALES.items()}
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*$")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def extract(text):
    """Read additive hunks per file directly from git format-patch output."""
    files = {}
    for part in re.split(r"(?m)^diff --git ", text)[1:]:
        pair, *lines = part.splitlines()
        match = re.fullmatch(r"a/(\S+) b/\1", pair)
        require(match, f"unexpected diff paths {pair!r}")
        name = match[1]
        require(name not in files, f"duplicate diff for {name}")
        positions = [i for i, line in enumerate(lines) if line.startswith("@@ ")]
        require(positions, f"{name} missing hunk")
        if name != GATEWAY:
            require(len(positions) == 1, f"{name} needs one hunk")
        created = name not in LAYOUTS and name != GATEWAY
        before = "/dev/null" if created else "a/" + name
        i0 = positions[0]
        require(lines[i0 - 2:i0] == ["--- " + before, "+++ b/" + name], f"bad headers in {name}")
        if created:
            hunk = HUNK.fullmatch(lines[i0])
            require(hunk and "new file mode 100644" in lines[:i0] and hunk[1] == "0"
                    and int(hunk[2] or 1) == 0 and hunk[3] == "1", f"expected new file {name}")
        added_lines = []
        for idx, pos in enumerate(positions):
            hunk = HUNK.fullmatch(lines[pos])
            require(hunk, f"invalid hunk header in {name}")
            old, new = int(hunk[2] or 1), int(hunk[4] or 1)
            end = positions[idx + 1] if idx + 1 < len(positions) else len(lines)
            body = lines[pos + 1:pos + 1 + new]
            require(len(body) == new and all(line.startswith(("+", " ")) for line in body)
                    and sum(line.startswith(" ") for line in body) == old, f"bad hunk in {name}")
            if name in LAYOUTS:
                added = [j for j, line in enumerate(body) if line.startswith("+")]
                require(added and added[-1] - added[0] + 1 == len(added)
                        and any("DateTimePreferenceController" in line for line in body[:added[0]])
                        and any('android:key="system_multiuser"' in line for line in body[added[-1] + 1:]),
                        f"unexpected System placement in {name}")
            added_lines.extend(line[1:] + "\n" for line in body if line.startswith("+"))
        files[name] = "".join(added_lines)
    expected = JAVA_SOURCES | LAYOUTS | {GATEWAY, SUBPAGE_XML} | set(STRINGS)
    require(set(files) == expected, f"unexpected or missing files {sorted(set(files) ^ expected)}")
    return files


def check_layout(name, xml):
    android = "http://schemas.android.com/apk/res/android"
    settings = "http://schemas.android.com/apk/res-auto"
    root = ET.fromstring(f'<root xmlns:android="{android}" xmlns:settings="{settings}">'
                         + xml + "</root>")
    require(len(root) == 1 and root[0].tag == "Preference", f"bad entry in {name}")
    expected = {
        f"{{{android}}}key": KEY,
        f"{{{android}}}title": f"@string/{KEY}_title",
        f"{{{android}}}icon": "@drawable/ic_settings_memory",
        f"{{{android}}}fragment": FRAGMENT,
        f"{{{settings}}}controller": ENTRY_CTL,
    }
    require(root[0].attrib == expected, f"bad entry attributes in {name}: {root[0].attrib}")


def check_subpage(xml):
    android = "http://schemas.android.com/apk/res/android"
    settings = "http://schemas.android.com/apk/res-auto"
    root = ET.fromstring(xml)
    require(root.tag == "PreferenceScreen", "bad subpage root")
    require(len(root) == 3, f"expected 3 subpage items, got {len(root)}")
    require(root[0].tag == "ListPreference"
            and root[0].attrib.get(f"{{{android}}}key") == "sagit_zram_size"
            and root[0].attrib.get(f"{{{android}}}persistent") == "false"
            and root[0].attrib.get(f"{{{settings}}}controller") == ZRAM_CTL,
            "bad zram ListPreference")
    require(root[1].tag == "ListPreference"
            and root[1].attrib.get(f"{{{android}}}key") == "sagit_flash_swap_size"
            and root[1].attrib.get(f"{{{android}}}persistent") == "false"
            and root[1].attrib.get(f"{{{settings}}}controller") == FLASH_CTL,
            "bad flash ListPreference")
    require(root[2].tag == "com.android.settingslib.widget.FooterPreference"
            and root[2].attrib.get(f"{{{android}}}key") == "sagit_memory_expansion_footer",
            "bad footer preference")


def check_gateway(added):
    require("import com.android.settings.system.SagitMemoryExpansionSettings;" in added
            and "SagitMemoryExpansionSettings.class.getName()," in added,
            "SettingsGateway must register SagitMemoryExpansionSettings")


def check_strings(files):
    used = set()
    for src in JAVA_SOURCES:
        used.update(re.findall(r"\bR\.string\.(\w+)", files[src]))
    used.update(re.findall(r"@string/(\w+)", files[SUBPAGE_XML]))
    used.add(KEY + "_title")
    for name, (title, *disclosures) in STRINGS.items():
        root = ET.fromstring(files[name])
        require(root.tag == "resources", f"bad resources root in {name}")
        strings = {}
        for item in root:
            key = item.get("name", "")
            value = (item.text or "").strip()
            require(item.tag == "string" and re.fullmatch(KEY + "_[a-z_]+", key)
                    and key not in strings and value, f"bad or duplicate string {key} in {name}")
            strings[key] = value
        require(set(strings) == used, f"resource mismatch in {name}: {sorted(set(strings) ^ used)}")
        require(strings[KEY + "_title"] == title, f"wrong title in {name}")
        footer = strings[KEY + "_footer"].lower()
        flash_off = strings[KEY + "_flash_off"].lower()
        for token in disclosures:
            require(token.lower() in footer or token.lower() in flash_off,
                    f"missing disclosure {token!r} in {name}")
    return used


STUBS = {
    "Check.java": """
import android.content.Context;
import android.os.*;
import android.widget.Toast;
import androidx.preference.ListPreference;
import androidx.preference.Preference;
import com.android.settings.system.*;
import com.android.settingslib.utils.ThreadUtils;
import java.util.*;

public class Check {
    static final String SUPPORTED = "ro.sagit.memory_expand.supported";
    static final String Z_REQ = "persist.sys.sagit.zram_gb";
    static final String Z_ACT = "sys.sagit.zram_gb";
    static final String F_REQ = "persist.sys.sagit.flash_swap_gb";
    static final String F_ACT = "sys.sagit.flash_swap_state";

    static void saveZram(SagitZramPreferenceController ctl, ListPreference ui, String val) {
        Toast.lastRes = 0; Toast.lastText = null;
        assert !ctl.onPreferenceChange(ui, val);
        assert !ui.enabled && ThreadUtils.tasks.size() == 1;
        assert !ctl.onPreferenceChange(ui, val);
        ThreadUtils.run();
        assert ui.enabled && ThreadUtils.tasks.isEmpty();
    }

    static void saveFlash(SagitFlashSwapPreferenceController ctl, ListPreference ui, String val) {
        Toast.lastRes = 0; Toast.lastText = null;
        assert !ctl.onPreferenceChange(ui, val);
        assert !ui.enabled && ThreadUtils.tasks.size() == 1;
        assert !ctl.onPreferenceChange(ui, val);
        ThreadUtils.run();
        assert ui.enabled && ThreadUtils.tasks.isEmpty();
    }

    public static void main(String[] args) {
        Context ctx = new Context();
        var props = SystemProperties.values;
        var entry = new SagitMemoryExpansionPreferenceController(ctx, "sagit_memory_expansion");
        var zram = new SagitZramPreferenceController(ctx, "sagit_zram_size");
        var flash = new SagitFlashSwapPreferenceController(ctx, "sagit_flash_swap_size");
        var frag = new SagitMemoryExpansionSettings();
        assert frag.getMetricsCategory() == android.app.settings.SettingsEnums.SETTINGS_SYSTEM_CATEGORY;

        Preference entryUi = new Preference();
        ListPreference zUi = new ListPreference();
        ListPreference fUi = new ListPreference();

        // Unavailable until sagit + supported=true + system foreground user.
        assert !entry.isAvailable() && !zram.isAvailable() && !flash.isAvailable();
        props.put(SUPPORTED, "true");
        assert entry.isAvailable() && zram.isAvailable() && flash.isAvailable();
        Build.DEVICE = "other"; assert !entry.isAvailable() && !zram.isAvailable(); Build.DEVICE = "sagit";
        UserHandle.current = 10; assert !entry.isAvailable() && !flash.isAvailable(); UserHandle.current = 0;
        ctx.users.foreground = false; assert !entry.isAvailable(); ctx.users.foreground = true;

        // Missing boot status reports unknown.
        entry.updateState(entryUi); zram.updateState(zUi); flash.updateState(fUi);
        assert entryUi.summaryRes == com.android.settings.R.string.sagit_memory_expansion_summary_unknown;
        assert String.valueOf(zUi.summaryText).contains("sagit_memory_expansion_zram_unknown");
        assert String.valueOf(fUi.summaryText).contains("sagit_memory_expansion_flash_unknown");

        // Default unset props on 6 GB RAM -> 4 GB ZRAM + 2 GB Flash.
        ctx.activity.totalMem = 5859308L * 1024L;
        props.put(Z_ACT, "4"); props.put(F_ACT, "active_2g");
        entry.updateState(entryUi); zram.updateState(zUi); flash.updateState(fUi);
        assert "4".equals(zUi.value) && "2".equals(fUi.value);
        assert String.valueOf(entryUi.summaryText).equals("sagit_memory_expansion_summary_both[4, 2]");
        assert String.valueOf(zUi.summaryText).equals("sagit_memory_expansion_zram_active[4]");
        assert String.valueOf(fUi.summaryText).equals("sagit_memory_expansion_flash_active[2]");
        assert zUi.entries.length == 4 && fUi.entries.length == 5;

        // Default unset props on 8 GB RAM -> 4 GB ZRAM + 2 GB Flash.
        ctx.activity.totalMem = 7864320L * 1024L;
        zram.updateState(zUi);
        assert "4".equals(zUi.value);

        // Default unset props on 4 GB RAM (and exact 4 GiB boundary) -> 2 GB ZRAM + 2 GB Flash.
        ctx.activity.totalMem = 3824640L * 1024L;
        props.put(Z_ACT, "2"); props.put(F_ACT, "active_2g");
        entry.updateState(entryUi); zram.updateState(zUi); flash.updateState(fUi);
        assert "2".equals(zUi.value) && "2".equals(fUi.value);
        assert String.valueOf(entryUi.summaryText).equals("sagit_memory_expansion_summary_both[2, 2]");
        ctx.activity.totalMem = 4L << 30;
        zram.updateState(zUi);
        assert "2".equals(zUi.value);

        // Restore 6 GB RAM and test explicit 0 + 0 active boot (must not call ActivityManager IPC).
        ctx.activity.totalMem = 5859308L * 1024L;
        props.put(Z_REQ, "0"); props.put(F_REQ, "0");
        props.put(Z_ACT, "0"); props.put(F_ACT, "off");
        int amCallsBefore = ctx.activity.calls;
        entry.updateState(entryUi); zram.updateState(zUi); flash.updateState(fUi);
        assert ctx.activity.calls == amCallsBefore;
        assert "0".equals(zUi.value) && "0".equals(fUi.value);
        assert String.valueOf(entryUi.summaryText).contains("sagit_memory_expansion_summary_off");

        // Invalid or empty option values rejected without touching properties.
        assert !zram.onPreferenceChange(zUi, "") && ThreadUtils.tasks.isEmpty();
        assert !zram.onPreferenceChange(zUi, "3") && ThreadUtils.tasks.isEmpty();
        assert !flash.onPreferenceChange(fUi, "") && ThreadUtils.tasks.isEmpty();
        assert !flash.onPreferenceChange(fUi, "5") && ThreadUtils.tasks.isEmpty();

        // Select ZRAM 4 GB -> persists and shows pending restart.
        saveZram(zram, zUi, "4");
        assert "4".equals(props.get(Z_REQ)) && "4".equals(zUi.value);
        assert String.valueOf(zUi.summaryText).contains("sagit_memory_expansion_zram_starting");
        entry.updateState(entryUi);
        assert String.valueOf(entryUi.summaryText).contains("sagit_memory_expansion_summary_pending");

        // Flash swap space boundary: 8 GB requires 12 GiB free!
        StatFs.bytes = (12L << 30) - 1;
        saveFlash(flash, fUi, "8");
        assert "0".equals(props.get(F_REQ)) && "0".equals(fUi.value);
        assert String.valueOf(Toast.lastText).contains("sagit_memory_expansion_need_space[12, 8]");

        // 2 GB requires 6 GiB free.
        StatFs.bytes = (6L << 30) - 1;
        saveFlash(flash, fUi, "2");
        assert "0".equals(props.get(F_REQ));
        assert String.valueOf(Toast.lastText).contains("sagit_memory_expansion_need_space[6, 2]");

        // Exact 12 GiB allows 8 GB flash swap.
        StatFs.bytes = 12L << 30;
        saveFlash(flash, fUi, "8");
        assert "8".equals(props.get(F_REQ)) && "8".equals(fUi.value);
        assert String.valueOf(fUi.summaryText).contains("sagit_memory_expansion_flash_starting[8, 12]");

        // Simulate reboot with 4 GB ZRAM + 8 GB Flash active.
        props.put(Z_ACT, "4"); props.put(F_ACT, "active_8g");
        entry.updateState(entryUi); zram.updateState(zUi); flash.updateState(fUi);
        assert String.valueOf(entryUi.summaryText).contains("sagit_memory_expansion_summary_both[4, 8]");
        assert String.valueOf(zUi.summaryText).contains("sagit_memory_expansion_zram_active[4]");
        assert String.valueOf(fUi.summaryText).contains("sagit_memory_expansion_flash_active[8]");

        // Turning off flash swap succeeds even when storage is 0 bytes / StatFs fails.
        StatFs.bytes = 0; StatFs.error = true;
        saveFlash(flash, fUi, "0");
        assert "0".equals(props.get(F_REQ)) && "0".equals(fUi.value);
        assert String.valueOf(fUi.summaryText).contains("sagit_memory_expansion_flash_stopping[8]");
        StatFs.error = false;

        // Readback failure / denyWrite handled cleanly.
        SystemProperties.denyWrite = true;
        saveZram(zram, zUi, "6");
        assert "4".equals(props.get(Z_REQ)) && Toast.lastRes == com.android.settings.R.string.sagit_memory_expansion_save_failed;
        SystemProperties.denyWrite = false;
        SystemProperties.ignoreWrite = true;
        saveZram(zram, zUi, "6");
        assert "4".equals(props.get(Z_REQ)) && Toast.lastRes == com.android.settings.R.string.sagit_memory_expansion_save_failed;
        SystemProperties.ignoreWrite = false;

        // Low-space and error states.
        props.put(F_REQ, "4"); props.put(F_ACT, "low_space"); flash.updateState(fUi);
        assert String.valueOf(fUi.summaryText).contains("sagit_memory_expansion_flash_low_space[8]");
        props.put(F_ACT, "error"); flash.updateState(fUi);
        assert String.valueOf(fUi.summaryText).contains("sagit_memory_expansion_flash_failed");
        props.put(F_REQ, "0"); flash.updateState(fUi);
        assert String.valueOf(fUi.summaryText).contains("sagit_memory_expansion_flash_cleanup");

        System.out.println("PASS fragment + entry + ZRAM + flash swap Settings controllers & 6/8/10/12 GiB bounds");
    }
}
""",
    "android/app/ActivityManager.java": """
package android.app;
public class ActivityManager {
    public long totalMem = 5859308L * 1024L;
    public int calls = 0;
    public static class MemoryInfo { public long totalMem; }
    public void getMemoryInfo(MemoryInfo outInfo) { ++calls; outInfo.totalMem = totalMem; }
}
""",
    "android/app/settings/SettingsEnums.java": """
package android.app.settings;
public class SettingsEnums { public static final int SETTINGS_SYSTEM_CATEGORY = 744; }
""",
    "android/content/Context.java": """
package android.content;
import java.util.*;
public class Context {
    public android.os.UserManager users = new android.os.UserManager();
    public android.app.ActivityManager activity = new android.app.ActivityManager();
    public <T> T getSystemService(Class<T> type){
        if (type == android.app.ActivityManager.class) return type.cast(activity);
        return type.cast(users);
    }
    public java.util.concurrent.Executor getMainExecutor(){return Runnable::run;}
    public String getString(int id, Object... args) {
        String name = com.android.settings.R.string.nameOf(id);
        return args.length == 0 ? name : name + Arrays.toString(args);
    }
}
""",
    "android/os/Build.java": "package android.os; public class Build {public static String DEVICE=\"sagit\";}\n",
    "android/os/Environment.java": "package android.os; public class Environment {public static java.io.File getDataDirectory(){return new java.io.File(\"/data\");}}\n",
    "android/os/StatFs.java": """
package android.os;
public class StatFs {
    public static long bytes;
    public static boolean error;
    public StatFs(String path){assert "/data".equals(path); if(error) throw new IllegalArgumentException();}
    public long getAvailableBytes(){return bytes;}
}
""",
    "android/os/SystemProperties.java": """
package android.os;
import java.util.*;
public class SystemProperties {
    public static Map<String,String> values=new HashMap<>();
    public static boolean denyWrite=false,ignoreWrite=false;
    public static String denyRead="";
    public static String get(String key) {return get(key,"");}
    public static String get(String key,String otherwise) {
        if(denyRead.equals(key)) throw new SecurityException();
        String value = values.get(key);
        return value == null || value.isEmpty() ? otherwise : value;
    }
    public static void set(String key,String value) {
        assert "persist.sys.sagit.zram_gb".equals(key) || "persist.sys.sagit.flash_swap_gb".equals(key);
        if (denyWrite) throw new SecurityException();
        if (ignoreWrite) return;
        values.put(key,value);
    }
}
""",
    "android/os/UserHandle.java": "package android.os; public class UserHandle {public static final int USER_SYSTEM=0; public static int current; public static int myUserId(){return current;}}\n",
    "android/os/UserManager.java": "package android.os; public class UserManager {public boolean system=true,main=true,foreground=true; public boolean isSystemUser(){return system;} public boolean isMainUser(){return main;} public boolean isUserForeground(){return foreground;}}\n",
    "android/util/Log.java": "package android.util; public class Log {public static int w(String tag,String message,Throwable... e){return 0;}}\n",
    "android/widget/Toast.java": """
package android.widget;
public class Toast {
    public static final int LENGTH_LONG=1;
    public static int lastRes=0;
    public static CharSequence lastText=null;
    public static Toast makeText(android.content.Context context,int id,int duration){lastRes=id;return new Toast();}
    public static Toast makeText(android.content.Context context,CharSequence text,int duration){lastText=text;return new Toast();}
    public void show(){}
}
""",
    "androidx/annotation/NonNull.java": "package androidx.annotation; public @interface NonNull {}\n",
    "androidx/preference/Preference.java": """
package androidx.preference;
public class Preference {
    public boolean visible=true,enabled=true;
    public int summaryRes;
    public CharSequence summaryText;
    public void setVisible(boolean state){visible=state;}
    public boolean isVisible(){return visible;}
    public void setEnabled(boolean state){enabled=state;}
    public boolean isEnabled(){return enabled;}
    public void setSummary(int text){summaryRes=text;summaryText=null;}
    public void setSummary(CharSequence text){summaryText=text;summaryRes=0;}
    public interface OnPreferenceChangeListener {boolean onPreferenceChange(Preference p,Object v);}
}
""",
    "androidx/preference/ListPreference.java": """
package androidx.preference;
public class ListPreference extends Preference {
    public CharSequence[] entries;
    public CharSequence[] entryValues;
    public String value;
    public void setEntries(CharSequence[] e){entries=e;}
    public void setEntryValues(CharSequence[] v){entryValues=v;}
    public void setValue(String v){value=v;}
}
""",
    "com/android/settings/core/BasePreferenceController.java": """
package com.android.settings.core;
import android.content.Context;
import java.util.List;
public abstract class BasePreferenceController {
    public static final int AVAILABLE = 0, AVAILABLE_UNSEARCHABLE = 1,
            CONDITIONALLY_UNAVAILABLE = 2, UNSUPPORTED_ON_DEVICE = 3,
            DISABLED_FOR_USER = 4, DISABLED_DEPENDENT_SETTING = 5;
    protected final Context mContext;
    private final String key;
    public BasePreferenceController(Context context, String key) {
        mContext = context; this.key = key;
    }
    public abstract int getAvailabilityStatus();
    public void updateState(androidx.preference.Preference preference) {}
    public final boolean isAvailable() {
        int status = getAvailabilityStatus();
        return status == AVAILABLE || status == AVAILABLE_UNSEARCHABLE
                || status == DISABLED_DEPENDENT_SETTING;
    }
    public void updateNonIndexableKeys(List<String> keys) {
        int status = getAvailabilityStatus();
        if (status != AVAILABLE && status != DISABLED_DEPENDENT_SETTING) keys.add(key);
    }
}
""",
    "com/android/settings/dashboard/DashboardFragment.java": """
package com.android.settings.dashboard;
public abstract class DashboardFragment {
    public abstract int getMetricsCategory();
    protected abstract String getLogTag();
    protected abstract int getPreferenceScreenResId();
    protected boolean shouldSkipForInitialSUW() { return false; }
}
""",
    "com/android/settingslib/utils/ThreadUtils.java": """
package com.android.settingslib.utils;
public class ThreadUtils {
    public static java.util.ArrayDeque<Runnable> tasks=new java.util.ArrayDeque<>();
    public static java.util.concurrent.Executor getBackgroundExecutor(){return tasks::add;}
    public static void run(){tasks.remove().run();}
}
""",
}


def run_test(files, ids):
    combined = "\n".join(files[src] for src in sorted(JAVA_SOURCES))
    require(len(re.findall(r"\bSystemProperties\.set\s*\(", combined)) == 2,
            "expected exactly two independent request writers (ZRAM + Flash)")
    require(not re.search(r"Runtime\.getRuntime|ProcessBuilder|\.reboot\(|\.exec\(|PowerManager"
                          r"|android\.permission\.", combined), "unexpected power or shell API")
    sorted_ids = sorted(ids)
    fields = "\n".join(f"public static final int {name} = {i};"
                       for i, name in enumerate(sorted_ids, 1))
    cases = "\n".join(f'case {i}: return "{name}";'
                      for i, name in enumerate(sorted_ids, 1))
    resources = (
        "package com.android.settings; public final class R {"
        "public static final class xml { public static final int sagit_memory_expansion_settings = 1; }"
        "public static final class string {\n" + fields + "\n"
        "public static String nameOf(int id) { switch (id) {\n" + cases + "\ndefault: return \"?\"; }}\n"
        "}}\n"
    )
    with tempfile.TemporaryDirectory(prefix="sagit-settings-") as directory:
        sources = dict(STUBS)
        for src in JAVA_SOURCES:
            sources[src] = files[src]
        sources["com/android/settings/R.java"] = resources
        for name, content in sources.items():
            path = Path(directory) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        subprocess.run(["javac", "--release", "17", "-encoding", "UTF-8", "-proc:none",
                        "-Xlint:all", "-Werror", "-d", "classes", *sorted(sources)],
                       cwd=directory, check=True, timeout=45)
        subprocess.run(["java", "-ea", "-cp", "classes", "Check"],
                       cwd=directory, check=True, timeout=20)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    args = parser.add_mutually_exclusive_group()
    args.add_argument("path", nargs="?", type=Path, help=f"trusted patch file (default {PATCH})")
    args.add_argument("--patch", type=Path, help="trusted patch file")
    options = parser.parse_args()
    path = options.path or options.patch
    if path is None:
        path = next((d / PATCH for d in Path(__file__).resolve().parents if (d / PATCH).is_file()),
                    PATCH)
    files = extract(path.read_text(encoding="utf-8"))
    for layout in sorted(LAYOUTS):
        check_layout(layout, files[layout])
    check_subpage(files[SUBPAGE_XML])
    check_gateway(files[GATEWAY])
    ids = check_strings(files)
    print(f"PASS System layouts, subpage, gateway and {len(ids)} string IDs in {len(STRINGS)} locales",
          flush=True)
    run_test(files, ids)


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError, ET.ParseError, subprocess.SubprocessError) as error:
        sys.exit(f"FAIL {error}")
