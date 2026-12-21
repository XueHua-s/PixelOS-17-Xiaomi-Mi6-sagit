#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Minimal Android 17 framework stubs for host Java 17 testing of SagitEarbudsPopup."""

from __future__ import annotations

ANDROID_STUBS: dict[str, str] = {
    "android/app/KeyguardManager.java": (
        "package android.app;\n"
        "public class KeyguardManager {\n"
        "  public boolean locked;\n"
        "  public boolean isKeyguardLocked() { return locked; }\n"
        "}\n"
    ),
    "android/content/Context.java": (
        "package android.content;\n"
        "import android.content.pm.PackageManager;\n"
        "public interface Context {\n"
        "  int MODE_PRIVATE = 0;\n"
        "  Context getApplicationContext();\n"
        "  SharedPreferences getSharedPreferences(String n, int m);\n"
        "  PackageManager getPackageManager();\n"
        "}\n"
    ),
    "android/content/SharedPreferences.java": (
        "package android.content;\n"
        "public interface SharedPreferences {\n"
        "  boolean getBoolean(String k, boolean d); int getInt(String k, int d); Editor edit();\n"
        "  interface Editor { Editor putBoolean(String k, boolean v); Editor putInt(String k, int v); void apply(); }\n"
        "}\n"
    ),
    "android/content/pm/ApplicationInfo.java": (
        "package android.content.pm;\n"
        "public class ApplicationInfo { public boolean enabled; }\n"
    ),
    "android/content/pm/PackageManager.java": (
        "package android.content.pm;\n"
        "public class PackageManager {\n"
        "  public static class NameNotFoundException extends Exception {\n"
        "    private static final long serialVersionUID = 1L;\n"
        "  }\n"
        "  public ApplicationInfo getApplicationInfo(String pkg, int flags) throws NameNotFoundException {\n"
        "    throw new NameNotFoundException();\n"
        "  }\n"
        "}\n"
    ),
    "android/os/Handler.java": (
        "package android.os;\n"
        "public class Handler {\n"
        "  public Handler(Looper l) {}\n"
        "  public boolean post(Runnable r) { r.run(); return true; }\n"
        "  public boolean postDelayed(Runnable r, long ms) { return true; }\n"
        "  public void removeCallbacks(Runnable r) {}\n"
        "  public void removeCallbacksAndMessages(Object token) {}\n"
        "}\n"
    ),
    "android/os/Looper.java": (
        "package android.os;\n"
        "public class Looper { public static Looper getMainLooper() { return new Looper(); } }\n"
    ),
    "android/os/ParcelUuid.java": (
        "package android.os;\n"
        "import java.util.UUID;\n"
        "public final class ParcelUuid {\n"
        "  private final UUID u;\n"
        "  public ParcelUuid(UUID u) { this.u = u; }\n"
        "  public UUID getUuid() { return u; }\n"
        "  public static ParcelUuid fromString(String s) { return new ParcelUuid(UUID.fromString(s)); }\n"
        "}\n"
    ),
    "android/os/PowerManager.java": (
        "package android.os;\n"
        "public class PowerManager {\n"
        "  public boolean interactive = true;\n"
        "  public boolean isInteractive() { return interactive; }\n"
        "}\n"
    ),
    "android/os/SystemClock.java": (
        "package android.os;\n"
        "public final class SystemClock {\n"
        "  public static long nowMs = 10_000L;\n"
        "  public static long elapsedRealtime() { return nowMs; }\n"
        "}\n"
    ),
    "android/util/Log.java": (
        "package android.util;\n"
        "public final class Log {\n"
        "  public static int i(String t, String m) { return 0; }\n"
        "  public static int w(String t, String m) { return 0; }\n"
        "  public static int w(String t, String m, Throwable e) { return 0; }\n"
        "}\n"
    ),
    "android/bluetooth/BluetoothStatusCodes.java": (
        "package android.bluetooth;\n"
        "public final class BluetoothStatusCodes { public static final int SUCCESS = 0; }\n"
    ),
    "android/bluetooth/BluetoothClass.java": (
        "package android.bluetooth;\n"
        "public final class BluetoothClass {\n"
        "  public static final class Device {\n"
        "    public static final int AUDIO_VIDEO_WEARABLE_HEADSET = 0x0404;\n"
        "    public static final int AUDIO_VIDEO_HEADPHONES = 0x0418;\n"
        "  }\n"
        "  private final int dc;\n"
        "  public BluetoothClass(int dc) { this.dc = dc; }\n"
        "  public int getDeviceClass() { return dc; }\n"
        "}\n"
    ),
    "android/bluetooth/BluetoothProfile.java": (
        "package android.bluetooth;\n"
        "import java.util.List;\n"
        "public interface BluetoothProfile {\n"
        "  int HEADSET = 1; int A2DP = 2;\n"
        "  int STATE_DISCONNECTED = 0; int STATE_CONNECTED = 2;\n"
        "  List<BluetoothDevice> getConnectedDevices();\n"
        "  interface ServiceListener {\n"
        "    void onServiceConnected(int profile, BluetoothProfile proxy);\n"
        "    void onServiceDisconnected(int profile);\n"
        "  }\n"
        "}\n"
    ),
    "android/bluetooth/BluetoothDevice.java": (
        "package android.bluetooth;\n"
        "import android.os.ParcelUuid;\n"
        "import java.util.HashMap; import java.util.Map;\n"
        "public class BluetoothDevice {\n"
        "  public static final int PHY_LE_1M = 1;\n"
        "  public static final int BOND_NONE = 10; public static final int BOND_BONDING = 11;\n"
        "  public static final int BOND_BONDED = 12;\n"
        "  public static final int METADATA_MANUFACTURER_NAME = 0; public static final int METADATA_MODEL_NAME = 1;\n"
        "  public static final int METADATA_IS_UNTETHERED_HEADSET = 6;\n"
        "  public static final int METADATA_UNTETHERED_LEFT_BATTERY = 10;\n"
        "  public static final int METADATA_UNTETHERED_RIGHT_BATTERY = 11;\n"
        "  public static final int METADATA_UNTETHERED_CASE_BATTERY = 12;\n"
        "  public static final int METADATA_UNTETHERED_LEFT_CHARGING = 13;\n"
        "  public static final int METADATA_UNTETHERED_RIGHT_CHARGING = 14;\n"
        "  public static final int METADATA_UNTETHERED_CASE_CHARGING = 15;\n"
        "  public static final int METADATA_MAIN_BATTERY = 18; public static final int METADATA_MAIN_CHARGING = 19;\n"
        "  public String addr; public String name; public String alias; public int bondState = BOND_BONDED;\n"
        "  public int battery = -1; public BluetoothClass btClass; public ParcelUuid[] uuids;\n"
        "  public final Map<Integer, byte[]> meta = new HashMap<>();\n"
        "  public int connectCalls; public int connectResult = BluetoothStatusCodes.SUCCESS;\n"
        "  public String getAddress() { return addr; }\n"
        "  public String getName() { return name; }\n"
        "  public String getAlias() { return alias != null ? alias : name; }\n"
        "  public int getBondState() { return bondState; }\n"
        "  public int getBatteryLevel() { return battery; }\n"
        "  public BluetoothClass getBluetoothClass() { return btClass; }\n"
        "  public ParcelUuid[] getUuids() { return uuids; }\n"
        "  public byte[] getMetadata(int key) { return meta.get(key); }\n"
        "  public int connect() { connectCalls++; return connectResult; }\n"
        "}\n"
    ),
    "android/bluetooth/BluetoothAdapter.java": (
        "package android.bluetooth;\n"
        "import android.bluetooth.le.BluetoothLeScanner;\n"
        "import android.content.Context;\n"
        "import java.util.*;\n"
        "public class BluetoothAdapter {\n"
        "  public boolean enabled = true;\n"
        "  public BluetoothLeScanner leScanner = new BluetoothLeScanner();\n"
        "  public final Map<String, BluetoothDevice> devices = new HashMap<>();\n"
        "  public int bondedQueryCalls;\n"
        "  public boolean isEnabled() { return enabled; }\n"
        "  public BluetoothLeScanner getBluetoothLeScanner() { return leScanner; }\n"
        "  public Set<BluetoothDevice> getBondedDevices() { bondedQueryCalls++; return new HashSet<>(devices.values()); }\n"
        "  public BluetoothDevice getRemoteDevice(String addr) { return devices.get(addr); }\n"
        "  public boolean getProfileProxy(Context c, BluetoothProfile.ServiceListener l, int p) { return true; }\n"
        "  public void closeProfileProxy(int p, BluetoothProfile proxy) {}\n"
        "  public static boolean checkBluetoothAddress(String a) { return a != null && a.length() == 17; }\n"
        "}\n"
    ),
    "android/bluetooth/le/BluetoothLeScanner.java": (
        "package android.bluetooth.le;\n"
        "import java.util.List;\n"
        "public class BluetoothLeScanner {\n"
        "  public int startCalls; public int stopCalls; public int lastFilterCount;\n"
        "  public void startScan(List<ScanFilter> f, ScanSettings s, ScanCallback cb) {\n"
        "    startCalls++; lastFilterCount = f != null ? f.size() : 0;\n"
        "  }\n"
        "  public void stopScan(ScanCallback cb) { stopCalls++; }\n"
        "}\n"
    ),
    "android/bluetooth/le/ScanCallback.java": (
        "package android.bluetooth.le;\n"
        "public abstract class ScanCallback {\n"
        "  public static final int SCAN_FAILED_ALREADY_STARTED = 1;\n"
        "  public static final int SCAN_FAILED_INTERNAL_ERROR = 3;\n"
        "  public void onScanResult(int t, ScanResult r) {}\n"
        "  public void onScanFailed(int e) {}\n"
        "}\n"
    ),
    "android/bluetooth/le/ScanFilter.java": (
        "package android.bluetooth.le;\n"
        "import android.os.ParcelUuid;\n"
        "public final class ScanFilter {\n"
        "  public static final class Builder {\n"
        "    public Builder setManufacturerData(int id, byte[] d, byte[] m) { return this; }\n"
        "    public Builder setServiceData(ParcelUuid u, byte[] d, byte[] m) { return this; }\n"
        "    public ScanFilter build() { return new ScanFilter(); }\n"
        "  }\n"
        "}\n"
    ),
    "android/bluetooth/le/ScanRecord.java": (
        "package android.bluetooth.le;\n"
        "public final class ScanRecord {\n"
        "  public byte[] bytes; public String name;\n"
        "  public byte[] getBytes() { return bytes; }\n"
        "  public String getDeviceName() { return name; }\n"
        "}\n"
    ),
    "android/bluetooth/le/ScanResult.java": (
        "package android.bluetooth.le;\n"
        "import android.bluetooth.BluetoothDevice;\n"
        "public final class ScanResult {\n"
        "  public ScanRecord record; public int rssi = -60; public BluetoothDevice device;\n"
        "  public ScanRecord getScanRecord() { return record; }\n"
        "  public int getRssi() { return rssi; }\n"
        "  public BluetoothDevice getDevice() { return device; }\n"
        "}\n"
    ),
    "android/bluetooth/le/ScanSettings.java": (
        "package android.bluetooth.le;\n"
        "public final class ScanSettings {\n"
        "  public static final int SCAN_MODE_BALANCED = 1;\n"
        "  public static final int CALLBACK_TYPE_ALL_MATCHES = 1;\n"
        "  public static final int MATCH_MODE_AGGRESSIVE = 1;\n"
        "  public static final class Builder {\n"
        "    public Builder setScanMode(int m) { return this; }\n"
        "    public Builder setCallbackType(int c) { return this; }\n"
        "    public Builder setMatchMode(int m) { return this; }\n"
        "    public Builder setLegacy(boolean l) { return this; }\n"
        "    public Builder setPhy(int p) { return this; }\n"
        "    public ScanSettings build() { return new ScanSettings(); }\n"
        "  }\n"
        "}\n"
    ),
    "org/lineageos/sagit/earbuds/EarbudsUiHelper.java": (
        "package org.lineageos.sagit.earbuds;\n"
        "import android.content.Context;\n"
        "public final class EarbudsUiHelper {\n"
        "  public static boolean hasBluetoothScan(Context c) { return true; }\n"
        "  public static boolean hasBluetoothConnect(Context c) { return true; }\n"
        "}\n"
    ),
}
