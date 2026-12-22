#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Host Java 17 end-to-end test runner for SagitEarbudsPopup v2."""

from __future__ import annotations

from pathlib import Path
import tempfile

from check_common import run
from earbuds_android_stubs import ANDROID_STUBS
from earbuds_lifecycle_tests import LIFECYCLE_TEST_JAVA

COMPILED_CLASSES = (
    "EarbudsState.java",
    "BleAdRecordWalker.java",
    "AppleAirPodsParser.java",
    "SamsungBudsParser.java",
    "GoogleFastPairParser.java",
    "DomesticEarbudsParser.java",
    "EarbudsFilterPlanner.java",
    "AppleAapPacketParser.java",
    "AppleAapBatteryClient.java",
    "EarbudsConnectionMatcher.java",
    "EarbudsBondResolver.java",
    "EarbudsBleScanner.java",
    "PopupDebounceTracker.java",
    "EarbudsPrefs.java",
)

JAVA_TEST_HARNESS = r"""
package org.lineageos.sagit.earbuds;

import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothClass;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothProfile;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.*;

public final class EarbudsHostTest {
    private static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError(msg);
    }

    private static byte[] hex(String s) {
        String c = s.replace(" ", "");
        check((c.length() & 1) == 0, "odd hex");
        byte[] out = new byte[c.length() / 2];
        for (int i = 0; i < out.length; i++) {
            out[i] = (byte) Integer.parseInt(c.substring(i * 2, i * 2 + 2), 16);
        }
        return out;
    }

    private static byte[] ad(int type, byte[] body) {
        byte[] out = new byte[body.length + 2];
        out[0] = (byte) (body.length + 1);
        out[1] = (byte) type;
        System.arraycopy(body, 0, out, 2, body.length);
        return out;
    }

    private static byte[] mfgAd(int companyId, byte[] payload) {
        byte[] body = new byte[payload.length + 2];
        body[0] = (byte) (companyId & 0xFF);
        body[1] = (byte) ((companyId >>> 8) & 0xFF);
        System.arraycopy(payload, 0, body, 2, payload.length);
        return ad(0xFF, body);
    }

    private static byte[] svc16Ad(int uuid16, byte[] payload) {
        byte[] body = new byte[payload.length + 2];
        body[0] = (byte) (uuid16 & 0xFF);
        body[1] = (byte) ((uuid16 >>> 8) & 0xFF);
        System.arraycopy(payload, 0, body, 2, payload.length);
        return ad(0x16, body);
    }

    private static byte[] concat(byte[]... parts) {
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        for (byte[] p : parts) bos.write(p, 0, p.length);
        return bos.toByteArray();
    }

    private static boolean a17FilterMatches(List<EarbudsFilterPlanner.FilterSpec> specs, BleAdRecordWalker w) {
        for (EarbudsFilterPlanner.FilterSpec f : specs) {
            List<byte[]> blocks = f.serviceData ? w.getServiceData16(f.id) : w.getManufacturerData(f.id);
            for (byte[] blk : blocks) {
                if (blk.length < f.data.length) continue;
                boolean ok = true;
                for (int i = 0; i < f.data.length; i++) {
                    if ((blk[i] & f.mask[i]) != (f.data[i] & f.mask[i])) { ok = false; break; }
                }
                if (ok) return true;
            }
        }
        return false;
    }

    private static void testFilterBudgetAndRawWalker() {
        check(EarbudsBleScanner.MIN_RESTART_INTERVAL_MS >= 16_000L, "2-callback restart throttle >= 16s");
        for (int mask = 0; mask < 16; mask++) {
            boolean a = (mask & 1) != 0, s = (mask & 2) != 0, g = (mask & 4) != 0, d = (mask & 8) != 0;
            EarbudsFilterPlanner.DualFilterPlan plan = EarbudsFilterPlanner.planDualHardwareFilters(a, s, g, d);
            check(plan.totalCount() <= 5, "exceeded 5 APCF slots for mask=" + mask);
            check(mask == 0 ? plan.totalCount() == 0 : plan.totalCount() > 0, "bad empty filter invariant");
            if (s) {
                check(plan.activeSpecs.size() == 1 && plan.passiveSpecs.size() <= 4, "samsung active=1 passive<=4");
                EarbudsFilterPlanner.FilterSpec sf = plan.activeSpecs.get(0);
                check(!sf.serviceData && sf.id == 0x0075 && sf.data.length == 0 && sf.mask.length == 0,
                        "samsung empty data/mask passes ADV_IND+SCAN_RSP");
            } else {
                check(plan.activeSpecs.isEmpty() && plan.passiveSpecs.size() <= 5, "no samsung -> passive<=5");
            }
        }
        EarbudsFilterPlanner.DualFilterPlan domExtra = EarbudsFilterPlanner.planDualHardwareFilters(false, false, true, true);
        String sig = EarbudsFilterPlanner.buildFilterSignature(domExtra.passiveSpecs);
        check(domExtra.totalCount() == 5 && sig.contains("M:79a:0") && sig.contains("M:72f:0"), "dynamic OPPO/OnePlus slots: " + sig);

        byte[] samsungAdv = hex("42 09 81 02 14 15 03 21 01 09 AB 0C 01 46 06 3C DD 0A 00 00 00 00 A7 00");
        byte[] samsungRsp = hex("00 C3 A3 D7 B1 17 40 52 64 64 00 01 04");
        byte[] raw = concat(ad(0x01, hex("1A")), mfgAd(0x0075, samsungAdv),
                ad(0x0A, new byte[] { (byte) -5 }), mfgAd(0x0075, samsungRsp),
                ad(0x09, "Galaxy Buds2 Pro".getBytes(StandardCharsets.UTF_8)), new byte[] { 0x00, 0x05, (byte) 0xFF });
        BleAdRecordWalker w = BleAdRecordWalker.parse(raw);
        check(w.getManufacturerData(0x0075).size() == 2 && w.hasTxPowerLevel() && w.getTxPowerLevel() == -5, "walker multi-0xFF + tx");
        check("Galaxy Buds2 Pro".equals(w.getLocalName()), "walker local name");
        EarbudsFilterPlanner.DualFilterPlan allOn = EarbudsFilterPlanner.planDualHardwareFilters(true, true, true, true);
        check(allOn.totalCount() == 5 && a17FilterMatches(allOn.activeSpecs, w), "empty 0x0075 matches ADV_IND+SCAN_RSP");
        check(a17FilterMatches(allOn.activeSpecs, BleAdRecordWalker.parse(mfgAd(0x0075, samsungRsp))), "empty 0x0075 matches standalone SCAN_RSP");

        EarbudsState buds = EarbudsFilterPlanner.parseWalker(w, w.getLocalName(), null, -56, true, true, true, true, false);
        check(buds != null && buds.ecosystem == EarbudsState.Ecosystem.SAMSUNG && buds.modelName.equals("Galaxy Buds2 Pro") && buds.lidOpen, "buds2pro");
        check(buds.caseBattery == 64 && buds.leftBattery == 100 && buds.rightBattery == 100, "buds2pro bat");
        // #13 P1-F: Fail closed (false) on unverified SCAN_RSP[7] (0x52) charging bits!
        check(!buds.leftCharging && !buds.rightCharging && !buds.caseCharging, "buds2pro charging fail-closed");

        byte[] appleRaw = concat(mfgAd(0x004C, hex("10 05 01 02 03 04 05")),
                mfgAd(0x004C, hex("07 19 01 19 20 75 AA B9 31 00 04 67 9A 57 DF BE F6 90 52 B0 04 1F 8D 89 DA F4 9E")));
        BleAdRecordWalker aw = BleAdRecordWalker.parse(appleRaw);
        check(aw.getManufacturerData(0x004C).size() == 2 && a17FilterMatches(allOn.passiveSpecs, aw), "dual 0x004C walker+passive filter");
        EarbudsState ap4 = EarbudsFilterPlanner.parseWalker(aw, null, null, -60, true, true, true, true, false);
        check(ap4 != null && ap4.modelName.equals("AirPods 4") && ap4.leftBattery == 100 && ap4.caseBattery == 90, "dual 0x004C parse");

        byte[] gfpsRaw = concat(svc16Ad(0xFE2C, hex("00 40 11 22 33 44 33 5E DC CE")));
        BleAdRecordWalker gw = BleAdRecordWalker.parse(gfpsRaw);
        check(a17FilterMatches(allOn.passiveSpecs, gw), "0xFE2C passive filter match");
        EarbudsState gs = EarbudsFilterPlanner.parseWalker(gw, "Pixel Buds Pro 2", null, -55, true, true, true, true, false);
        check(gs != null && gs.leftBattery == 94 && gs.rightBattery == 92 && gs.caseBattery == 78, "gfps walker");

        // Redacted diagnostics: <=10B hex cap, AKF redacted, Samsung reassembly count.
        check(EarbudsFilterPlanner.formatHexPrefix(samsungAdv, 0, 20).length() == 20, "hex prefix capped at 10B");
        String fpDiag = EarbudsFilterPlanner.formatFastPairSummary(hex("00 40 11 22 33 44 33 5E DC CE"));
        check(fpDiag.contains("ltv=40,33") && !fpDiag.contains("11223344"), "GFPS AKF redacted: " + fpDiag);
        String samDiag = EarbudsFilterPlanner.formatSamsungSummary(w.getManufacturerData(0x0075));
        check(samDiag.startsWith("blks=2 4209"), "Samsung diag block count: " + samDiag);
    }

    private static void testAapPacketsAndExactMerge() {
        byte[] ack = hex("01 00 04 00 00 00 02 00 00 00 00 00 00 00");
        check(AppleAapPacketParser.isHandshakeAck(ack, ack.length), "AAP handshake ACK");
        check(!AppleAapPacketParser.isHandshakeAck(AppleAapPacketParser.PKT_HANDSHAKE, 16), "non-ACK rejected");

        // Vector 1: AirPods 4 3-item (R, L, Case order) -> L=87(false), R=91(false), Case=68(true).
        byte[] v1 = hex("04 00 04 00 04 00 03 02 01 5B 02 01 04 01 57 02 01 08 01 44 01 01");
        AppleAapPacketParser.BatterySnapshot s1 = AppleAapBatteryClient.parseBatteryPacket(v1, v1.length, EarbudsState.FormFactor.TWS_BUDS);
        check(s1 != null && s1.leftBattery == 87 && !s1.leftCharging && s1.rightBattery == 91 && !s1.rightCharging
                && s1.caseBattery == 68 && s1.caseCharging && s1.singleBattery == -1, "AAP vector 1 R,L,C");

        // Vector 2: Closed-case 0x04 Disconnected + 0xFF Loading -> L=80, R=-1, Case=-1 (NEVER 0%!), caseDisconnected=true.
        byte[] v2 = hex("04 00 04 00 04 00 03 04 01 50 02 01 02 01 FF 00 01 08 01 00 04 01");
        AppleAapPacketParser.BatterySnapshot s2 = AppleAapBatteryClient.parseBatteryPacket(v2, v2.length, EarbudsState.FormFactor.TWS_BUDS);
        check(s2 != null && s2.leftBattery == 80 && !s2.leftCharging && s2.rightBattery == -1
                && s2.caseBattery == -1 && !s2.caseCharging && s2.caseDisconnected,
                "AAP vector 2 0x04 disconnected != 0% and sets caseDisconnected");
        // Case 0xFF loading sentinel (status != 0x04) must NOT set caseDisconnected so 250ms settle still waits!
        byte[] v2Load = hex("04 00 04 00 04 00 02 04 01 50 02 01 08 01 FF 00 01");
        AppleAapPacketParser.BatterySnapshot s2Load = AppleAapBatteryClient.parseBatteryPacket(v2Load, v2Load.length, EarbudsState.FormFactor.TWS_BUDS);
        check(s2Load != null && s2Load.leftBattery == 80 && s2Load.caseBattery == -1 && !s2Load.caseDisconnected,
                "AAP case 0xFF loading keeps caseDisconnected=false");

        // Vector 3: Partial 1-item Case Delta -> L=-1, R=-1, Case=69(true) + mergeWith(s2) clears caseDisconnected.
        byte[] v3 = hex("04 00 04 00 04 00 01 08 01 45 01 01");
        AppleAapPacketParser.BatterySnapshot s3 = AppleAapBatteryClient.parseBatteryPacket(v3, v3.length, EarbudsState.FormFactor.TWS_BUDS);
        check(s3 != null && s3.leftBattery == -1 && s3.rightBattery == -1 && s3.caseBattery == 69 && s3.caseCharging && !s3.caseDisconnected, "AAP vector 3 case delta");
        AppleAapPacketParser.BatterySnapshot m23 = s2.mergeWith(s3);
        check(m23.leftBattery == 80 && m23.rightBattery == -1 && m23.caseBattery == 69 && m23.caseCharging && !m23.caseDisconnected, "AAP partial merge");

        // Vector 4: AirPods Max Single 0x01 -> Single=78(true) + HEADPHONES 0x02 fold + coalesced SDU + malformed.
        byte[] v4 = hex("04 00 04 00 04 00 01 01 01 4E 01 01");
        AppleAapPacketParser.BatterySnapshot s4 = AppleAapBatteryClient.parseBatteryPacket(v4, v4.length, EarbudsState.FormFactor.HEADPHONES);
        check(s4 != null && s4.singleBattery == 78 && s4.singleCharging && s4.leftBattery == -1, "AAP vector 4 Max single");
        byte[] beatsFold = hex("04 00 04 00 04 00 01 04 01 40 02 01");
        AppleAapPacketParser.BatterySnapshot sFold = AppleAapBatteryClient.parseBatteryPacket(beatsFold, beatsFold.length, EarbudsState.FormFactor.HEADPHONES);
        check(sFold != null && sFold.singleBattery == 64 && sFold.leftBattery == -1, "HEADPHONES 1-item fold");
        byte[] coalesced = concat(hex("04 00 04 00 09 00 01 02"), v3);
        AppleAapPacketParser.BatterySnapshot sCoal = AppleAapBatteryClient.parseBatteryPacket(coalesced, coalesced.length, EarbudsState.FormFactor.TWS_BUDS);
        check(sCoal != null && sCoal.caseBattery == 69, "coalesced SDU scan");
        check(AppleAapBatteryClient.parseBatteryPacket(hex("04 00 04 00 04 00 00 01 01 50 02 01"), 12, EarbudsState.FormFactor.TWS_BUDS) == null, "count=0 reject");
        check(AppleAapBatteryClient.parseBatteryPacket(hex("04 00 04 00 04 00 02 04 01 50 02 01"), 12, EarbudsState.FormFactor.TWS_BUDS) == null, "truncated reject");

        // EarbudsState.mergeWith: protect 1% BT/AAP slots from 10% BLE overwrite while filling unknown case=-1!
        EarbudsState btExact = new EarbudsState(EarbudsState.Ecosystem.APPLE, EarbudsState.Source.BLUETOOTH_CONNECTION,
                EarbudsState.FormFactor.TWS_BUDS, "bond:40:B3:FA:F0:B3:99", "Snow的AirPods",
                87, 91, -1, -1, false, false, false, false, true, -1, 0, false, "40:B3:FA:F0:B3:99", true);
        EarbudsState ble10 = new EarbudsState(EarbudsState.Ecosystem.APPLE, EarbudsState.Source.BLE_ADVERTISEMENT,
                EarbudsState.FormFactor.TWS_BUDS, "bond:40:B3:FA:F0:B3:99", "Snow的AirPods",
                90, 90, 70, -1, true, false, true, false, true, 1, -54, false, "40:B3:FA:F0:B3:99", true);
        EarbudsState mergedBtBle = btExact.mergeWith(ble10);
        check(mergedBtBle.leftBattery == 87 && !mergedBtBle.leftCharging && mergedBtBle.rightBattery == 91
                && mergedBtBle.caseBattery == 70 && mergedBtBle.caseCharging, "1% BT/AAP preserved over 10% BLE while case=-1 filled");
        EarbudsState mergedBleBt = ble10.mergeWith(btExact);
        check(mergedBleBt.leftBattery == 87 && mergedBleBt.rightBattery == 91 && mergedBleBt.caseBattery == 70
                && !mergedBleBt.sameBatteryDisplay(ble10), "1% AAP upgrades 10% BLE with !sameBatteryDisplay");
        check(mergedBleBt.sameBatteryDisplay(mergedBtBle), "sameBatteryDisplay equality");
    }

    private static void testAppleParser() {
        EarbudsState s = AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 24 20 75 89 67 03 00 00 11 22 33 44 55 66 77 88 99 AA BB CC DD EE FF 00"), -55);
        check(s != null && s.modelName.equals("AirPods Pro 2 (USB-C)") && !s.pairingMode && s.leftBattery == 90 && s.rightBattery == 80 && s.caseBattery == 70, "pro2");

        EarbudsState shortPair = AppleAirPodsParser.parseAdvertisement(
                hex("07 13 07 19 20 35 DF DE 46 76 CE 66 5C F4 6E BA B6 AC 1B 69 4C"), -58);
        check(shortPair != null && shortPair.pairingMode && shortPair.lidOpen && !shortPair.hasAnyBattery() && shortPair.modelName.equals("AirPods 4"), "short pair");
        EarbudsState legacy00 = AppleAirPodsParser.parseAdvertisement(
                hex("07 13 00 19 20 35 DF DE 46 76 CE 66 5C F4 6E BA B6 AC 1B 69 4C"), -58);
        check(legacy00 != null && legacy00.pairingMode && !legacy00.hasAnyBattery(), "prefix 0x00 pair");

        EarbudsState oneInCase = AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 19 20 32 89 47 02 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -58);
        check(oneInCase != null && oneInCase.lidOpen && oneInCase.caseBattery == 70, "single pod in open case");
        check(AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 19 20 10 99 0F 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -60) == null, "stale bit4");
        check(AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 19 20 2B 33 84 11 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -60) == null, "in-ear cached");

        check(AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 38 20 75 99 08 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -60).modelName.equals("Beats"), "0x3820");
        check(AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 41 20 75 99 08 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -60).modelName.equals("Apple / Beats Audio"), "0xXX20");
        check(AppleAirPodsParser.parseAdvertisement(
                hex("07 19 05 00 55 75 99 08 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -60) == null, "reject airtag");
        check(AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 0A 20 77 F7 1F 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -60) == null, "max worn");
        EarbudsState maxIdle = AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 0A 20 75 F7 1F 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -60);
        check(maxIdle != null && maxIdle.formFactor == EarbudsState.FormFactor.HEADPHONES && maxIdle.singleBattery == 70, "max idle");
    }

    private static void testSamsungFastPairDomestic() {
        byte[] closedAdv = hex("42 09 81 02 14 15 03 21 01 C9 AB 0C 01 46 06 BC DD 0A 00 00 00 00 A7 00");
        check(!SamsungBudsParser.parseAdvertisement(closedAdv, null, null, -55).lidOpen, "samsung state==3 lidOpen=false");
        // #13 P1-F: adv[15]=0xBC (notInvited) returns lidOpen=false to dismiss & re-arm immediately!
        byte[] uninvited = hex("42 09 81 02 14 15 03 21 01 09 AB 0C 01 46 06 BC DD 0A 00 00 00 00 A7 00");
        EarbudsState sNotInv = SamsungBudsParser.parseAdvertisement(uninvited, null, null, -55);
        check(sNotInv != null && !sNotInv.lidOpen, "samsung 0xBC emits lidOpen=false");
        byte[] openAdv = hex("42 09 81 02 14 15 03 21 01 09 AB 0C 01 46 06 3C 12 34 00 00 00 00 A7 00");
        byte[] badRsp = hex("00 C3 A3 D7 B1 17 70 00 64 64 00 01 04");
        EarbudsState sFallback = SamsungBudsParser.parseAdvertisement(openAdv, badRsp, null, -55);
        check(sFallback != null && sFallback.modelName.equals("Galaxy Buds") && !sFallback.hasAnyBattery(), "samsung fallback + bad rsp");

        // Fast Pair: 0x34 HIDE_UI, len=1/2/3, 0xF0 version mask (0x10 rejected, 0x0F allowed), empty Octet-1 Account Key Filter!
        EarbudsState hide = GoogleFastPairParser.parseAdvertisement(hex("00 40 11 22 33 44 34 5E DC CE"), "Pixel Buds Pro 2", null, -54, false);
        check(hide != null && !hide.lidOpen && hide.leftBattery == 94, "gfps 0x34 lidOpen=false");
        EarbudsState hp1 = GoogleFastPairParser.parseAdvertisement(hex("0F 40 11 22 33 44 13 D8 37 D4 46 A7"), null, null, -54, false);
        check(hp1 != null && hp1.formFactor == EarbudsState.FormFactor.HEADPHONES && hp1.singleBattery == 88 && hp1.singleCharging, "gfps len=1 + 0x0F flags");
        check(hp1.modelName.equals("Sony WH-1000XM5") && hp1.deviceKey.equals("gfps:D446A7"), "gfps LTV 0x07");
        EarbudsState emptyAk = GoogleFastPairParser.parseAdvertisement(hex("00 00 33 5E DC CE"), "Pixel Buds Pro 2", null, -54, false);
        check(emptyAk != null && emptyAk.leftBattery == 94 && emptyAk.rightBattery == 92 && emptyAk.caseBattery == 78, "gfps empty Octet-1 account key");
        check(GoogleFastPairParser.parseAdvertisement(hex("10 40 11 22 33 44 33 50 50 50"), null, null, -54, false) == null, "gfps 0xF0 rejects 0x10");
        check(GoogleFastPairParser.parseAdvertisement(hex("74 F4 92"), null, null, -50, false) == null, "gfps gms-on skip");
        check(GoogleFastPairParser.parseAdvertisement(hex("74 F4 92"), null, null, -50, true).pairingMode, "gfps gms-off pair");

        // Domestic: vivo=0x0837, OnePlus=0x072F, QuickBuds 0x98, unified xiaomi:XXXX, non-audio rejections.
        check(DomesticEarbudsParser.VIVO_MANUFACTURER_ID == 0x0837 && DomesticEarbudsParser.ONEPLUS_MANUFACTURER_ID == 0x072F, "vivo+oneplus ids");
        EarbudsState oppo = DomesticEarbudsParser.parseOppoOnePlusManufacturer(0x079A, hex("11 22 33 00 00 98 01 00"), null, -55);
        check(oppo != null && oppo.deviceKey.equals("oppo:112233") && !oppo.hasAnyBattery(), "oppo quickbuds");
        check(DomesticEarbudsParser.parseOppoOnePlusManufacturer(0x079A, hex("11 22 33 00 00 98 01 00"), "OPPO Watch 4", -55) == null, "reject OPPO Watch");
        check(DomesticEarbudsParser.parseOppoOnePlusManufacturer(0x072F, hex("AA BB CC 01 02 98 03 00"), "OnePlus Pad", -55) == null, "reject OnePlus Pad");
        check(DomesticEarbudsParser.parseXiaomiManufacturer(hex("01 00 34 12"), "Mi Air Purifier 4", -55) == null, "reject Mi Air Purifier");
        check(DomesticEarbudsParser.parseXiaomiManufacturer(hex("01 00 34 12"), "Mi Air Conditioner", -55) == null, "reject Mi Air Conditioner");
        EarbudsState mi2 = DomesticEarbudsParser.parseXiaomiManufacturer(hex("01 00 34 12"), "Mi Air 2", -55);
        EarbudsState x2 = DomesticEarbudsParser.parseXiaomiFastConnect(hex("01 00 34 12"), "Redmi Buds 5 Pro", -55);
        check(mi2 != null && x2 != null && mi2.deviceKey.equals("xiaomi:1234") && mi2.deviceKey.equals(x2.deviceKey), "unified xiaomi key");
        check(DomesticEarbudsParser.parseXiaomiManufacturer(hex("01 08 34 12"), "Redmi Buds 5 Pro", -55) == null, "xiaomi enc");
    }

    private static void testConnectionMatcherAndCta() {
        EarbudsState gen = EarbudsConnectionMatcher.classifyConnected(
                "11:22:33:44:55:66", "Snow's Headphones", "Snow's Headphones", null, null, Collections.emptyList(),
                true, true, 80, 91, 89, 64, true, false, true, false);
        check(gen != null && gen.ecosystem == EarbudsState.Ecosystem.GENERIC_AUDIO && gen.leftBattery == 91 && gen.caseCharging, "generic untethered");
        EarbudsState samUuid = EarbudsConnectionMatcher.classifyConnected(
                "11:22:33:44:55:77", "My Earbuds", "My Earbuds", null, null,
                List.of("2e73a4ad-332d-41fc-90e2-16bef06523f2"), true, false, 70, -1, -1, -1, false, false, false, false);
        check(samUuid != null && samUuid.ecosystem == EarbudsState.Ecosystem.SAMSUNG, "samsung uuid");

        BluetoothAdapter adapter = new BluetoothAdapter();
        BluetoothDevice dev = new BluetoothDevice();
        dev.addr = "40:B3:FA:F0:B3:99"; dev.name = "Snow的AirPods";
        dev.bondState = BluetoothDevice.BOND_BONDING;
        dev.btClass = new BluetoothClass(BluetoothClass.Device.AUDIO_VIDEO_HEADPHONES);
        adapter.devices.put(dev.addr, dev);
        check(EarbudsConnectionMatcher.fromConnectedDevice(dev, 88) == null, "BOND_BONDING rejected");
        dev.bondState = BluetoothDevice.BOND_BONDED;
        EarbudsState bondedConn = EarbudsConnectionMatcher.fromConnectedDevice(dev, 88);
        check(bondedConn != null && bondedConn.singleBattery == 88 && bondedConn.deviceKey.equals("bond:40:B3:FA:F0:B3:99"), "cached HFP");

        Context fakeCtx = new Context() {
            @Override public Context getApplicationContext() { return this; }
            @Override public SharedPreferences getSharedPreferences(String n, int m) { return null; }
            @Override public PackageManager getPackageManager() {
                return new PackageManager() {
                    @Override public ApplicationInfo getApplicationInfo(String p, int f) {
                        ApplicationInfo ai = new ApplicationInfo(); ai.enabled = true; return ai;
                    }
                };
            }
        };
        check(EarbudsBleScanner.isGmsEnabled(fakeCtx), "GMS enabled detection");
        EarbudsBondResolver resolver = new EarbudsBondResolver(fakeCtx, adapter);
        check(resolver.connectBondedDevice(dev.addr) && dev.connectCalls == 1, "BluetoothDevice.connect()");
        resolver.onProfileConnectionStateChanged(dev.addr, BluetoothProfile.A2DP, BluetoothProfile.STATE_CONNECTED);
        resolver.cacheBattery(dev.addr, 92);
        check(resolver.isProfileConnected(dev.addr) && resolver.getCachedBattery(dev.addr) == 92, "profile+battery tracked");
        resolver.onAclDisconnected(dev.addr);
        check(!resolver.isProfileConnected(dev.addr) && resolver.getCachedBattery(dev.addr) == -1, "disconnect cleanup");
        resolver.close();
    }

    private static void testDebounceAndPrefs() {
        PopupDebounceTracker t = new PopupDebounceTracker();
        EarbudsState open70 = new EarbudsState(EarbudsState.Ecosystem.APPLE, EarbudsState.Source.BLE_ADVERTISEMENT,
                EarbudsState.FormFactor.TWS_BUDS, "bond:40:B3:FA:F0:B3:99", "Snow的AirPods",
                90, 90, 70, -1, false, false, false, false, true, 1, -55, false, "40:B3:FA:F0:B3:99", false);
        check(t.evaluate(open70, 1_000L, -80, false, false) == PopupDebounceTracker.Decision.SHOW_NEW, "first show");
        EarbudsState missingCase = new EarbudsState(EarbudsState.Ecosystem.APPLE, EarbudsState.Source.BLE_ADVERTISEMENT,
                EarbudsState.FormFactor.TWS_BUDS, "bond:40:B3:FA:F0:B3:99", "Snow的AirPods",
                90, 90, -1, -1, false, false, false, false, true, 1, -55, false, "40:B3:FA:F0:B3:99", false);
        check(t.evaluate(missingCase, 2_000L, -80, true, true) == PopupDebounceTracker.Decision.IGNORE, "P0-8 70->-1 stable");
        for (long ts = 12_000L; ts <= 40_000L; ts += 2_000L) {
            check(t.evaluate(open70, ts, -80, false, false) == PopupDebounceTracker.Decision.IGNORE, "P0-9 no 30s spam");
        }
        check(t.evaluate(open70, 66_000L, -80, false, false) == PopupDebounceTracker.Decision.SHOW_NEW, "absence >25s rearm");
        check(EarbudsPrefs.sanitizeRssi(-62) == EarbudsPrefs.RSSI_NEAR && EarbudsPrefs.sanitizeRssi(-70) == EarbudsPrefs.RSSI_NORMAL, "legacy rssi");
        check(EarbudsPrefs.sanitizeRssi(-78) == EarbudsPrefs.RSSI_FAR && EarbudsPrefs.sanitizeRssi(-80) == EarbudsPrefs.RSSI_NORMAL, "new rssi");
    }

    public static void main(String[] args) throws Exception {
        testFilterBudgetAndRawWalker();
        testAapPacketsAndExactMerge();
        testAppleParser();
        testSamsungFastPairDomestic();
        testConnectionMatcherAndCta();
        testDebounceAndPrefs();
        EarbudsLifecycleHostTest.runAll();
    }
}
"""


def run_host_java_tests(app: Path) -> None:
    """Compile and run 14 EarbudsPopup production classes + integration tests on host Java 17."""
    src_dir = app / "src/org/lineageos/sagit/earbuds"
    with tempfile.TemporaryDirectory(prefix="sagit-earbuds-host-test-") as tmp:
        root = Path(tmp)
        paths: list[Path] = []
        for rel, body in ANDROID_STUBS.items():
            dst = root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(body, encoding="utf-8")
            paths.append(dst)
        pkg = root / "org/lineageos/sagit/earbuds"
        pkg.mkdir(parents=True, exist_ok=True)
        for name in COMPILED_CLASSES:
            dst = pkg / name
            dst.write_text((src_dir / name).read_text(encoding="utf-8"), encoding="utf-8")
            paths.append(dst)
        for fname, source in (
            ("EarbudsLifecycleHostTest.java", LIFECYCLE_TEST_JAVA),
            ("EarbudsHostTest.java", JAVA_TEST_HARNESS),
        ):
            tf = pkg / fname
            tf.write_text(source, encoding="utf-8")
            paths.append(tf)
        run("javac", "--release", "17", "-Xlint:all", "-Werror", "-proc:none", *paths, cwd=root, timeout=45)
        run("java", "-cp", root, "org.lineageos.sagit.earbuds.EarbudsHostTest", cwd=root, timeout=15)
