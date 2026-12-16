#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check the sagit Settings patch with Python 3 and JDK 17+.

Run with no arguments inside the project or pass a path to a trusted patch.
The controller is compiled and executed with small Android test doubles.
This checks the supplied hunks, not whether Settings builds on the device.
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
CONTROLLER = "com.android.settings.system.SagitMemoryExpansionPreferenceController"
SOURCE = "src/" + CONTROLLER.replace(".", "/") + ".java"
LAYOUTS = {"res/xml/system_dashboard_fragment" + suffix + ".xml" for suffix in ("", "_desktop")}
LOCALES = {
    "": ("Memory expansion", "slower", "writes", "restart"),
    "-zh-rCN": ("内存扩展", "速度", "写入", "重启"),
    "-zh-rHK": ("記憶體擴充", "速度", "寫入", "重新啟動"),
    "-zh-rTW": ("記憶體擴充", "速度", "寫入", "重新啟動"),
}
STRINGS = {f"res/values{suffix}/{KEY}.xml": values for suffix, values in LOCALES.items()}
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*$")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def extract(text):
    """Read one additive hunk per file directly from git format-patch output."""
    files = {}
    for part in re.split(r"(?m)^diff --git ", text)[1:]:
        pair, *lines = part.splitlines()
        match = re.fullmatch(r"a/(\S+) b/\1", pair)
        require(match, f"unexpected diff paths {pair!r}")
        name = match[1]
        require(name not in files, f"duplicate diff for {name}")
        positions = [i for i, line in enumerate(lines) if line.startswith("@@ ")]
        require(len(positions) == 1, f"{name} needs one hunk")
        i = positions[0]
        hunk = HUNK.fullmatch(lines[i])
        require(hunk, f"invalid hunk header in {name}")
        old, new = int(hunk[2] or 1), int(hunk[4] or 1)
        created = name not in LAYOUTS
        before = "/dev/null" if created else "a/" + name
        require(lines[i-2:i] == ["--- " + before, "+++ b/" + name], f"bad headers in {name}")
        if created:
            require("new file mode 100644" in lines[:i] and hunk[1] == "0"
                    and old == 0 and hunk[3] == "1", f"expected a complete new file for {name}")
        body = lines[i+1:i+1+new]
        require(len(body) == new and all(line.startswith(("+", " ")) for line in body)
                and sum(line.startswith(" ") for line in body) == old, f"bad hunk in {name}")
        tail = lines[i+1+new:]
        require(not tail or tail[0] == "-- " or not tail[0].startswith(("+", "-", " ")), f"extra lines in {name}")
        if not created:
            added = [j for j, line in enumerate(body) if line.startswith("+")]
            require(added and added[-1] - added[0] + 1 == len(added)
                    and any("DateTimePreferenceController" in line for line in body[:added[0]])
                    and any('android:key="system_multiuser"' in line for line in body[added[-1]+1:]),
                    f"unexpected System placement in {name}")
        files[name] = "".join(line[1:] + "\n" for line in body if line.startswith("+"))
    expected = {SOURCE} | LAYOUTS | set(STRINGS)
    require(set(files) == expected, f"unexpected or missing files {sorted(set(files) ^ expected)}")
    return files


def check_layout(name, xml):
    android = "http://schemas.android.com/apk/res/android"
    settings = "http://schemas.android.com/apk/res-auto"
    root = ET.fromstring(f'<root xmlns:android="{android}" xmlns:settings="{settings}">'
                         + xml + "</root>")
    require(len(root) == 1 and root[0].tag == "SwitchPreferenceCompat", f"bad switch in {name}")
    expected = {
        f"{{{android}}}key": KEY,
        f"{{{android}}}title": f"@string/{KEY}_title",
        f"{{{android}}}icon": "@drawable/ic_settings_memory",
        f"{{{android}}}persistent": "false",
        f"{{{settings}}}controller": CONTROLLER,
    }
    require(root[0].attrib == expected, f"bad switch attributes in {name}")


def check_strings(files):
    ids = set(re.findall(r"\bR\.string\.(\w+)", files[SOURCE])) | {KEY + "_title"}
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
        require(set(strings) == ids, f"resource mismatch in {name}: {sorted(set(strings) ^ ids)}")
        require(strings[KEY + "_title"] == title, f"wrong title in {name}")
        for suffix in ("off", "starting", "low_space", "need_space"):
            require("5 GiB" in strings[KEY + "_" + suffix], f"missing 5 GiB in {name} {suffix}")
        for suffix in ("off", "active", "stopping"):
            require("1 GiB" in strings[KEY + "_" + suffix], f"missing 1 GiB in {name} {suffix}")
        for token in disclosures:
            require(token in strings[KEY + "_off"], f"missing disclosure {token!r} in {name}")
    return ids


STUBS = {
    "Check.java": """
import android.content.Context;
import android.os.*;
import android.widget.Toast;
import androidx.preference.TwoStatePreference;
import com.android.settings.system.SagitMemoryExpansionPreferenceController;
import com.android.settingslib.utils.ThreadUtils;
import static com.android.settings.R.string.*;
import java.util.*;
public class Check {
    private static final String support = "ro.sagit.memory_expand.supported";
    private static final String request = "persist.sys.sagit.memory_expand";
    private static final String actual = "sys.sagit.memory_expand";
    private static final String key = "sagit_memory_expansion";
    public static Context context=new Context();
    public static SagitMemoryExpansionPreferenceController ctl=new SagitMemoryExpansionPreferenceController(context,key);
    public static TwoStatePreference ui=new TwoStatePreference();
    public static void visible(boolean show){
        assert ctl.isAvailable()==show;
        List<String> excluded=new ArrayList<>();
        ctl.updateNonIndexableKeys(excluded);
        assert excluded.contains(key)!=show;
        ctl.updateState(ui);
        assert ui.visible==show;
        if(!show){
            assert !ctl.onPreferenceChange(ui,true);
            assert ThreadUtils.tasks.isEmpty();
        }
    }
    static void change(boolean state) {
        Toast.last = 0;
        boolean previous = ui.checked;
        int writes = SystemProperties.writes;
        assert !ctl.onPreferenceChange(ui, state);
        assert !ui.enabled && ui.checked == previous;
        assert !ctl.onPreferenceChange(ui, state);
        assert ThreadUtils.tasks.size() == 1 && SystemProperties.writes == writes;
        ThreadUtils.run();
        assert ui.enabled && ThreadUtils.tasks.isEmpty();
    }
    public static void main(String[] args){
        var props=SystemProperties.values;
        visible(false);
        props.put(support,"false"); visible(false);
        props.put(support,"1"); visible(false);
        props.put(support,"true"); visible(true);
        // No boot result has been published. Preserve the choice without inventing a result.
        assert !ui.checked && ui.enabled && ui.summary == sagit_memory_expansion_unknown;
        props.put(request,"1"); visible(true);
        assert ui.checked && ui.enabled && ui.summary == sagit_memory_expansion_unknown;
        props.remove(request); props.put(actual,"off"); visible(true);
        assert !ui.checked && ui.enabled && ui.summary == sagit_memory_expansion_off;
        assert !ctl.onPreferenceChange(ui, "1") && ThreadUtils.tasks.isEmpty();
        // Reject stale, still-visible rows if another user came to the foreground.
        context.users.foreground = false;
        assert !ctl.onPreferenceChange(ui, true) && ThreadUtils.tasks.isEmpty();
        context.users.foreground = true;
        var manager = context.users;
        context.users=null; visible(false); context.users=manager;
        Build.DEVICE="other"; visible(false); Build.DEVICE="sagit";
        UserHandle.current=10; visible(false); UserHandle.current=0;
        context.users.system=false; visible(false); context.users.system=true;
        context.users.main=false; visible(false); context.users.main=true;
        context.users.foreground=false; visible(false); context.users.foreground=true;
        SystemProperties.denyRead=support; visible(false); SystemProperties.denyRead=""; visible(true);
        assert props.get(request)==null && !ui.checked;
        StatFs.bytes=(5L<<30)-1;
        change(true); assert !ui.checked && Toast.last==sagit_memory_expansion_need_space;
        StatFs.bytes=(5L<<30); StatFs.error=true;
        change(true); assert !ui.checked && Toast.last==sagit_memory_expansion_save_failed;
        StatFs.error=false;
        assert !ctl.onPreferenceChange(ui,true);
        context.users.foreground=false; ThreadUtils.run(); assert !ui.visible;
        context.users.foreground=true; visible(true);
        assert SystemProperties.writes==0;
        SystemProperties.denyWrite=true; change(true);
        assert Toast.last==sagit_memory_expansion_save_failed && !ui.checked;
        SystemProperties.denyWrite=false; SystemProperties.ignoreWrite=true; change(true);
        assert Toast.last==sagit_memory_expansion_save_failed && !ui.checked;
        SystemProperties.ignoreWrite=false; change(true);
        assert "1".equals(props.get(request)) && ui.checked && ui.summary==sagit_memory_expansion_starting;
        props.put(actual,"low_space"); visible(true); assert ui.checked && ui.summary==sagit_memory_expansion_low_space;
        props.put(actual,"error"); visible(true); assert ui.checked && ui.summary==sagit_memory_expansion_failed;
        props.put(actual,"active"); visible(true); assert ui.checked && ui.summary==sagit_memory_expansion_active;
        props.put(actual,"bad"); visible(true); assert ui.checked && ui.summary==sagit_memory_expansion_unknown;
        props.put(actual,"active"); visible(true);
        StatFs.bytes=0; StatFs.error=true;
        change(false); assert "0".equals(props.get(request)) && !ui.checked && ui.summary==sagit_memory_expansion_stopping;
        props.put(actual,"error"); visible(true); assert !ui.checked && ui.summary==sagit_memory_expansion_cleanup;
        props.put(actual,"low_space"); visible(true); assert !ui.checked && ui.summary==sagit_memory_expansion_off;
        props.put(actual,"off"); visible(true); assert !ui.checked && ui.summary==sagit_memory_expansion_off;
        props.put(actual,"bad"); visible(true); assert !ui.checked && ui.summary==sagit_memory_expansion_unknown;
        SystemProperties.denyRead=actual; visible(true); assert !ui.enabled && ui.summary==sagit_memory_expansion_unavailable;
        assert !ctl.onPreferenceChange(ui,true) && ThreadUtils.tasks.isEmpty();
        SystemProperties.denyRead=request; visible(true); assert !ui.enabled && ui.summary==sagit_memory_expansion_unavailable;
        SystemProperties.denyRead=""; props.put(request,"invalid"); visible(true); assert !ui.enabled;
        assert !ctl.onPreferenceChange(ui,true) && ThreadUtils.tasks.isEmpty();
        assert SystemProperties.writes==2;
        System.out.println("PASS controller visibility, search, user switches, 5 GiB boundary, "
                + "write/readback errors, boot status and low-space disable");
    }
}
""",
    "android/content/Context.java": """
package android.content;
public class Context {
    public android.os.UserManager users = new android.os.UserManager();
    public <T> T getSystemService(Class<T> type){return type.cast(users);}
    public java.util.concurrent.Executor getMainExecutor(){return Runnable::run;}
}
""",
    "android/os/Build.java": """
package android.os; public class Build {public static String DEVICE="sagit";}
""",
    "android/os/Environment.java": """
package android.os; public class Environment {public static java.io.File getDataDirectory(){return new java.io.File("/data");}}
""",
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
    public static int writes=0;
    public static String get(String key) {return get(key,"");}
    public static String get(String key,String otherwise) {
        if(denyRead.equals(key)) throw new SecurityException();
        String value = values.get(key);
        return value == null || value.isEmpty() ? otherwise : value;
    }
    public static void set(String key,String value) {
        assert "persist.sys.sagit.memory_expand".equals(key);
        assert value.equals("1")||value.equals("0");
        if (denyWrite) throw new SecurityException();
        if (ignoreWrite) return;
        writes++;
        values.put(key,value);
    }
}
""",
    "android/os/UserHandle.java": """
package android.os; public class UserHandle {public static final int USER_SYSTEM=0; public static int current; public static int myUserId(){return current;}}
""",
    "android/os/UserManager.java": """
package android.os;
public class UserManager {
    public boolean system=true,main=true,foreground=true;
    public boolean isSystemUser(){return system;}
    public boolean isMainUser(){return main;}
    public boolean isUserForeground(){return foreground;}
}
""",
    "android/util/Log.java": """
package android.util; public class Log {public static int w(String tag,String message,Throwable... e){return 0;}}
""",
    "android/widget/Toast.java": """
package android.widget;
public class Toast {
    public static final int LENGTH_LONG=1;
    public static int last=0;
    public static Toast makeText(android.content.Context context,int id,int duration){last=id;return new Toast();}
    public void show(){}
}
""",
    "androidx/annotation/NonNull.java": """
package androidx.annotation; public @interface NonNull {}
""",
    "androidx/annotation/StringRes.java": """
package androidx.annotation; public @interface StringRes {}
""",
    "androidx/preference/Preference.java": """
package androidx.preference;
public class Preference {
    public boolean visible=true,enabled=true;
    public int summary;
    public void setVisible(boolean state){visible=state;}
    public boolean isVisible(){return visible;}
    public void setEnabled(boolean state){enabled=state;}
    public boolean isEnabled(){return enabled;}
    public void setSummary(int text){summary=text;}
    public interface OnPreferenceChangeListener {boolean onPreferenceChange(Preference p,Object v);}
}
""",
    "androidx/preference/TwoStatePreference.java": """
package androidx.preference;
public class TwoStatePreference extends Preference {
    public boolean checked=false;
    public void setChecked(boolean value){checked=value;}
}
""",
    "com/android/settings/core/BasePreferenceController.java": """
package com.android.settings.core;
import android.content.Context;
import java.util.List;

// Model the availability and search gates used for a personal profile in Settings.
public abstract class BasePreferenceController {
    public static final int AVAILABLE = 0, AVAILABLE_UNSEARCHABLE = 1,
            CONDITIONALLY_UNAVAILABLE = 2, UNSUPPORTED_ON_DEVICE = 3,
            DISABLED_FOR_USER = 4, DISABLED_DEPENDENT_SETTING = 5;
    protected final Context mContext;
    private final String key;
    public BasePreferenceController(Context context, String key) {
        mContext = context;
        this.key = key;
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
    "com/android/settingslib/utils/ThreadUtils.java": """
package com.android.settingslib.utils;
public class ThreadUtils {
    static public java.util.ArrayDeque<Runnable> tasks=new java.util.ArrayDeque<>();
    public static java.util.concurrent.Executor getBackgroundExecutor(){return tasks::add;}
    public static void run(){tasks.remove().run();}
}
""",
}


def run_test(controller, ids):
    require(len(re.findall(r"\bSystemProperties\.set\s*\(", controller)) == 1,
            "expected a single request writer")
    require(not re.search(r"Runtime\.getRuntime|ProcessBuilder|\.reboot\(|\.exec\(|PowerManager"
                          r"|android\.permission\.", controller), "unexpected power or shell API")
    fields = "\n".join(f"public static final int {name} = {i};"
                       for i, name in enumerate(sorted(ids), 1))
    resources = ("package com.android.settings; public final class R {"
                 "public static final class string {\n" + fields + "\n}}\n")
    with tempfile.TemporaryDirectory(prefix="sagit-settings-") as directory:
        sources = dict(STUBS)
        sources[SOURCE] = controller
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
    ids = check_strings(files)
    print(f"PASS System layouts and {len(ids)} string IDs in {len(STRINGS)} locales", flush=True)
    run_test(files[SOURCE], ids)


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError, ET.ParseError, subprocess.SubprocessError) as error:
        sys.exit(f"FAIL {error}")
