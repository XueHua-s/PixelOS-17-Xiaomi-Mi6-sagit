#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Host Java 17 lifecycle, bond-resolver, retry, and debounce regression tests."""

from __future__ import annotations

LIFECYCLE_TEST_JAVA = r"""
package org.lineageos.sagit.earbuds;

import android.app.KeyguardManager;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothClass;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothProfile;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanRecord;
import android.bluetooth.le.ScanResult;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.os.ParcelUuid;
import android.os.PowerManager;
import android.os.SystemClock;
import java.util.*;

public final class EarbudsLifecycleHostTest {
    private static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError(msg);
    }

    private static byte[] hex(String s) {
        String c = s.replace(" ", "");
        byte[] out = new byte[c.length() / 2];
        for (int i = 0; i < out.length; i++) {
            out[i] = (byte) Integer.parseInt(c.substring(i * 2, i * 2 + 2), 16);
        }
        return out;
    }

    private static final class MapPrefs implements SharedPreferences {
        final Map<String, Object> m = new HashMap<>();
        @Override public boolean getBoolean(String k, boolean d) { return m.containsKey(k) ? (Boolean) m.get(k) : d; }
        @Override public int getInt(String k, int d) { return m.containsKey(k) ? (Integer) m.get(k) : d; }
        @Override public Editor edit() {
            return new Editor() {
                @Override public Editor putBoolean(String k, boolean v) { m.put(k, v); return this; }
                @Override public Editor putInt(String k, int v) { m.put(k, v); return this; }
                @Override public void apply() {}
            };
        }
    }

    private static Context makeContext(SharedPreferences sp, boolean gmsEnabled) {
        return new Context() {
            @Override public Context getApplicationContext() { return this; }
            @Override public SharedPreferences getSharedPreferences(String n, int m) { return sp; }
            @Override public PackageManager getPackageManager() {
                return new PackageManager() {
                    @Override public ApplicationInfo getApplicationInfo(String p, int f) {
                        ApplicationInfo ai = new ApplicationInfo(); ai.enabled = gmsEnabled; return ai;
                    }
                };
            }
        };
    }

    static void testScannerRetryDestroyAndNotificationReconcile() {
        MapPrefs sp = new MapPrefs();
        Context ctx = makeContext(sp, true);
        EarbudsPrefs prefs = new EarbudsPrefs(ctx);
        PowerManager pm = new PowerManager();
        KeyguardManager km = new KeyguardManager();
        BluetoothAdapter adapter = new BluetoothAdapter();
        List<Boolean> scanStates = new ArrayList<>();
        EarbudsBleScanner.Listener listener = new EarbudsBleScanner.Listener() {
            @Override public void onEarbudsAdvertisement(EarbudsState s, String a) {}
            @Override public void onScanningChanged(boolean scanning) { scanStates.add(scanning); }
        };
        EarbudsBleScanner scanner = new EarbudsBleScanner(ctx, prefs, pm, km, adapter, listener);

        // #12 P1-1: startNow() must NOT zero retryAttempts; verify 10s -> 30s -> 30s -> stop (-1).
        scanner.startNow();
        scanner.handleScanFailed(ScanCallback.SCAN_FAILED_INTERNAL_ERROR);
        check(scanner.getRetryAttempts() == 1 && scanner.getLastScheduledRetryDelayMs() == 10_000L, "retry 1 = 10s");
        scanner.startNow();
        scanner.handleScanFailed(ScanCallback.SCAN_FAILED_ALREADY_STARTED);
        check(adapter.leScanner.stopCalls >= 1, "ALREADY_STARTED must call stopScan");
        check(scanner.getRetryAttempts() == 2 && scanner.getLastScheduledRetryDelayMs() == 30_000L, "retry 2 = 30s");
        scanner.startNow();
        scanner.handleScanFailed(ScanCallback.SCAN_FAILED_INTERNAL_ERROR);
        check(scanner.getRetryAttempts() == 3 && scanner.getLastScheduledRetryDelayMs() == 30_000L, "retry 3 = 30s");
        scanner.startNow();
        scanner.handleScanFailed(ScanCallback.SCAN_FAILED_INTERNAL_ERROR);
        check(scanner.getRetryAttempts() == 3 && scanner.getLastScheduledRetryDelayMs() == -1L, "capped after 3 retries");

        // Real scan result resets retryAttempts to 0.
        scanner.startNow();
        ScanResult sr = new ScanResult(); sr.record = new ScanRecord();
        scanner.handleScanResult(sr);
        check(scanner.getRetryAttempts() == 0, "real scan result resets retryAttempts");

        // #12 P2-4: stop() during mid-throttle silent stop must reconcile notification to idle (false).
        scanStates.clear();
        prefs.setSamsungEnabled(false);
        scanner.syncConfiguration(); // silent stopInternal(false), waiting on throttle
        check(!scanner.isScanning() && scanStates.isEmpty(), "silent restart did not flash idle");
        scanner.stop(); // SCREEN_OFF arrives during throttle
        check(scanStates.equals(List.of(false)), "stop during throttle must notify idle");

        // #12 P1-2: destroy() permanently blocks zombie scan restarts & handleScanFailed retries.
        int startsBefore = adapter.leScanner.startCalls;
        scanner.destroy();
        check(scanner.isDestroyed() && !scanner.canScanNow(), "destroyed state");
        scanner.handleScanFailed(ScanCallback.SCAN_FAILED_INTERNAL_ERROR);
        scanner.startNow();
        scanner.scheduleRefresh();
        scanner.syncConfiguration();
        check(adapter.leScanner.startCalls == startsBefore, "destroy blocks zombie startScan");
    }

    static void testBondResolverConflictsCrossEcoAndCache() {
        // #13 P1-A: Bonded AirPods Pro must NOT hijack or suppress brand-new unbonded AirPods 4 pairing!
        EarbudsConnectionMatcher.BondedDeviceInfo pro = new EarbudsConnectionMatcher.BondedDeviceInfo(
                "11:22:33:44:55:66", "Snow's AirPods Pro", "AirPods Pro", "", "airpods",
                false, false, true, EarbudsState.Ecosystem.APPLE, EarbudsState.FormFactor.TWS_BUDS);
        EarbudsState ap4Pair = AppleAirPodsParser.parseAdvertisement(
                hex("07 19 07 19 20 35 DF DE 46 76 CE 66 5C F4 6E BA B6 AC 1B 69 4C A7 D8 09 BF 9A 04"), -55);
        EarbudsState resPair = EarbudsBondResolver.resolveAgainstBonded(ap4Pair, "77:88:99:AA:BB:CC", List.of(pro));
        check(resPair.bondedAddress == null, "P1-A: new AirPods 4 must not bind to AirPods Pro");
        check(!EarbudsBondResolver.shouldSuppressBle(resPair, false, List.of(pro)), "P1-A: new AirPods 4 pairing must NOT be suppressed");

        // CAPod #603: Non-conflicting bonded connected "Snow的AirPods" DOES suppress AirPods 4 pairing frame.
        EarbudsConnectionMatcher.BondedDeviceInfo snowConn = new EarbudsConnectionMatcher.BondedDeviceInfo(
                "40:B3:FA:F0:B3:99", "Snow的AirPods", "Snow的AirPods", "", "airpods",
                false, false, true, EarbudsState.Ecosystem.APPLE, EarbudsState.FormFactor.TWS_BUDS);
        check(EarbudsBondResolver.shouldSuppressBle(ap4Pair, false, List.of(snowConn)), "P1-A: #603 connected Apple suppresses pairing");

        // #13 P1-A: Bonded Pixel Buds Pro must NOT hijack nearby Sony WF-1000XM5.
        EarbudsConnectionMatcher.BondedDeviceInfo pixel = new EarbudsConnectionMatcher.BondedDeviceInfo(
                "22:33:44:55:66:77", "Pixel Buds Pro", "Pixel Buds Pro", "", "pixel",
                false, true, false, EarbudsState.Ecosystem.GOOGLE, EarbudsState.FormFactor.TWS_BUDS);
        EarbudsState sony = GoogleFastPairParser.parseAdvertisement(hex("00 40 11 22 33 44 33 50 50 50 37 82 1F 66"), null, null, -55, false);
        check(EarbudsBondResolver.resolveAgainstBonded(sony, null, List.of(pixel)).bondedAddress == null, "P1-A: Pixel must not hijack Sony");

        // #12 P2-3: FormFactor & Domestic brand isolation (AirPods 4 != AirPods Max; Xiaomi != OPPO).
        EarbudsState max = AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 0A 20 75 F7 1F 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -58);
        check(EarbudsBondResolver.resolveAgainstBonded(max, null, List.of(snowConn)).bondedAddress == null, "P2-3: TWS must not bind HEADPHONES");
        EarbudsConnectionMatcher.BondedDeviceInfo redmi = new EarbudsConnectionMatcher.BondedDeviceInfo(
                "33:44:55:66:77:88", "Redmi Buds 5 Pro", "Redmi Buds 5 Pro", "", "xiaomi",
                false, false, false, EarbudsState.Ecosystem.DOMESTIC, EarbudsState.FormFactor.TWS_BUDS);
        EarbudsState oppo = DomesticEarbudsParser.parseOppoOnePlusManufacturer(0x079A, hex("11 22 33 00 00 98 01 00"), null, -55);
        check(EarbudsBondResolver.resolveAgainstBonded(oppo, null, List.of(redmi)).bondedAddress == null, "P2-3: Xiaomi must not bind OPPO");

        // #13 P1-B: Cross-ecosystem Fast Pair matching (Beats -> APPLE, OnePlus -> DOMESTIC, Soundcore -> GENERIC_AUDIO, never AirPods).
        EarbudsConnectionMatcher.BondedDeviceInfo beats = new EarbudsConnectionMatcher.BondedDeviceInfo(
                "AA:11:22:33:44:55", "Beats Studio Buds", "Beats Studio Buds", "", "beats",
                true, false, false, EarbudsState.Ecosystem.APPLE, EarbudsState.FormFactor.TWS_BUDS);
        EarbudsState gfpsBeats = GoogleFastPairParser.parseAdvertisement(hex("00 40 11 22 33 44 33 50 50 50 37 00 C9 5C"), null, null, -55, false);
        EarbudsState resBeats = EarbudsBondResolver.resolveAgainstBonded(gfpsBeats, null, List.of(beats));
        check("AA:11:22:33:44:55".equals(resBeats.bondedAddress) && resBeats.ecosystem == EarbudsState.Ecosystem.APPLE, "P1-B: Fast Pair Beats adopts APPLE");

        EarbudsConnectionMatcher.BondedDeviceInfo op2 = new EarbudsConnectionMatcher.BondedDeviceInfo(
                "BB:11:22:33:44:55", "OnePlus Buds Pro 2", "OnePlus Buds Pro 2", "", "oneplus",
                false, false, false, EarbudsState.Ecosystem.DOMESTIC, EarbudsState.FormFactor.TWS_BUDS);
        EarbudsState gfpsOp = GoogleFastPairParser.parseAdvertisement(hex("00 40 11 22 33 44 33 50 50 50 37 00 46 D0"), null, null, -55, false);
        EarbudsState resOp = EarbudsBondResolver.resolveAgainstBonded(gfpsOp, null, List.of(op2));
        check("BB:11:22:33:44:55".equals(resOp.bondedAddress) && resOp.ecosystem == EarbudsState.Ecosystem.DOMESTIC, "P1-B: Fast Pair OnePlus adopts DOMESTIC");

        EarbudsConnectionMatcher.BondedDeviceInfo sc = new EarbudsConnectionMatcher.BondedDeviceInfo(
                "CC:11:22:33:44:55", "Soundcore Liberty 4", "Soundcore Liberty 4", "", null,
                false, false, false, EarbudsState.Ecosystem.GENERIC_AUDIO, EarbudsState.FormFactor.TWS_BUDS);
        EarbudsState gfpsGeneric = GoogleFastPairParser.parseAdvertisement(hex("00 40 11 22 33 44 33 50 50 50"), null, null, -55, false);
        EarbudsState resSc = EarbudsBondResolver.resolveAgainstBonded(gfpsGeneric, null, List.of(sc));
        check("CC:11:22:33:44:55".equals(resSc.bondedAddress) && resSc.ecosystem == EarbudsState.Ecosystem.GOOGLE, "P1-B: Soundcore binds without untethered meta");
        check(EarbudsBondResolver.resolveAgainstBonded(gfpsGeneric, null, List.of(snowConn)).bondedAddress == null, "P1-B: Fast Pair never binds AirPods");

        // #13 P1-E: BluetoothDevice.getAlias() + Apple AAP UUID + 3s bonded snapshot cache.
        BluetoothAdapter adapter = new BluetoothAdapter();
        BluetoothDevice renamedAp = new BluetoothDevice();
        renamedAp.addr = "40:B3:FA:F0:B3:99";
        renamedAp.name = "Headset";
        renamedAp.alias = "小雪的耳机";
        renamedAp.uuids = new ParcelUuid[] { ParcelUuid.fromString(AppleAirPodsParser.AAP_UUID) };
        renamedAp.btClass = new BluetoothClass(BluetoothClass.Device.AUDIO_VIDEO_WEARABLE_HEADSET);
        adapter.devices.put(renamedAp.addr, renamedAp);
        EarbudsState aapConn = EarbudsConnectionMatcher.fromConnectedDevice(renamedAp, 75);
        check(aapConn != null && aapConn.ecosystem == EarbudsState.Ecosystem.APPLE && aapConn.modelName.equals("小雪的耳机"), "P1-E: AAP UUID + getAlias()");

        EarbudsBondResolver resolver = new EarbudsBondResolver(makeContext(new MapPrefs(), true), adapter);
        SystemClock.nowMs = 20_000L;
        EarbudsState ap4Open = AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 19 20 75 AA B9 31 00 04 67 9A 57 DF BE F6 90 52 B0 04 1F 8D 89 DA F4 9E"), -60);
        EarbudsState r1 = resolver.resolveBle(ap4Open, null);
        check("小雪的耳机".equals(r1.modelName) && adapter.bondedQueryCalls == 1, "P1-E: first bonded query");
        SystemClock.nowMs = 21_500L;
        resolver.resolveBle(ap4Open, null);
        check(adapter.bondedQueryCalls == 1, "P1-E: cached within 3s TTL (0 IPC)");
        resolver.invalidateBondedCache();
        resolver.resolveBle(ap4Open, null);
        check(adapter.bondedQueryCalls == 2, "P1-E: invalidated cache refreshes");
        resolver.close();
    }

    static void testDebouncePairingHandoffBystanderAndGlitch() {
        PopupDebounceTracker t = new PopupDebounceTracker();
        // #13 P1-C: Pairing card dismissed -> Classic BT connect 7.5s later MUST NOT be swallowed!
        EarbudsState pair = AppleAirPodsParser.parseAdvertisement(
                hex("07 19 07 19 20 35 DF DE 46 76 CE 66 5C F4 6E BA B6 AC 1B 69 4C A7 D8 09 BF 9A 04"), -58);
        check(t.evaluate(pair, 1_000L, -80, false, false, "AA:00:00:00:00:01") == PopupDebounceTracker.Decision.SHOW_NEW, "pairing show");
        EarbudsState btConn = AppleAirPodsParser.parseConnected("40:B3:FA:F0:B3:99", "Snow的AirPods", 90);
        check(t.evaluate(btConn, 8_500L, -80, false, false, null) == PopupDebounceTracker.Decision.SHOW_NEW, "P1-C: post-pairing BT connect must show");

        // #13 P1-D: Bystander closed-case RPA_2 while owner RPA_1 open (<600ms) -> IGNORE (no strobe)!
        t.reset();
        EarbudsState open = new EarbudsState(EarbudsState.Ecosystem.APPLE, EarbudsState.Source.BLE_ADVERTISEMENT,
                EarbudsState.FormFactor.TWS_BUDS, "bond:40:B3:FA:F0:B3:99", "Snow的AirPods",
                90, 90, 70, -1, false, false, false, false, true, -1, -55, false, "40:B3:FA:F0:B3:99", false);
        EarbudsState closed = new EarbudsState(EarbudsState.Ecosystem.APPLE, EarbudsState.Source.BLE_ADVERTISEMENT,
                EarbudsState.FormFactor.TWS_BUDS, "bond:40:B3:FA:F0:B3:99", "Snow的AirPods",
                90, 90, 70, -1, false, false, false, false, false, -1, -72, false, "40:B3:FA:F0:B3:99", false);
        check(t.evaluate(open, 1_000L, -80, false, false, "11:11:11:11:11:01") == PopupDebounceTracker.Decision.SHOW_NEW, "owner open");
        check(t.evaluate(closed, 1_300L, -80, true, true, "22:22:22:22:22:02") == PopupDebounceTracker.Decision.IGNORE, "P1-D: bystander close ignored");

        // #13 P1-D: Single transient close glitch followed by open <350ms cancels rearmedByLidClose!
        check(t.evaluate(closed, 2_000L, -80, true, true, "11:11:11:11:11:01") == PopupDebounceTracker.Decision.DISMISS, "glitch close");
        check(t.evaluate(open, 2_150L, -80, false, false, "11:11:11:11:11:01") == PopupDebounceTracker.Decision.IGNORE, "glitch cancel <350ms");
        check(t.evaluate(open, 3_500L, -80, false, false, "11:11:11:11:11:01") == PopupDebounceTracker.Decision.IGNORE, "P1-D: no phantom reopen after glitch");

        // #13 P1-D: Genuine 1.0s close + reopen (>= 750ms) re-arms cleanly!
        check(t.evaluate(closed, 5_000L, -80, false, false, "11:11:11:11:11:01") == PopupDebounceTracker.Decision.IGNORE, "real close");
        check(t.evaluate(open, 5_500L, -80, false, false, "11:11:11:11:11:01") == PopupDebounceTracker.Decision.IGNORE, "bounce <750ms");
        check(t.evaluate(open, 6_000L, -80, false, false, "11:11:11:11:11:01") == PopupDebounceTracker.Decision.SHOW_NEW, "P1-D: 1.0s reopen >=750ms fires");
    }

    public static void runAll() {
        testScannerRetryDestroyAndNotificationReconcile();
        testBondResolverConflictsCrossEcoAndCache();
        testDebouncePairingHandoffBystanderAndGlitch();
    }
}
"""
