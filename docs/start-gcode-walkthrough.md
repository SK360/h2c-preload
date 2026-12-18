# H2C stock start G-code: walkthrough

This covers `reference/stock_gcode/machine_start.gcode` (date 20260608). Bambu doesn't document
most of these commands. Meanings come from Bambu's own comments and the `gcode_claim_action`
status codes. Anything marked *(likely)* is inference.

## Reading the syntax

- `{…}` and `[…]` are slicer placeholders, filled in at slice time.
- `M1002 judge_flag X` followed by `M622 Jn … M623` runs that block only when print-dialog flag X
  equals n. The commented-out `;M1002 set_flag …` lines at the top do nothing; the print
  dialog sets these flags.
- `M1002 gcode_claim_action : N` only sets the status text on the screen:

  | N | Status |
  |---|---|
  | 0 | printing |
  | 1 | bed leveling |
  | 3 | vibration compensation |
  | 4 | changing filament |
  | 8 | flow calibration |
  | 13 | homing |
  | 14 | nozzle cleaning |

- `filament_map[...] % 2` turns the slicer's extruder number (1 = left, 2 = right) into the
  firmware's 0/1 nozzle index.

## Sequence

1. **Reset and chime.**
   - Nozzle-camera detection off (`M993 A0 B0 C0`).
   - LEDs on, startup tune (`M1006`).
   - Reset acceleration, motor current, speed, flow and Z trim.
   - Cutter compensation off.
2. **Remap tables** (`M620 M/N/T0/T1/T2`): turn on AMS-slot and hotend remapping and load the
   temperature, serial-number-to-rack-position and filament-ID tables.
3. **Pre-heat.**
   - Nozzles to 80 °C below target (`M104 O-80 A`), so they don't ooze.
   - Bed starts heating.
   - Bed drops to clear the endstop. `G380` is a move that stops on contact.
4. **Chamber airflow.**
   - Chamber target ≥40 °C: heating mode with the fans off.
   - Otherwise: cooling mode. Waits for the chamber to cool, then sets automatic chamber-cooling
     thresholds (`M142`) by material and nozzle size, and tells it whether the air filter is on
     (`M145.2`).
5. **Quieter motors:** cogging compensation on (`M982.2`).
6. **First homing and rack checks.**
   - Home X.
   - Live-view camera check and Vortek anti-collision check (`M972 S24/S46`).
   - `M640.x` are hotend-rack operations *(likely)*.
     **`M640.8 T A{first_non_support_filaments[0]} H{…}` prepares only the first right-side
     filament's hotend.**
   - Tell the firmware where the prime tower is (`M620.14`).
   - Wipe the nozzle.
7. **Bed scans.**
   - Foreign objects on the bed surface. The camera mode differs for Textured PEI.
   - Chute anti-collision check.
   - Home Z at the bed center.
8. **Detection** (when plate detection is on):
   - plate present, camera dirty, plate offset
   - nozzle type detection
   - pre-heat the first nozzle
   - seat it with `G151 … M`, commented "plug the heat nozzle"
   - if the print is ≥145 mm tall, scan under the bed (`G3811`)
9. **Load the first filament.**
   - `M620.10 A0/A1` sets purge settings **without `L`**, so the firmware picks the purge
     amount.
   - `M620.11` sets retract/cut settings inside `M628 S1 … M629`. TPU isn't cut; PA/PA-GF use
     shorter settings.
   - `M620 S…A` → `T… H…` → `M621` is the actual AMS load.
10. **Nozzle XY offset calibration** (flag): `G383` or `G383.3`.
11. **Heat to print temperature**, plus the chamber heater for ≥40 °C targets.
12. **Flow dynamics calibration** of the first filament (`M983.3`).
    - The flag decides whether it waits for full temperature and runs the fan cool-down.
    - `M983.3` itself appears in all three flag branches.
13. **Purge into the chute:** 45 mm (60 mm on a 0.8 nozzle), retract 3 mm, wipe. TPU only wipes.
14. **Nozzle wipe** at print temperature, plus a cooler wipe if the chamber is hot. Then wait
    for the chamber (≥40 °C targets).
15. **Bed leveling.**
    - All nozzles to 140 °C (`M109 S140 A`).
    - Rack moves `M640.7 U/L` and `M640.2 R1` *(likely, swapping to a reference hotend)*.
    - `G29` adaptive mesh over the first-layer area. Probe mode depends on the flag and on
      whether there's TPU in the first layer.
16. **Reference points:**
    - `G39.1`: position for the nozzle blob check
    - `G28.140 S0`: Z at the purge-line start
17. **`;============switch again==================`**
    - Reloads the initial filament, because leveling may have swapped hotends.
    - **The preload is inserted here, after the Z lift.**
18. **Vibration compensation** sweeps (`M970.x`/`M974`): X, Y and a third axis.
19. **Final prep.**
    - Wait for the bed. Lasers and fans off.
    - PLA-class filaments: toolhead cooling fan P9 to 100% *(likely to prevent heat creep)*.
    - Z offset for the plate type: Textured PEI −0.02 (−0.01 on a 0.2 nozzle); smooth plates
      +0.01 on a 0.2 nozzle.
    - Turn on the compensations.
20. **Purge line** at the front right: re-measure Z, prime, draw a 40 mm line, and break the
    strand with a small arc.
    - Note: the two `========== record data ==========` lines have **no leading `;`**. The
      firmware tolerates them, but they aren't comments.
21. **Monitoring back on, then start.**
    - Nozzle camera back on.
    - TPU clog detection only for TPU.
    - Detection of extruding with no filament: PLA / PETG / PLA-CF / PETG-CF only.
    - AMS empty-feed detection on.
    - Z soft endstop on.
    - Status set to printing.
