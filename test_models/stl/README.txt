H2C preload test - 7 separate 20 x 20 x 1 mm squares, one per filament.
0.2 mm layers = 5 layers. Every layer uses all 7 colors.

Import: select ALL the STLs at once in Bambu Studio. If it asks whether to load them as a
single object with multiple parts, answer NO, so each square stays its own object. They
are already spaced in a row at the bed center. Set each square's filament to the number
in its file name.

Filament 1 = left nozzle. Filaments 2-7 = right (Vortek) hotends.
In the filament grouping dialog, choose a custom grouping: 1 -> left, 2-7 -> right.

What to look for:
  Layer 1    first use of all 6 right hotends. Without the preload, each one is a swap
             plus a purge. With it, they should be plain swaps.
  Layers 2-5 swaps between hotends that are already loaded: the baseline to compare
             layer 1 against.

Fewer than 6 right colors: delete squares from filament 7 down.
