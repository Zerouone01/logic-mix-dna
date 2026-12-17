# Logic Mix DNA — `.logicx` Project Analyzer & Raw Stem Diagnostics

> **Pure-Python audio engineering toolkit that parses Apple Logic Pro `.logicx` bundles to extract your personal plugin-chain "DNA", diff manual mix revisions (before/after), and acoustically diagnose raw vocal & beat stems before you touch a single knob.**

### What It Does
1. **`.logicx` Project Scanner & Diff (`learn_from_logic.py`)**
   - Scans entire folders of Logic Pro sessions (`Alternatives/000/ProjectData`) without opening Logic Pro
   - Extracts BPM, key, sample rate, channel roles (`LEAD_VOCAL`, `DOUBLES_BACKS`, `ADLIBS_FX`, `BEAT`, `FX_REVERB`, `FX_DELAY`, `STEREO_OUT`), plugin order, and readable presets/parameters
   - Builds a `mix_dna.json` summary of your real-world mixing habits across 10s–100s of finished mixes
   - **Revision Diff (`--snapshot` + `--diff`):** Compare before vs after snapshots of a session to see every plugin added, removed, or tweaked
2. **Raw Stem Acoustic Diagnostics (`diagnose_raw_stems.py`)**
   - **Lead vocal:** RMS, Peak, Crest Factor, active dynamic spread (`P90–P10`), SNR, and 7-band tonal ratios (`mud_vs_pres`, `sib_vs_pres`, `air_vs_pres`)
   - **Beat / instrumental:** Integrated loudness (`LUFS`), Crest Factor, sub-`120 Hz` stereo phase correlation, and per-band `Side%` width (`sub / low / mid / pres`)
   - Prints actionable, data-driven chain hints (e.g. skip gates on clean SNR, single vs dual de-esser, Trackspacer depth, 2-stage vs 4-stage compression) — zero blind template copy-pasting

### Quick Start
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Diagnose raw vocal & beat stems before mixing
python diagnose_raw_stems.py --lead raw_lead.wav --beat raw_beat.wav

# 2. Scan a folder of Logic Pro projects into mix_dna.json
python learn_from_logic.py --scan-dir ~/Music/Logic --out mix_dna.json

# 3. Snapshot a project before/after a mixing pass and inspect exact diffs
python learn_from_logic.py --snapshot ~/Music/Logic/Song.logicx --out before.json
# ... tweak your mix in Logic Pro and save ...
python learn_from_logic.py --snapshot ~/Music/Logic/Song.logicx --out after.json
python learn_from_logic.py --diff before.json after.json
```

### Example Output (`diagnose_raw_stems.py`)
```text
=== RAW LEAD VOCAL DIAGNOSTIC ===
  RMS=-18.45 dB | Peak=-0.88 dB | Crest=17.57 dB | Dyn(P90-P10)=6.68 dB | SNR=162.9 dB
  Ratios: mud_vs_pres=+2.46 dB | sib_vs_pres=-12.94 dB | air_vs_pres=-14.92 dB
  DECISION HINTS:
    - CLEAN SNR -> SKIP gates/de-noisers
    - LOW SIBILANCE -> single gentle de-esser at end
    - EVEN DYNAMICS -> clean 2-stage comp

=== RAW BEAT DIAGNOSTIC ===
  LUFS=-7.75 | Crest=15.07 dB | Low<120Hz Corr=1.0 | Side%(sub/low/mid/pres)=0.0%/0.1%/30.1%/15.0%
    - DENSE VOCAL POCKET IN BEAT -> sidechain Trackspacer 7-12% from LEAD
```

### License
MIT
