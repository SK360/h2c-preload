;===== machine: H2C =========================
;===== date: 20251104 =====================

{if !spiral_mode}
    {if layer_num == 3 || layer_num == 10 || layer_num == 19}
        M993 A2 B2 C2 ; nozzle cam detection allow status save.
        M993 A0 B0 C0 ; nozzle cam detection not allowed.

        M400 P100

        G39

        G90
        G1 Y295 F30000
        G1 Y265 F18000
        
        M993 A3 B3 C3 ; nozzle cam detection allow status restore.
    {endif}
{endif}
