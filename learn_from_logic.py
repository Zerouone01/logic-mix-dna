#!/usr/bin/env python3
"""
ZEROUONE Sound Engineer Learning Engine (`learn_from_logic.py`)
Self-contained Python 3 CLI (stdlib only) to learn and continuously refine
Yaroslav's personal mixing style from Logic Pro `.logicx` projects.

Usage:
  # Rebuild zerouone_dna.json from all Logic projects on T7 + Desktop
  python3 learn_from_logic.py --scan-dir "/path/to/LogicProjects" --extra-dir "/path/to/ExtraProjects"

  # Snapshot a single project (e.g. before or after Yaroslav's manual edits)
  python3 learn_from_logic.py --snapshot "/path/to/Track.logicx" --out before.json

  # Diff two snapshots ("запомни мои правки") -> shows exact plugins/presets Yaroslav changed!
  python3 learn_from_logic.py --diff before.json after.json
"""
import argparse, datetime, glob, json, os, plistlib, re, statistics, struct, sys
from collections import Counter, defaultdict

KNOWN_4CC = {
    ("VST ", "AT81"): "Antares: Auto-Tune Pro",
    ("VST ", "AT82"): "Antares: Auto-Tune Pro X",
    ("VST ", "AT90"): "Antares: Auto-Tune Pro 11",
    ("OekS", "Sth3"): "oeksound: soothe3",
    ("OekS", "Sth2"): "oeksound: soothe2",
    ("OekS", "SthB"): "oeksound: soothe2",
    ("OekS", "SpfA"): "oeksound: spiff",
    ("SSLN", "NBC2"): "SSL: Native Bus Compressor 2",
    ("iZtp", "ZBOZ"): "iZotope: Ozone 12",
    ("iZtp", "ZOZ1"): "iZotope: Ozone 11",
    ("iZtp", "TBC3"): "iZotope: Tonal Balance Control 3",
    ("iZtp", "TBC2"): "iZotope: Tonal Balance Control 2",
    ("iZtp", "INS0"): "iZotope: Insight 2",
    ("Brwx", "bxd3"): "Plugin Alliance: bx_digital V3",
    ("Brwx", "VSM3"): "Plugin Alliance: Vertigo VSM-3",
    ("Tdrl", "Td72"): "Tokyo Dawn Labs: TDR Infrasonic",
    ("Actz", "dxSU"): "Accentize: dxSplit",
    ("SlDg", "VMXR"): "Slate Digital: Virtual Mix Rack",
    ("SlDg", "FrAr"): "Slate Digital: Fresh Air",
    ("SlDg", "VscP"): "Slate Digital: VerbSuite Classics",
    ("SlDg", "MuMe"): "Slate Digital: Murda Melodies",
    ("SlDg", "MetT"): "Slate Digital: MetaTune",
    ("SlDg", "MetP"): "Slate Digital: MetaPitch",
    ("SlDg", "MOTT"): "Slate Digital: MO-TT",
    ("SToy", "EB  "): "Soundtoys: EchoBoy",
    ("SToy", "MCS "): "Soundtoys: MicroShift",
    ("SToy", "LMS "): "Soundtoys: Little MicroShift",
    ("SToy", "PMN "): "Soundtoys: PanMan",
    ("SToy", "DCAP"): "Soundtoys: Decapitator",
    ("SToy", "LAB "): "Soundtoys: Little AlterBoy",
    ("SToy", "CR  "): "Soundtoys: Crystallizer",
    ("SToy", "CRYS"): "Soundtoys: Crystallizer",
    ("UADx", "U3AN"): "UADx: Pultec EQP-1A EQ",
    ("UADx", "U39X"): "UADx: 1176LN Rev E",
    ("UADx", "U3A5"): "UADx: LA-2A Silver",
    ("UADx", "U3A4"): "UADx: LA-2A Tube",
    ("WsFy", "Tk25"): "Wavesfactory: Trackspacer 2.5",
    ("SndT", "dyeq"): "Soundtheory: Gullfoss",
    ("oDin", "vee3"): "Valhalla: VintageVerb",
    ("oDin", "shmr"): "Valhalla: Shimmer",
    ("SyAt", "VAUl"): "Synchro Arts: VocAlign 6",
    ("ksWV", "MXVS"): "Waves: RVox",
    ("ksWV", "NSHS"): "Waves: S1 Imager",
    ("ksWV", "L4PD"): "Waves: L4 Ultramaximizer",
    ("ksWV", "WD2S"): "Waves: Doubler2",
    ("ksWV", "WD4S"): "Waves: Doubler4",
    ("ksWV", "CVFS"): "Waves: IR1 Full",
    ("ksWV", "HBDS"): "Waves: H-Delay",
    ("ksWV", "GATS"): "Waves: C1 Gate",
    ("ksWV", "DSAS"): "Waves: DeEsser",
    ("ksWV", "ARDS"): "Waves: Abbey Road Saturator",
    ("ksWV", "SIBS"): "Waves: Sibilance",
    ("ksWV", "C76S"): "Waves: CLA-76",
    ("ksWV", "C2AS"): "Waves: CLA-2A",
}

def load_au_map():
    au_map = {}
    for base in ["/Library/Audio/Plug-Ins/Components", os.path.expanduser("~/Library/Audio/Plug-Ins/Components")]:
        if not os.path.isdir(base):
            continue
        for comp in glob.glob(os.path.join(base, "*.component")):
            ip = os.path.join(comp, "Contents", "Info.plist")
            if not os.path.exists(ip):
                continue
            try:
                with open(ip, "rb") as f:
                    pl = plistlib.load(f)
                for ac in pl.get("AudioComponents", []):
                    au_map[(ac.get("manufacturer", ""), ac.get("subtype", ""))] = ac.get("name", os.path.basename(comp))
            except Exception:
                pass
    return au_map

def i2cc(v):
    if isinstance(v, str):
        return v
    try:
        return struct.pack(">I", v & 0xffffffff).decode("latin1")
    except Exception:
        return str(v)

def clean_plugin_name(mfr, sub, au_map, hint=""):
    if (mfr, sub) in au_map:
        return au_map[(mfr, sub)]
    if (mfr, sub) in KNOWN_4CC:
        return KNOWN_4CC[(mfr, sub)]
    return f"{mfr.strip()}: {hint} ({sub.strip()})" if hint else f"{mfr.strip()}:{sub.strip()}"

def parse_au_params(pname, pl):
    out = {}
    preset = pl.get("name", "")
    if preset and preset not in ("Untitled", "Default Setting", "Factory Default", "Default", "Default.xml", ""):
        out["preset"] = preset
    jps = pl.get("jucePluginState")
    all_bytes = b"".join(v for v in pl.values() if isinstance(v, bytes))
    if isinstance(jps, bytes):
        if jps.startswith(b"{"):
            try:
                js = json.loads(jps.decode("utf-8", "ignore"))
                snaps = js.get("snapshots", [])
                idx = js.get("current_snapshot", 0)
                if snaps and idx < len(snaps):
                    sn = snaps[idx]
                    if sn.get("name") and sn["name"] not in ("Default", "Init", "#default"):
                        out["preset"] = sn["name"]
                    p = sn.get("params", {})
                    for k in ("Depth", "Attack", "Release", "Mix"):
                        if k in p:
                            out[k] = round(p[k], 2) if isinstance(p[k], float) else p[k]
            except Exception:
                pass
        elif b"<TDRInfrasonic" in jps:
            for attr in (b"freq", b"slope", b"phase"):
                m = re.search(attr + rb'="([^"]+)"', jps)
                if m:
                    out[attr.decode()] = m.group(1).decode()
    if "Virtual Mix Rack" in pname:
        mods = re.findall(rb"(FG-116[^\x00\"<]{0,16}|FG-401|FG-Stress|FG-N|FG-S|FG-A|FG-73|FG-76|FG-2A|FG-Bomber|Revival|Trimmer|VCC Channel|VCC Mixbuss|Custom Opto|CS-EQ|CS-Lift|AirEQ)", all_bytes)
        seen = []
        for m in mods:
            s = m.decode("ascii", "ignore").strip()
            if s and s not in seen:
                seen.append(s)
        if seen:
            out["vmr_modules"] = seen
    if "Trackspacer" in pname:
        for m in re.finditer(rb'(amount|ratio)="([^"]+)"', all_bytes, re.IGNORECASE):
            out["amount"] = m.group(2).decode("ascii", "ignore")
    if "Waves:" in pname:
        pm = re.search(rb'<PresetName>([^<]+)</PresetName>|PresetName="([^"]+)"|Name="([^"]{3,40})"', all_bytes)
        if pm:
            val = next((g.decode("utf-8", "ignore").strip() for g in pm.groups() if g), "")
            if val and val not in ("Default", "Init", "Setup A", "Setup B", "Full Reset"):
                out["preset"] = val
    return out

def classify_channel(custom_name, default_name, plugins):
    n = (custom_name or default_name or "").upper()
    dn = (default_name or "").upper()
    pstr = " ".join(p["plugin"] for p in plugins).upper()
    if "OUTPUT 1-2" in dn or "STEREO OUT" in n or n == "MASTER":
        return "STEREO_OUT"
    if any(k in n for k in ("MIX BUS", "MIXBUS", "SUM BUS", "MASTER BUS", "2BUS")):
        return "MIX_BUS"
    if any(k in n for k in ("REVERB", "VERB", "ROOM", "PLATE", "HALL", "VALHALLA", "SHIMMER", "РЕВЕР")):
        return "FX_REVERB"
    if any(k in n for k in ("DELAY", "DLY", "ECHO", "1/4", "1/8", "THROW", "SLAP", "ДИЛЕЙ")):
        return "FX_DELAY"
    if any(k in n for k in ("PARAL", "NY ", "CRUSH", "ПАРАЛ")):
        return "FX_PARALLEL"
    if any(k in n for k in ("WIDEN", "WIDTH", "MICROSHIFT", "CHORUS", "ШИРИН")):
        return "FX_WIDENER"
    if any(k in n for k in ("BEAT", "INSTR", "MINUS", "МИНУС", "БИТ", "DRUM", "808", "BASS", "PROD")):
        return "BEAT"
    if any(k in n for k in ("ALL VOC", "VOCAL BUS", "VOX BUS", "VOCALS BUS", "ALL VOX")):
        return "ALL_VOCALS"
    if any(k in n for k in ("ADLIB", "ЭДЛИБ", "АДЛИБ", "PUNCH", "ПАНЧ", "SFX", "S.DESIGN", "DESIGN", "DROP")):
        return "ADLIBS_FX"
    if any(k in n for k in ("DOUBL", "DBL", "ДАБЛ", "BACK", "БЭК", "HOOK", "ПРИПЕВ", "HARM", "LAYER")):
        return "DOUBLES_BACKS"
    if any(k in n for k in ("LEAD", "MAIN", "ЛИД", "ОСНОВ", "VOX", "VOCAL", "ВОКАЛ", "REC", "VERSE")):
        return "LEAD_VOCAL"
    if dn.startswith("AUX"):
        if any(k in pstr for k in ("VERBSUITE", "VALHALLA", "PRO-R", "CHROMAVERB", "IR1", "SUPERPLATE")) and "AUTO-TUNE" not in pstr and "METATUNE" not in pstr:
            return "FX_REVERB"
        if any(k in pstr for k in ("ECHOBOY", "TIMELESS", "H-DELAY")) and "AUTO-TUNE" not in pstr and "METATUNE" not in pstr:
            return "FX_DELAY"
        if any(k in pstr for k in ("MICROSHIFT", "DOUBLER", "S1 IMAGER")) and len(plugins) <= 3:
            return "FX_WIDENER"
        if any(k in pstr for k in ("AUTO-TUNE", "METATUNE", "RVOX", "FRESH AIR", "VIRTUAL MIX RACK", "CLA-76")):
            return "LEAD_VOCAL"
        if any(k in pstr for k in ("TRACKSPACER", "CLIPPER", "TRANSIENT")):
            return "BEAT"
        return "OTHER_AUX"
    if any(k in pstr for k in ("TRACKSPACER", "TRANSIENT", "CLIPPER")) and "AUTO-TUNE" not in pstr and "METATUNE" not in pstr:
        return "BEAT"
    if any(k in pstr for k in ("AUTO-TUNE", "METATUNE", "RVOX", "FRESH AIR", "VIRTUAL MIX RACK")):
        return "LEAD_VOCAL"
    return "OTHER_AUDIO"

def parse_logicx(bundle_path, au_map):
    alt0 = os.path.join(bundle_path, "Alternatives", "000")
    pdata_path = os.path.join(alt0, "ProjectData")
    meta_path = os.path.join(alt0, "MetaData.plist")
    if not os.path.exists(pdata_path):
        return None
    meta = {}
    if os.path.exists(meta_path):
        try:
            with open(meta_path, "rb") as f:
                md = plistlib.load(f)
            meta = {
                "bpm": md.get("BeatsPerMinute"),
                "key": f"{md.get('SongKey', '')} {md.get('SongGenderKey', '')}".strip(),
                "sr": md.get("SampleRate"),
                "tracks": md.get("NumberOfTracks"),
            }
        except Exception:
            pass
    with open(pdata_path, "rb") as f:
        data = f.read()
    ocuas = [m.start() for m in re.finditer(rb"OCuA", data)]
    if not ocuas:
        return None
    tail = data[ocuas[-1]:]
    name_map = {}
    for m in re.finditer(rb"([\x20-\x2f])\x12\x00\x00.{6}(.{2})", tail, re.DOTALL):
        pos = m.start()
        nlen = struct.unpack("<H", tail[pos+10:pos+12])[0]
        if 1 <= nlen <= 80 and pos + 12 + nlen + 4 <= len(tail):
            try:
                nm = tail[pos+12:pos+12+nlen].decode("utf-8")
                if all(ch.isprintable() for ch in nm):
                    pad = 1 if (nlen % 2 == 1) else 0
                    idx = struct.unpack("<H", tail[pos+12+nlen+pad:pos+12+nlen+pad+2])[0]
                    if 0 <= idx < len(ocuas):
                        name_map[idx] = nm
            except Exception:
                pass
    channels = []
    for idx, pos in enumerate(ocuas):
        nxt = ocuas[idx+1] if idx+1 < len(ocuas) else len(data)
        seg = data[pos:nxt]
        if len(seg) < 300:
            continue
        cm = re.search(rb"\x00([\x20-\x7e]{3,32})\x00", seg[8:140])
        default_name = cm.group(1).decode("ascii", "ignore").strip() if cm else ""
        custom_name = name_map.get(idx, "")
        ucuas = [m.start() for m in re.finditer(rb"UCuA", seg)]
        plugins = []
        for ui, up in enumerate(ucuas):
            unxt = ucuas[ui+1] if ui+1 < len(ucuas) else len(seg)
            useg = seg[up:unxt]
            if b"bplist00" in useg[:120]:
                continue
            found_au = False
            for xm in re.finditer(rb"<\?xml", useg):
                xp = xm.start()
                xe = useg.find(b"</plist>", xp)
                if xe == -1 or xe - xp > 2_000_000:
                    continue
                try:
                    pl = plistlib.loads(useg[xp:xe+8])
                    if isinstance(pl, dict) and "manufacturer" in pl and "subtype" in pl and "type" in pl:
                        mfr, sub = i2cc(pl["manufacturer"]), i2cc(pl["subtype"])
                        pre = useg[max(0, xp - 160):xp]
                        hints = [s.decode("ascii", "ignore").strip() for s in re.findall(rb"[A-Za-z0-9][A-Za-z0-9 \-\._]{2,28}", pre)
                                 if s not in (b"46ia", b"default.pst", b"UCuA") and not s.endswith(b".aupreset")]
                        pname = clean_plugin_name(mfr, sub, au_map, hints[-1] if hints else "")
                        params = parse_au_params(pname, pl)
                        plugins.append({"plugin": pname, "params": params})
                        found_au = True
                        break
                except Exception:
                    pass
            if not found_au:
                stock = re.findall(rb"(Channel EQ|Linear Phase EQ|Gain|Compressor|ChromaVerb|Space Designer|Stereo Delay|Tape Delay|Pitch Correction|DeEsser 2|DeEsser|Limiter|Adaptive Limiter|Multipressor|Noise Gate|Overdrive|Distortion|Chorus|Flanger|Direction Mixer|Loudness Meter)", useg[:260])
                if stock:
                    plugins.append({"plugin": f"Logic: {stock[0].decode('ascii')}", "params": {}})
        if plugins:
            channels.append({
                "name": custom_name or default_name,
                "default_name": default_name,
                "role": classify_channel(custom_name, default_name, plugins),
                "plugins": plugins,
            })
    mtime = os.path.getmtime(pdata_path)
    return {
        "project": os.path.basename(bundle_path).replace(".logicx", ""),
        "path": bundle_path,
        "date": datetime.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d"),
        "mtime": mtime,
        "meta": meta,
        "channels": channels,
    }

def cmd_scan(scan_dirs, out_path, corridor_path=None):
    au_map = load_au_map()
    bundles = []
    for root in scan_dirs:
        if not os.path.isdir(root):
            continue
        for dp, dns, _ in os.walk(root):
            for d in list(dns):
                if d.startswith("._"):
                    dns.remove(d); continue
                if d.endswith(".logicx"):
                    if "BACKUP" not in d.upper():
                        bundles.append(os.path.join(dp, d))
                    dns.remove(d)
    parsed = []
    for b in bundles:
        res = parse_logicx(b, au_map)
        if res and res["channels"]:
            parsed.append(res)
    parsed.sort(key=lambda x: x["mtime"], reverse=True)

    def agg(subset):
        role_plugs = defaultdict(Counter)
        all_plugs = Counter()
        soothe_p = Counter()
        waves_p = Counter()
        vmr_m = Counter()
        tdr_f, tdr_s, ts_a, sth_d = [], [], [], []
        for proj in subset:
            for ch in proj["channels"]:
                seen = set()
                for p in ch["plugins"]:
                    pn = p["plugin"].split(": ", 1)[-1]
                    all_plugs[p["plugin"]] += 1
                    if pn not in seen:
                        role_plugs[ch["role"]][pn] += 1
                        seen.add(pn)
                    pr = p.get("params", {})
                    if "soothe" in pn.lower():
                        if "preset" in pr: soothe_p[f"{pn} :: {pr['preset']}"] += 1
                        if "Depth" in pr: sth_d.append(float(pr["Depth"]))
                    if "Waves:" in p["plugin"] and "preset" in pr:
                        waves_p[f"{pn} :: {pr['preset']}"] += 1
                    for m in pr.get("vmr_modules", []):
                        vmr_m[m] += 1
                    if "Infrasonic" in pn and "freq" in pr:
                        try: tdr_f.append(float(pr["freq"])); tdr_s.append(float(pr["slope"]))
                        except Exception: pass
                    if "Trackspacer" in pn and "amount" in pr:
                        try: ts_a.append(float(pr["amount"]))
                        except Exception: pass
        return {
            "project_count": len(subset),
            "top_plugins": all_plugs.most_common(35),
            "by_role": {r: c.most_common(15) for r, c in role_plugs.items()},
            "signature_presets": {
                "soothe": soothe_p.most_common(12),
                "waves": waves_p.most_common(12),
                "vmr_modules": vmr_m.most_common(12),
            },
            "knob_medians": {
                "tdr_infrasonic_freq_hz": round(statistics.median(tdr_f), 1) if tdr_f else None,
                "tdr_infrasonic_slope_db": round(statistics.median(tdr_s), 1) if tdr_s else None,
                "trackspacer_amount": round(statistics.median(ts_a), 3) if ts_a else None,
                "soothe_depth": round(statistics.median(sth_d), 2) if sth_d else None,
            },
        }

    corridor_summary = None
    if corridor_path and os.path.exists(corridor_path):
        with open(corridor_path) as f:
            cr = json.load(f)
        if cr:
            corridor_summary = {
                "masters_analyzed": len(cr),
                "body_lufs_median": round(statistics.median([r["lufs_body"] for r in cr]), 2),
                "hook_st_lufs_median": round(statistics.median([r["lufs_st_max"] for r in cr]), 2),
                "crest_factor_median_db": round(statistics.median([r["crest_db"] for r in cr]), 2),
                "low_120hz_corr_median": round(statistics.median([r["low_corr"] for r in cr]), 3),
                "sub_20_60_side_pct_median": round(statistics.median([r["bands_side_pct"]["sub_20_60"] for r in cr]), 2),
            }

    dna = {
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "sources": scan_dirs,
        "all_projects_summary": agg(parsed),
        "recent_30_summary": agg(parsed[:30]),
        "acoustic_corridor": corridor_summary,
        "recent_15_projects": [
            {
                "date": p["date"],
                "project": p["project"],
                "meta": p["meta"],
                "channels": [
                    {"role": c["role"], "name": c["name"], "plugins": [x["plugin"].split(": ", 1)[-1] for x in c["plugins"]]}
                    for c in p["channels"]
                    if c["role"] not in ("OTHER_AUDIO",) or len(c["plugins"]) >= 2
                ],
            }
            for p in parsed[:15]
        ],
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(dna, f, ensure_ascii=False, indent=2)
    print(f"OK: Updated {out_path} from {len(parsed)} Logic Pro projects!")

def cmd_snapshot(bundle_path, out_path):
    au_map = load_au_map()
    res = parse_logicx(bundle_path, au_map)
    if not res:
        print(f"ERR: could not parse {bundle_path}", file=sys.stderr)
        sys.exit(1)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print(f"OK: Saved snapshot ({len(res['channels'])} channels) -> {out_path}")

def cmd_diff(before_path, after_path):
    with open(before_path) as f: b = json.load(f)
    with open(after_path) as f: a = json.load(f)
    bm = {c["name"]: c for c in b["channels"]}
    am = {c["name"]: c for c in a["channels"]}
    print(f"=== DIFF: {b['project']} ({b['date']}) -> {a['project']} ({a['date']}) ===")
    changes = 0
    for name in sorted(set(bm) | set(am)):
        bp = [f"{p['plugin'].split(': ',1)[-1]}{('['+p['params']['preset']+']') if p.get('params',{}).get('preset') else ''}" for p in bm.get(name, {}).get("plugins", [])]
        ap = [f"{p['plugin'].split(': ',1)[-1]}{('['+p['params']['preset']+']') if p.get('params',{}).get('preset') else ''}" for p in am.get(name, {}).get("plugins", [])]
        if bp != ap:
            changes += 1
            print(f"\n[{am.get(name, bm.get(name))['role']}] {name}:")
            print(f"  ДО   : {' -> '.join(bp) or '(пусто)'}")
            print(f"  ПОСЛЕ: {' -> '.join(ap) or '(пусто)'}")
    if changes == 0:
        print("Изменений в цепочках плагинов не найдено.")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan-dir", action="append", help="Directory containing .logicx projects")
    ap.add_argument("--extra-dir", action="append", default=[], help="Additional project directories")
    ap.add_argument("--out", default="./mix_dna.json")
    ap.add_argument("--corridor", default=None)
    ap.add_argument("--snapshot", help="Single .logicx bundle to snapshot")
    ap.add_argument("--diff", nargs=2, metavar=("BEFORE", "AFTER"), help="Diff two snapshots")
    args = ap.parse_args()
    if args.diff:
        cmd_diff(args.diff[0], args.diff[1])
    elif args.snapshot:
        cmd_snapshot(args.snapshot, args.out)
    elif args.scan_dir:
        cmd_scan(args.scan_dir + args.extra_dir, args.out, args.corridor)
    else:
        ap.print_help()

if __name__ == "__main__":
    main()
