# h2c-preload

Bambu Studio post-processing script for the **Bambu Lab H2C**. It loads (and purges) every
right-side Vortek hotend during the printer's startup sequence. Without it, the first time a
right-side color is used, the printer swaps to that hotend and purges it **mid-print** while
the part sits idle, which wrecks layer times on that layer.

Status: **working on hardware.** Preloading confirmed on a test print. The `--calibrate` A/B
test is still pending (see Open questions).

## Setup this was built against

- **Printer:** H2C, 0.4 mm. Left nozzle is fixed. The right side has the Vortek rack with
  **6 induction hotends**. Firmware version not recorded.
- **Slicer:** Bambu Studio **02.09.02.62** on a Mac mini (Apple Silicon). Presets:
  `Bambu Lab H2C 0.4 nozzle`, `0.20mm Standard @BBL H2C`, `Bambu PLA Basic @BBL H2C`.
- **Stock G-code versions** (copies in `reference/stock_gcode/`):

  | File | Date |
  |---|---|
  | start | 20260608 |
  | filament change | 20260413 |
  | end | 20260729 |
  | timelapse | 20260731 |
  | wrapping detection | 20251104 |

- **Post-processing line** in Studio, under Process → Others → Post-processing scripts, saved
  in a user process preset:
  ```
  /usr/bin/python3 /path/to/h2c-preload/h2c_preload.py;
  ```
  Add `--calibrate` before the `;` to test that mode. Studio appends the G-code path. Studio
  updates `plate_N.gcode.md5` itself after the script runs. This was verified.
- **`/usr/bin/python3` is Python 3.9** (Apple Command Line Tools). Homebrew is installed but has
  no Python. **Keep the script 3.9-compatible and standard-library only.** It has already broken
  once: `Path.write_text(newline=)` is 3.10+.

## Layout

| Path | What |
|---|---|
| `h2c_preload.py` | The script: post-processing mode (edits `.gcode` in place) or standalone on a `.gcode.3mf` (writes `*_preload.gcode.3mf` with MD5 updated) |
| `tests/test_preload.py` | Regression tests. Run with `/usr/bin/python3 tests/test_preload.py`; `--update` rewrites goldens |
| `tests/fixtures/*.gcode.gz` | Real 02.09.02.62 H2C slices captured **before** post-processing |
| `tests/expected/*.txt` | Golden preload blocks (human-reviewed; `cubes_calibrate.txt` is byte-identical to what Studio produced on the Mac) |
| `test_models/H2C_Preload_Test.3mf` | Bambu project: 7 separate 20×20×1 mm squares in a row, one per color (5 layers, every layer uses all 7), F1 left, F2–F7 right, grouping Manual. Same layout as the `cubes_7color` fixture. The older 7.4 mm banded block is the `banded_7color` fixture. |
| `test_models/stl/` | The same 7 squares as STLs, plus a README on assigning filaments |
| `tools/make_test_3mf.py` | Generates the test project from `tools/template_project_settings.config` (H2C settings from a real project) |
| `reference/stock_gcode/` | Bambu's stock H2C start / change / end / timelapse G-code templates, unescaped |
| `docs/start-gcode-walkthrough.md` | Plain-English walkthrough of the stock start G-code |

## How the H2C handles color changes (what the script relies on)

These conclusions come from reading the templates and real slices. Bambu documents none of these
commands, so treat any meaning not stated in Bambu's own comments as inference.

- **The slicer asks for no purge on swaps.** Every `M620.10 A0/A1` in the change G-code has
  `L[flush_length]`, and on 0.4 mm right-side swaps it's `L0`. The firmware decides the real
  purge inside `T<n> H<h>`, presumably using each hotend's onboard memory of its last filament.
  The one nonzero case seen: `L41.5752`, when the slicer had put two filaments on the same
  hotend.
- **The slicer doesn't choose hotends.** Every change is `T<n> H-1`. The firmware picks the
  hotend at run time (`M620 N` = "enable hotend remap", `M620 T1` = "sn -> pos").
- **The header records the grouping:**
  - `; filament_map = 1,2,2,…` gives the extruder per filament (1 = left, 2 = right).
  - `; filament_nozzle_map = 0,6,5,…` gives the hotend per filament. Two filaments with the
    same value share a hotend.
- **Stock start only prepares one right hotend.** The command is
  `M640.8 T A{first_non_support_filaments[0]} H{…}`, for the first right filament only.
  `first_non_support_filaments` is per extruder, not a full list, so the stock template can't
  preload more without a post-processor. The template language has no loops either.
- **The start load path uses `M620.10` without `L`.** The firmware chooses that purge itself.
  The preload copies those exact two lines from the start sequence.
- **Order of one change** (part sits idle from step 2 to step 5):
  1. The old nozzle finishes on the prime tower.
  2. `M620 S<n>A`, then a Z lift.
  3. `T<n> H<h>`: the hotend swap, plus any purge, into the rear chute.
  4. `M983.3`: flow calibration.
  5. `G387 Y320 / Y295 / Y265`: moves out from the rear.
  6. `M621 S<n>A`.
  7. Prime tower with the new nozzle, then the model.

  A second `M983.3`/`G387` set sits inside `M1002 judge_flag powerloss_resume_flag` /
  `M622 J1`, so it only runs on power-loss resume.
- **Flow calibration:**
  - The slicer sends no pressure advance: `enable_pressure_advance = 0`, so there's no `M900`.
  - Every change calls `M983.3 F{filament_max_volumetric_speed[next]/2.4} A0.4 R{new_extruder_retracted_length}`.
    This is not controlled by the print-dialog `extrude_cali_flag`. Only the startup calibration
    of the initial filament is.
  - The user has observed that repeat swaps of an already-loaded color don't seem to
    re-calibrate. So the firmware probably measures only on first use and then reuses the result.
    Unconfirmed.
- **The left nozzle "going to the back" every layer is stock behavior.** Each change ends with
  the `G387` rear moves and a nozzle-camera check toggle (`M993 A2…A3`). Layers with several
  colors trigger it on every layer. Wrapping detection (`G39`) is only on layers 3/10/19, and
  only when `enable_wrapping_detection = 1`. It's 0 in this profile.

## What the script does

1. **Exits unchanged** (exit 0, prints `h2c_preload: skipped - <reason>`) in any of these cases:
   - already processed (`; H2C_PRELOAD` marker present)
   - no `; filament_map =` header
   - fewer than 2 right-side filaments
   - stock layout not found

   Never fail a slice.
2. **Builds the list of right-side filaments.** Finds each one's first use (`T<n> H<h>` after
   `; EXECUTABLE_BLOCK_START`) and the hotend ID the file uses for it. It keeps only the first
   filament per physical hotend (`filament_nozzle_map`) and warns about the rest, which will
   still purge mid-print. Caps at 6.
3. **Load order:** first use order, but the first-used right filament goes **last** so it's on
   the toolhead when printing starts.
4. **Insert point:** inside the first `;============switch again==================` block, after
   its `M211` / `G91` / `G1 Z6` / `G90` lift and before `M1002 set_filament_type`. That's
   **after** bed leveling, `G39.1` and `G28.140`. Then the stock block reselects the initial
   (left) filament.
5. **Per load,** emits:
   1. The outgoing filament's cut/retract settings (`M620.11 …`, `M628 S1 … M629`,
      `M620.11 H…`), copied from the slicer's own change block that unloads that filament.
      Only complete blocks ending in `M620.11 H` count, which excludes the end G-code. If a
      filament is never unloaded mid-print, it borrows another filament's block and rewrites
      `I<n>`. That's approximate for mixed materials.
   2. The start-sequence `M620.10 A0/A1` lines (no `L`).
   3. `M1002 gcode_claim_action : 4`, `M620 S<n>A H<h>`, `M400`, `T<n> H<h>`, `M400`,
      `M628 S0`, `M629`, `M400`, `M621 S<n>A`.
   4. With `--calibrate`: that filament's own `M983.3` line from its first change, with `R`
      forced to `R0`, then `M400`.

   After the last load, it emits the last filament's cut settings again, before the stock
   block switches back to the left.
6. **Wraps the block** in `; H2C_PRELOAD START…` / `; H2C_PRELOAD END`. Nothing outside the
   block changes. The tests assert this.

`--dry-run` prints the block and changes nothing. CRLF files stay CRLF.

## Verified so far

- **Santa job:** 4 colors (red left; white, black and green right). Black is first used at
  layer 254 and green at 264. The diff is 66 added lines in one spot.
- **Test block on the printer:** preload works; the user confirmed "seems to work".
- **Through Studio on the Mac:**
  - the block is present
  - MD5 is updated
  - the `--calibrate` block matches `tests/expected/cubes_calibrate.txt`
- **Fixed bugs:** each one is covered by a test or a golden.
  - Python 3.9 `write_text(newline=)`
  - copying the end G-code's `M620.11` lines as a "change block"
  - `--calibrate` reusing the first filament's `M983.3` for all hotends

## Open questions / next steps

1. **`--calibrate` A/B.** Print the 7-cube test (5 layers; all 6 right colors first used on
   layer 1) with and without it, and compare layer-1 swap times with layers 2–3. Keep it only if
   layer-1 swaps get faster.
2. **Earlier insert point.** Moving the preload before the bed-temperature wait / bed leveling
   would overlap the loads with heat-up. Risks: probing with freshly loaded nozzles, and the
   `M640.7` / `M640.2` rack moves before `G29`. Only try this after the current placement is
   proven.
3. **Untested cases:**
   - mixed materials on the right (PETG etc.: different `M620.11` cut settings and `M983.3` F)
   - TPU on the right (stock change G-code has TPU-specific `M620.11 H2 C331` handling)
   - more than 6 right-side colors
   - multiple filaments on the **left** (not handled; the script only preloads the right side)
   - 0.2 / 0.6 / 0.8 nozzles
4. **Bambu updates can break assumptions.** The script depends on:
   - the `switch again` marker text
   - `; filament_map =` / `; filament_nozzle_map =` header lines
   - `T<n> H<h>` format
   - the start `M620.10` lines having no `L`

   After a Studio or firmware update, run the tests on a fresh slice, and diff the new templates
   against `reference/stock_gcode/`.
5. **Optional:** a fixed-K approach (`enable_pressure_advance = 1` plus removing `M983.3` from a
   custom change G-code). Fastest swaps, but it loses per-hotend calibration. Not recommended
   unless 1 shows calibration is the bottleneck.

## Conventions

- Treat Bambu command meanings as inference unless Bambu's own comment says so. Say "likely"
  in docs and messages.
- Any change to `h2c_preload.py`:
  1. Run `/usr/bin/python3 tests/test_preload.py`.
  2. Review the block diff.
  3. Only then `--update` the goldens.
- Test on the 7-square test project before the long Santa job.
- Keep the skip-and-exit-0 behavior. When the script crashed, Studio showed an error dialog,
  and the exported file came out without the preload.
