#!/usr/bin/env python3
"""
h2c_preload.py - preload every right-side (Vortek) hotend during the H2C start sequence.

EXPERIMENTAL. Uses undocumented Bambu commands copied from the stock start/change G-code.

What it does
  Reads the sliced file, finds every filament mapped to the right extruder and the
  hotend ID the slicer uses for it, and inserts a load sequence for each one into the
  start G-code, inside the stock ";=== switch again ===" block (after its Z lift, before
  it reselects the initial filament). The first-used right filament is loaded last so
  it is the one left on the toolhead.

  Each preload uses the start-G-code form of M620.10 (no L parameter), so the firmware
  picks the flush amount, just as it does for the initial load.

  If the slicer put two filaments on the same hotend (; filament_nozzle_map), only the
  first one used on that hotend is preloaded. Never fails a slice: anything unexpected
  prints "h2c_preload: skipped - <reason>" and exits 0 with the file untouched.
  Must stay Python 3.9 compatible (macOS /usr/bin/python3) and standard-library only.

Usage
  Bambu Studio post-processing (Process > Others > Post-processing scripts):
      "C:\\Path\\To\\python.exe" "C:\\Path\\To\\h2c_preload.py";
      /usr/bin/python3 /path/to/h2c_preload.py;
    Studio appends the G-code path; the file is edited in place.

  Standalone on an exported file:
      python3 h2c_preload.py job.gcode.3mf      -> writes job_preload.gcode.3mf (MD5 updated)
      python3 h2c_preload.py plate_1.gcode      -> edits in place

Options
  --calibrate   also run the change-G-code flow calibration (M983.3) after each preload
  --dry-run     report what would be inserted, change nothing
"""
import hashlib
import re
import sys
import zipfile
from pathlib import Path

MARKER = ";============switch again=================="
TAG = "; H2C_PRELOAD"
MAX_RIGHT_HOTENDS = 6

RE_T = re.compile(r"^T(\d+) H(-?\d+)\s*$")
RE_FMAP = re.compile(r"^; filament_map = ([\d,]+)\s*$")


def build_block(lines, calibrate):
    """Return (insert_index, block_lines, report) or raise ValueError."""
    if any(l.startswith(TAG) for l in lines):
        raise ValueError("already preloaded (found %s marker)" % TAG)

    fmap = None
    for l in lines[:2000]:
        m = RE_FMAP.match(l)
        if m:
            fmap = [int(x) for x in m.group(1).split(",")]
            break
    if fmap is None:
        raise ValueError("no '; filament_map =' header line")

    try:
        exec_start = lines.index("; EXECUTABLE_BLOCK_START")
    except ValueError:
        raise ValueError("no EXECUTABLE_BLOCK_START")

    # First use order and hotend ID for each filament
    first_use, hotend = [], {}
    for l in lines[exec_start:]:
        m = RE_T.match(l)
        if m:
            f, h = int(m.group(1)), m.group(2)
            if f < len(fmap) and f not in hotend:
                hotend[f] = h
                first_use.append(f)

    right = [f for f in first_use if fmap[f] == 2]

    # Two filaments the slicer put on the same hotend: preloading both is pointless (the
    # second load overwrites the first), so keep only the first one used on each hotend.
    nmap = None
    for l in lines[:2000]:
        if l.startswith("; filament_nozzle_map = "):
            nmap = [x.strip() for x in l.split("=", 1)[1].split(",")]
            break
    if nmap and len(nmap) == len(fmap):
        seen, kept = {}, []
        for f in right:
            if nmap[f] in seen:
                print("h2c_preload: T%d shares hotend %s with T%d; it will still flush mid-print"
                      % (f, nmap[f], seen[nmap[f]]))
                continue
            seen[nmap[f]] = f
            kept.append(f)
        right = kept
    if len(right) < 2:
        raise ValueError("fewer than 2 right-side filaments; nothing to preload")
    if len(right) > MAX_RIGHT_HOTENDS:
        print("h2c_preload: %d right-side filaments, only %d hotends; preloading the first %d used"
              % (len(right), MAX_RIGHT_HOTENDS, MAX_RIGHT_HOTENDS))
        right = right[:MAX_RIGHT_HOTENDS]

    # Insert point: after the Z lift inside the first "switch again" block
    try:
        mi = lines.index(MARKER, exec_start)
    except ValueError:
        raise ValueError("stock '%s' block not found" % MARKER)
    ins = None
    for i in range(mi + 1, min(mi + 12, len(lines))):
        if lines[i].startswith("M1002 set_filament_type"):
            ins = i
            break
    if ins is None:
        raise ValueError("unexpected layout after switch-again marker")

    # Start-sequence flush parameters (M620.10 without L) - the ones used for the first load
    first_load = next(i for i in range(exec_start, ins) if lines[i].startswith("M620 S"))
    m62010 = [l for l in lines[exec_start:first_load] if l.startswith("M620.10 A")]
    if any(" L" in l for l in m62010) or len(m62010) != 2:
        raise ValueError("could not find start-sequence M620.10 lines")

    # The filament on the toolhead when the block runs is the initial filament
    initial = int(re.match(r"M620 S(\d+)A", lines[first_load]).group(1))

    # Per-outgoing-filament cut/retract settings copied from the slicer's own change blocks
    out_cfg = {}
    try:
        body = lines.index(MARKER, mi + 1) + 1   # past the start sequence
    except ValueError:
        body = ins
    for i in range(body, len(lines)):
        if lines[i].startswith("M620.11 P"):
            mm = re.search(r" I(\d+) ", lines[i])
            f = int(mm.group(1)) if mm else None
            if f is None or f in out_cfg:
                continue
            seg, complete = [], False
            for j in range(i, min(i + 40, len(lines))):
                s = lines[j]
                if s.startswith(("M620.11", "M628 S1", "M629")):
                    seg.append(s)
                if s.startswith("M620.11 H"):
                    complete = True
                    break
            if complete:
                out_cfg[f] = seg

    def cfg_for(f):
        """Cut/retract settings for outgoing filament f. A filament that is never swapped out
        mid-print has no block of its own: borrow another one's and retarget it (approximate)."""
        if f in out_cfg:
            return out_cfg[f]
        if not out_cfg:
            return []
        print("h2c_preload: no change block leaves T%d; borrowing settings" % f)
        donor = next(iter(out_cfg.values()))
        return [re.sub(r" I\d+ ", " I%d " % f, l) for l in donor]

    # Each filament's own flow-calibration call, taken from its first real color change
    # (the F value is that filament's max volumetric speed / 2.4, so it differs by material)
    calib = {}
    for i in range(body, len(lines)):
        m = RE_T.match(lines[i])
        if m and int(m.group(1)) not in calib:
            for j in range(i + 1, min(i + 80, len(lines))):
                if lines[j].startswith("M983.3 F"):
                    calib[int(m.group(1))] = re.sub(r" R[\d.]+", " R0", lines[j])
                    break

    order = right[1:] + right[:1]   # first-used right filament loaded last
    blk = [TAG + " START: right hotends " + " ".join("T%d" % f for f in order)]
    cur = initial
    for f in order:
        h = hotend[f]
        blk.append(TAG + " filament %d hotend %s" % (f, h))
        blk += cfg_for(cur)
        blk += m62010
        blk += [
            "M1002 gcode_claim_action : 4",
            "M620 S%dA H%s" % (f, h),
            "M400",
            "T%d H%s" % (f, h),
            "M400",
            "M628 S0",
            "M629",
            "M400",
            "M621 S%dA" % f,
        ]
        if calibrate and f in calib:
            blk += [calib[f], "M400"]
        cur = f
    # Restore the outgoing-filament settings before the stock block reselects the initial filament
    blk += cfg_for(cur)
    blk.append(TAG + " END")

    report = "filament_map=%s right=%s preload order=%s hotends=%s" % (
        fmap, right, order, [hotend[f] for f in order])
    return ins, blk, report


def process_text(text, calibrate, dry):
    nl = "\r\n" if "\r\n" in text[:5000] else "\n"
    lines = text.split(nl)
    ins, blk, report = build_block(lines, calibrate)
    print(report)
    if dry:
        print(nl.join(blk))
        return None
    return nl.join(lines[:ins] + blk + lines[ins:])


def main(argv):
    calibrate = "--calibrate" in argv
    dry = "--dry-run" in argv
    paths = [a for a in argv if not a.startswith("--")]
    if len(paths) != 1:
        print(__doc__)
        return 2
    p = Path(paths[0])

    if p.name.lower().endswith(".3mf"):
        out = p.with_name(p.name[: -len(".gcode.3mf")] + "_preload.gcode.3mf") \
            if p.name.lower().endswith(".gcode.3mf") else p.with_name(p.stem + "_preload.3mf")
        zin = zipfile.ZipFile(p)
        new = {}
        for name in zin.namelist():
            if re.fullmatch(r"Metadata/plate_\d+\.gcode", name):
                t = process_text(zin.read(name).decode("utf-8"), calibrate, dry)
                if t is not None:
                    b = t.encode("utf-8")
                    new[name] = b
                    new[name + ".md5"] = hashlib.md5(b).hexdigest().upper().encode()
        if dry:
            return 0
        if not new:
            print("no plate G-code found")
            return 1
        with zipfile.ZipFile(out, "w") as zout:
            for info in zin.infolist():
                data = new.get(info.filename, None)
                if data is None:
                    data = zin.read(info.filename)
                zout.writestr(info, data, compress_type=info.compress_type)
        print("wrote", out)
        return 0

    text = p.read_bytes().decode("utf-8")      # keeps CRLF intact (read_text would translate it)
    t = process_text(text, calibrate, dry)
    if t is not None:
        p.write_bytes(t.encode("utf-8"))          # works on Python 3.9 (macOS /usr/bin/python3)
        print("updated", p)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ValueError as e:
        print("h2c_preload: skipped -", e)
        sys.exit(0)   # never fail the slice
