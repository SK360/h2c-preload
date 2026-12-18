#!/usr/bin/env python3
"""
Regression tests for h2c_preload.py. Standard library only; runs on Python 3.9+.

    /usr/bin/python3 tests/test_preload.py            # run (use the same Python Bambu Studio uses)
    /usr/bin/python3 tests/test_preload.py --update   # rewrite tests/expected/ after a reviewed change

Fixtures are real Bambu Studio 02.09.02.62 H2C slices, captured BEFORE post-processing:
  banded_7color_raw  - 20x20 block, 13 stacked bands, 7 filaments (F1 left, F2-F7 right), 17 color changes
  cubes_7color_raw   - 7 cubes x 5 layers, every right color used on every layer, 32 color changes
"""
import gzip
import hashlib
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "h2c_preload.py"
FIX = HERE / "fixtures"
EXP = HERE / "expected"
UPDATE = "--update" in sys.argv
START, END = "; H2C_PRELOAD START", "; H2C_PRELOAD END"

failures = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        failures.append(msg)


def run(*args):
    r = subprocess.run([sys.executable, "-I", str(SCRIPT)] + list(args), capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def block(text):
    out, on = [], False
    for l in text.split("\n"):
        if l.startswith(START):
            on = True
        if on:
            out.append(l)
        if l.startswith(END):
            on = False
    return "\n".join(out) + "\n"


def strip_block(text):
    out, on = [], False
    for l in text.split("\n"):
        if l.startswith(START):
            on = True
        if not on:
            out.append(l)
        if l.startswith(END):
            on = False
    return "\n".join(out)


def golden(name, actual):
    p = EXP / name
    if UPDATE or not p.exists():
        p.write_text(actual)
        print("  wrote expected/%s" % name)
        return
    check(p.read_text() == actual, "block matches expected/%s" % name)


def gcode_case(tmp, fixture, flags, gold):
    raw = gzip.decompress((FIX / (fixture + ".gcode.gz")).read_bytes()).decode()
    f = tmp / (fixture + ".gcode")
    f.write_text(raw)
    rc, out = run(str(f), *flags)
    new = f.read_bytes().decode()
    check(rc == 0, "%s %s: exit 0" % (fixture, flags))
    check(new.count(START) == 1 and new.count(END) == 1, "exactly one preload block")
    check(strip_block(new) == raw, "nothing outside the block changed")
    golden(gold, block(new))
    rc2, out2 = run(str(f), *flags)
    check(rc2 == 0 and "already preloaded" in out2 and f.read_bytes().decode() == new, "second run is a no-op")
    return raw


def main():
    tmp = Path(tempfile.mkdtemp(prefix="h2c_preload_test_"))
    try:
        print("banded, default")
        raw_b = gcode_case(tmp, "banded_7color_raw", [], "banded_default.txt")
        print("cubes, default")
        gcode_case(tmp, "cubes_7color_raw", [], "cubes_default.txt")
        print("cubes, --calibrate")
        raw_c = gcode_case(tmp, "cubes_7color_raw", ["--calibrate"], "cubes_calibrate.txt")
        got = (EXP / "cubes_calibrate.txt").read_text()
        check(got.count("M983.3 ") == 6, "--calibrate adds one M983.3 per right hotend (6)")

        print("shared hotend (filament_nozzle_map edited so T1 and T4 share hotend 3)")
        f = tmp / "shared.gcode"
        f.write_text(raw_b.replace("; filament_nozzle_map = 0,6,5,4,3,2,1", "; filament_nozzle_map = 0,3,5,4,3,2,1"))
        rc, out = run(str(f))
        check("T4 shares hotend 3 with T1" in out, "warns about the shared hotend")
        check(block(f.read_text()).count("; H2C_PRELOAD filament ") == 5, "preloads 5 hotends, not 6")

        print("dry run")
        f = tmp / "dry.gcode"
        f.write_text(raw_b)
        rc, out = run(str(f), "--dry-run")
        check(rc == 0 and START in out and f.read_text() == raw_b, "prints the block, leaves the file alone")

        print("not applicable (filament_map header removed)")
        f = tmp / "na.gcode"
        f.write_text(raw_b.replace("; filament_map = ", "; filament_map_removed = "))
        rc, out = run(str(f))
        check(rc == 0 and "skipped" in out and f.read_text() == raw_b.replace("; filament_map = ", "; filament_map_removed = "),
              "skips with exit 0 and leaves the file unchanged (never fails a slice)")

        print("CRLF preserved")
        f = tmp / "crlf.gcode"
        f.write_bytes(raw_b.replace("\n", "\r\n").encode())
        run(str(f))
        b = f.read_bytes()
        check(b.count(b"\r\n") == b.count(b"\n"), "every line ending is still CRLF")

        print(".gcode.3mf mode")
        src = tmp / "job.gcode.3mf"
        gb = raw_b.encode()
        with zipfile.ZipFile(src, "w") as z:
            z.writestr("Metadata/plate_1.gcode", gb)
            z.writestr("Metadata/plate_1.gcode.md5", hashlib.md5(gb).hexdigest().upper())
            z.writestr("Metadata/other.txt", "untouched")
        rc, out = run(str(src))
        outp = tmp / "job_preload.gcode.3mf"
        check(rc == 0 and outp.exists(), "writes job_preload.gcode.3mf")
        z = zipfile.ZipFile(outp)
        g = z.read("Metadata/plate_1.gcode")
        check(z.read("Metadata/plate_1.gcode.md5").decode() == hashlib.md5(g).hexdigest().upper(), "MD5 updated (uppercase)")
        check(z.read("Metadata/other.txt") == b"untouched", "other members copied as-is")
        check(block(g.decode()) == (EXP / "banded_default.txt").read_text(), "same block as plain-gcode mode")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n%s (%s)" % ("ALL PASSED" if not failures else "%d FAILED" % len(failures), sys.version.split()[0]))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
