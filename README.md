# h2c-preload

Bambu Studio post-processing script for the Bambu Lab H2C. It loads every right-side
(Vortek) hotend during startup, so the first use of each color mid-print is a quick swap
rather than a swap plus a purge while the part sits idle.

Experimental: it uses undocumented Bambu commands copied from the stock G-code.

## Requirements

- **Printer:** Bambu Lab H2C with the Vortek hotend rack. Built and tested on a 0.4 mm nozzle;
  other nozzle sizes are untested.
- **Slicer:** Bambu Studio with the stock H2C start G-code. Built against Bambu Studio
  02.09.02.62. A later Studio or firmware release can change the G-code this script looks
  for. If that happens, the script skips and leaves the file unchanged.
- **Python 3.9 or newer.** Standard library only; there's nothing to install with pip.
  - macOS: install Python from [python.org](https://www.python.org/downloads/macos/), a
    small download. If you already have the Xcode Command Line Tools (Homebrew and git
    install them), `/usr/bin/python3` works too. There's no need to install them just for
    this. Without them, `/usr/bin/python3` only opens an "install developer tools" dialog
    and doesn't run Python. Homebrew's Python (`brew install python`) also works.
  - Windows: install Python from [python.org](https://www.python.org/downloads/windows/).
- **A print that uses at least 2 filaments on the right side.** Otherwise there's nothing to
  preload, and the script exits without changing anything.

## Use

In Bambu Studio, go to Process → Others → Post-processing scripts. Turn on Advanced mode if you
don't see it. Enter the line for your system, then save the change as a user preset. Replace
the paths with where Python and `h2c_preload.py` are on your computer.

macOS:

    /usr/local/bin/python3 /Users/you/h2c-preload/h2c_preload.py;

That's the python.org path. To find yours, run `which python3` in Terminal. Common ones are
`/usr/local/bin/python3` (python.org), `/opt/homebrew/bin/python3` (Homebrew on Apple
Silicon) and `/usr/bin/python3` (Command Line Tools).

Windows:

    "C:\Users\you\AppData\Local\Programs\Python\Python312\python.exe" "C:\Users\you\h2c-preload\h2c_preload.py";

On Windows, use the full path to `python.exe` and put each path in double quotes. To find
the path, run `where python` (or `py -0p`) in a Command Prompt. The Windows setup hasn't been
tested on a real Windows machine yet.

Studio adds the G-code file path to the end of the line and edits the file in place. It also
updates the MD5 checksum after the script runs.

Options (place them before the `;`):

- `--calibrate`: also runs each hotend's flow calibration at startup. **Untested, and it
  probably doesn't do anything useful.** The idea is to move that calibration out of the
  first mid-print swap, but the printer may calibrate on that swap anyway. It hasn't been
  compared with a print without it yet.
- `--dry-run`: prints the block it would add and changes nothing.

Standalone:

    python3 h2c_preload.py job.gcode.3mf    # writes job_preload.gcode.3mf with the MD5 updated

On Windows, use `py h2c_preload.py job.gcode.3mf`.

## Check a slice

Export plate sliced file, then search `Metadata/plate_1.gcode` for `H2C_PRELOAD`.

## Test print

[`test_models/H2C_Preload_Test.3mf`](test_models/H2C_Preload_Test.3mf) is a ready-to-slice
Bambu Studio project: seven 20 × 20 × 1 mm squares in a row, one per color. Filament 1 is set
to the left nozzle and filaments 2–7 to the right hotends. It's 5 layers at 0.2 mm, and every
layer uses all 7 colors:

- **Layer 1:** the first use of each of the 6 right hotends. Without the preload, each of
  these swaps also purges while the part sits idle. With it, they should be plain swaps.
- **Layers 2–5:** swaps between hotends that are already loaded. Compare layer 1's swap
  times against these.

Load your own filaments into the project's 7 slots before slicing. To compare, print it once
with the post-processing script turned on and once with it off. The same squares are in
[`test_models/stl/`](test_models/stl/) as STLs, with a README on assigning filaments.

## Test

    python3 tests/test_preload.py

See CLAUDE.md for how it works, what's been verified, and open questions.

## License

MIT. See [LICENSE](LICENSE). The files in `reference/stock_gcode/` and
`tools/template_project_settings.config` are copied from Bambu Studio and remain under
Bambu Studio's own license (AGPL-3.0).
