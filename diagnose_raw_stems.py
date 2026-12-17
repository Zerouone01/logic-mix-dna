#!/usr/bin/env python3
"""
Raw Stem Pre-Mix Diagnostician for `звукорежиссер` (zerouone).
Runs BEFORE building any chain in Logic Pro so every plugin/preset choice is driven
by the actual audio problems of the raw LEAD and BEAT (zero blind copypaste!).

Usage:
  python3 diagnose_raw_stems.py --lead "/path/lead.wav" --beat "/path/beat.wav"

"""
import argparse, sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

BANDS = [
    ("sub_20_60",       20,    60),
    ("low_60_160",      60,   160),
    ("mud_160_450",    160,   450),
    ("mid_450_1500",   450,  1500),
    ("pres_1500_4500",1500,  4500),
    ("sib_4500_9000", 4500,  9000),
    ("air_9000_16000",9000, 16000),
]

def load_wav(path):
    sr, data = wavfile.read(path)
    if data.ndim == 1:
        data = np.stack([data, data], axis=1)
    elif data.shape[1] > 2:
        data = data[:, :2]
    if data.dtype == np.int16: x = data.astype(np.float64) / 32768.0
    elif data.dtype == np.int32: x = data.astype(np.float64) / 2147483648.0
    else:
        x = data.astype(np.float64)
        mx = np.max(np.abs(x))
        if mx > 4.0: x = x / mx
    return sr, x

def analyze(path):
    sr, x = load_wav(path)
    fl = int(0.25 * sr)
    n = len(x) // fl
    frames = x[:n * fl].reshape(n, fl, 2)
    f_db = 20.0 * np.log10(np.sqrt(np.mean(frames**2, axis=(1, 2)) + 1e-18))
    top_db = np.percentile(f_db, 95)
    act = f_db > (top_db - 22.0)
    qui = f_db < (top_db - 32.0)
    ax = frames[act].reshape(-1, 2)
    rms = float(10.0 * np.log10(np.mean(ax**2) + 1e-18))
    pk = float(20.0 * np.log10(np.max(np.abs(ax)) + 1e-18))
    dyn = float(np.percentile(f_db[act], 90) - np.percentile(f_db[act], 10))
    snr = float(np.percentile(f_db[act], 80) - (np.median(f_db[qui]) if np.sum(qui) >= 4 else -80.0))

    sos_hp = butter(2, 38.0 / (sr / 2), btype="highpass", output="sos")
    kw = sosfilt(sos_hp, ax, axis=0)
    lufs = float(-0.691 + 10.0 * np.log10(np.mean(kw[:, 0]**2) + np.mean(kw[:, 1]**2) + 1e-18))

    nfft = 8192
    freqs = np.fft.rfftfreq(nfft, 1.0 / sr)
    hann = np.hanning(nfft)
    step = max(nfft // 2, len(ax) // 80)
    pm = np.zeros_like(freqs); ps = np.zeros_like(freqs); cnt = 0
    for i in range(0, len(ax) - nfft, step):
        seg = ax[i:i+nfft]
        pm += np.abs(np.fft.rfft(0.5 * (seg[:, 0] + seg[:, 1]) * hann))**2
        ps += np.abs(np.fft.rfft(0.5 * (seg[:, 0] - seg[:, 1]) * hann))**2
        cnt += 1
    pm /= max(cnt, 1); ps /= max(cnt, 1); pt = pm + ps
    tot = np.sum(pt[(freqs >= 20) & (freqs <= 16000)]) + 1e-18
    bands, side = {}, {}
    for bn, f0, f1 in BANDS:
        m = (freqs >= f0) & (freqs < f1)
        bands[bn] = round(float(10.0 * np.log10((np.sum(pt[m]) / tot) + 1e-18)), 2)
        side[bn] = round(float(100.0 * np.sum(ps[m]) / (np.sum(pt[m]) + 1e-18)), 1)

    sos_low = butter(2, 120.0 / (sr / 2), btype="lowpass", output="sos")
    low = sosfilt(sos_low, ax, axis=0)
    corr = float(np.corrcoef(low[:, 0], low[:, 1])[0, 1]) if np.std(low[:, 0]) > 1e-9 and np.std(low[:, 1]) > 1e-9 else 1.0

    return {
        "lufs": round(lufs, 2), "rms": round(rms, 2), "peak": round(pk, 2),
        "crest": round(pk - rms, 2), "dyn": round(dyn, 2), "snr": round(snr, 1),
        "low_corr": round(corr, 3), "bands": bands, "side": side,
        "mud_vs_pres": round(bands["mud_160_450"] - bands["pres_1500_4500"], 2),
        "sib_vs_pres": round(bands["sib_4500_9000"] - bands["pres_1500_4500"], 2),
        "air_vs_pres": round(bands["air_9000_16000"] - bands["pres_1500_4500"], 2),
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lead", help="Raw lead vocal WAV")
    ap.add_argument("--beat", help="Raw beat WAV")
    args = ap.parse_args()
    if args.lead:
        r = analyze(args.lead)
        print("=== RAW LEAD VOCAL DIAGNOSTIC ===")
        print(f"  RMS={r['rms']} dB | Peak={r['peak']} dB | Crest={r['crest']} dB | Dyn(P90-P10)={r['dyn']} dB | SNR={r['snr']} dB")
        print(f"  Bands: {r['bands']}")
        print(f"  Ratios: mud_vs_pres={r['mud_vs_pres']:+.2f} dB | sib_vs_pres={r['sib_vs_pres']:+.2f} dB | air_vs_pres={r['air_vs_pres']:+.2f} dB")
        recs = []
        if r["snr"] < 40 or r["rms"] < -32: recs.append("NOISY/QUIET -> add C1 Gate / NS1 / DeRoomPro2 + Gain before chain")
        else: recs.append("CLEAN SNR -> SKIP gates/de-noisers")
        if r["mud_vs_pres"] > 6.0: recs.append("MUDDY -> cut mud BEFORE comp (soothe3 'Less boom' + Pro-Q 4); prefer warm LA-2A if very muddy")
        elif r["mud_vs_pres"] < -2.0: recs.append("THIN VOICE -> warm body with Pultec; SKIP MO-TT to avoid harsh mids")
        if r["air_vs_pres"] < -16.0: recs.append("DARK AIR -> reach for Maag EQ4 (Air Band) and/or Pultec + Fresh Air")
        elif r["bands"]["air_9000_16000"] > -18.0: recs.append("ALREADY BRIGHT AIR -> SKIP Fresh Air!")
        if r["sib_vs_pres"] > -4.5: recs.append("SIBILANT -> double barrier: Sibilance/Pro-DS BEFORE comp + Pro-DS/soothe3 at end")
        elif r["sib_vs_pres"] < -12.0: recs.append("LOW SIBILANCE -> single gentle de-esser at end (e.g. Weiss Deess / light Pro-DS)")
        if r["dyn"] > 12.0: recs.append("WILD DYNAMICS -> 3-4 stage serial comp (Pro-C 3 -> CLA-76/1176 -> SPC404/LA-2A)")
        else: recs.append("EVEN DYNAMICS -> clean 2-stage comp (Pro-C 3 + RVox or 1176 + LA-2A)")
        print("  ZEROUONE DECISION HINTS:")
        for x in recs: print(f"    - {x}")
    if args.beat:
        b = analyze(args.beat)
        print("\n=== RAW BEAT DIAGNOSTIC ===")
        print(f"  LUFS={b['lufs']} | Crest={b['crest']} dB | Low<120Hz Corr={b['low_corr']} | Side%(sub/low/mid/pres)={b['side']['sub_20_60']}%/{b['side']['low_60_160']}%/{b['side']['mid_450_1500']}%/{b['side']['pres_1500_4500']}%")
        print(f"  Bands: {b['bands']}")
        if b["low_corr"] < 0.95 or b["side"]["sub_20_60"] > 1.0:
            print("    - WIDE/UNPHASED LOW END -> MUST mono-make <120Hz via bx_digital V3 + TDR Infrasonic!")
        if b["bands"]["pres_1500_4500"] > -16.0:
            print("    - DENSE VOCAL POCKET IN BEAT -> use Trackspacer 2.5 (7-12%) sidechained from LEAD!")
        else:
            print("    - OPEN BEAT MIDRANGE -> light Pro-Q 4 pocket or subtle Trackspacer (~5-7%) is plenty!")

if __name__ == "__main__":
    main()
