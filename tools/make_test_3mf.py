#!/usr/bin/env python3
"""
Build the H2C preload test project (test_models/H2C_Preload_Test.3mf).

    python3 tools/make_test_3mf.py tools/template_project_settings.config test_models/H2C_Preload_Test.3mf

Takes the printer/process/filament settings from a real H2C Bambu Studio project
(template_project_settings.config, 4 filaments), expands every per-filament array to 7,
sets 7 colors, filament grouping Manual (F1 left, F2-F7 right), and writes 7 separate
20 x 20 x 1 mm squares in a row, one per filament. At 0.2 mm that's 5 layers, and every
layer uses all 7 colors, so layer 1 has the first use of all 6 right-side hotends and
layers 2-5 show swaps between hotends that are already loaded.
Hand-built Bambu 3MF format. The earlier single-object layout opened fine in Bambu Studio
02.09.02.62; this 7-object layout follows the same format.
"""
import json, uuid, zipfile, sys, copy

SRC = sys.argv[1]          # project_settings.config from an H2C project (template)
OUT = sys.argv[2]
N = 7
COLORS = ["#C12E1F", "#FFFFFF", "#000000", "#3F8E43", "#F4EE2A", "#0A2CA5", "#FF6A13"]
NAMES  = ["Red", "White", "Black", "Green", "Yellow", "Blue", "Orange"]

d = json.load(open(SRC))
old = len(d["filament_colour"])
NOT_PER_FILAMENT = {"printable_area", "wrapping_exclude_area", "bed_exclude_area"}

def grow(lst, per):
    chunks = [lst[i*per:(i+1)*per] for i in range(old)]
    while len(chunks) < N:
        chunks.append(copy.deepcopy(chunks[-1]))
    return [x for c in chunks[:N] for x in c]

for k, v in list(d.items()):
    if not isinstance(v, list) or k in NOT_PER_FILAMENT or k == "flush_volumes_matrix":
        continue
    if len(v) == old:
        d[k] = grow(v, 1)
    elif len(v) == 3 * old and k.startswith(("filament_", "nozzle_temperature", "long_retractions_when_ec",
                                               "retraction_distances_when_ec", "slow_down_min_speed",
                                               "volumetric_speed_coefficients", "override_process_overhang_speed")):
        d[k] = grow(v, 3)
    elif k.startswith("filament_dev_") and k != "filament_dev_value_count" and len(v) % old == 0 and len(v) > old:
        d[k] = grow(v, len(v) // old)

d["filament_self_index"] = [str(i + 1) for i in range(N) for _ in range(3)]
d["filament_dev_value_count"] = [
    s.split(":")[0] + ":" + ",".join([s.split(":")[1].split(",")[0]] * N) for s in d["filament_dev_value_count"]]
d["flush_volumes_vector"] = ["140"] * (2 * N)
d["flush_volumes_matrix"] = [("0" if r == c else "280") for _ in range(2) for r in range(N) for c in range(N)]
d["filament_colour"] = COLORS[:]
d["filament_multi_colour"] = COLORS[:]
d["filament_colour_type"] = ["1"] * N
d["filament_map"] = ["1"] + ["2"] * (N - 1)
d["filament_map_mode"] = "Manual"
d["post_process"] = []

# ---- geometry: 7 separate 20x20x1 mm squares in a row --------------------------------
S, T, GAP = 20.0, 1.0, 5.0
CX, CY = 165.0, 140.0      # bed is 330x320; keeps the row clear of the prime tower (y ~260)
h = S / 2
row = N * S + (N - 1) * GAP
objs = []                  # (name, filament, x, y)
for i in range(N):
    f = i + 1
    side = "left" if f == 1 else "right"
    objs.append(("Square F%d %s (%s)" % (f, NAMES[i], side), f, CX - row / 2 + h + i * (S + GAP), CY))

NS = ('xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
      'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
      'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p"')
U = lambda: str(uuid.uuid4())
BOX = (-h, -h, 0, h, h, T)

def mesh(b):
    x0, y0, z0, x1, y1, z1 = b
    v = [(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)]
    t = [(0,2,1),(0,3,2),(4,5,6),(4,6,7),(0,1,5),(0,5,4),(1,2,6),(1,6,5),(2,3,7),(2,7,6),(3,0,4),(3,4,7)]
    vs = "".join('<vertex x="%g" y="%g" z="%g"/>' % p for p in v)
    ts = "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % q for q in t)
    return "<mesh><vertices>%s</vertices><triangles>%s</triangles></mesh>" % (vs, ts), v, t

# mesh objects 1..N live in one sub-model; assembly objects N+1..2N reference them
sub = ['<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" %s>' % NS,
       ' <metadata name="BambuStudio:3mfVersion">1</metadata>', ' <resources>']
for i in range(1, N + 1):
    sub.append('  <object id="%d" p:UUID="%s" type="model">%s</object>' % (i, U(), mesh(BOX)[0]))
sub += [' </resources>', ' <build/>', '</model>']

AIDS = [N + 1 + i for i in range(N)]
main = ['<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" %s>' % NS,
        ' <metadata name="Application">BambuStudio-02.09.02.62</metadata>',
        ' <metadata name="BambuStudio:3mfVersion">1</metadata>',
        ' <metadata name="Title">H2C preload test</metadata>', ' <resources>']
for i, aid in enumerate(AIDS, 1):
    main += ['  <object id="%d" p:UUID="%s" type="model">' % (aid, U()), '   <components>',
             '    <component p:path="/3D/Objects/object_1.model" objectid="%d" p:UUID="%s" '
             'transform="1 0 0 0 1 0 0 0 1 0 0 0"/>' % (i, U()),
             '   </components>', '  </object>']
main += [' </resources>', ' <build p:UUID="%s">' % U()]
for aid, (name, f, x, y) in zip(AIDS, objs):
    main.append('  <item objectid="%d" p:UUID="%s" transform="1 0 0 0 1 0 0 0 1 %g %g 0" printable="1"/>'
                % (aid, U(), x, y))
main += [' </build>', '</model>']

ms = ['<?xml version="1.0" encoding="UTF-8"?>', '<config>']
for aid, (name, f, x, y) in zip(AIDS, objs):
    ms += ['  <object id="%d">' % aid,
           '    <metadata key="name" value="%s"/>' % name,
           '    <metadata key="extruder" value="%d"/>' % f,
           '    <part id="%d" subtype="normal_part">' % (aid - N),
           '      <metadata key="name" value="%s"/>' % name,
           '      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>',
           '      <metadata key="extruder" value="%d"/>' % f,
           '      <mesh_stat edges_fixed="0" degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/>',
           '    </part>', '  </object>']
ms += ['  <plate>',
       '    <metadata key="plater_id" value="1"/>', '    <metadata key="plater_name" value=""/>',
       '    <metadata key="locked" value="false"/>',
       '    <metadata key="filament_map_mode" value="Manual"/>',
       '    <metadata key="filament_maps" value="%s"/>' % " ".join(d["filament_map"]),
       '    <metadata key="filament_volume_maps" value="%s"/>' % " ".join(["0"] * N)]
for aid in AIDS:
    ms += ['    <model_instance>', '      <metadata key="object_id" value="%d"/>' % aid,
           '      <metadata key="instance_id" value="0"/>',
           '      <metadata key="identify_id" value="%d"/>' % (aid + 100),
           '    </model_instance>']
ms += ['  </plate>', '  <assemble>']
for aid, (name, f, x, y) in zip(AIDS, objs):
    ms.append('   <assemble_item object_id="%d" instance_id="0" transform="1 0 0 0 1 0 0 0 1 %g %g 0" offset="0 0 0" />'
              % (aid, x, y))
ms += ['  </assemble>', '</config>']

CT = ('<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
      ' <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
      ' <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
      ' <Default Extension="png" ContentType="image/png"/>\n'
      ' <Default Extension="gcode" ContentType="text/x.gcode"/>\n</Types>')
REL = lambda tgt: ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
                   ' <Relationship Target="%s" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n</Relationships>' % tgt)

with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml", CT)
    z.writestr("_rels/.rels", REL("/3D/3dmodel.model"))
    z.writestr("3D/3dmodel.model", "\n".join(main))
    z.writestr("3D/_rels/3dmodel.model.rels", REL("/3D/Objects/object_1.model"))
    z.writestr("3D/Objects/object_1.model", "\n".join(sub))
    z.writestr("Metadata/model_settings.config", "\n".join(ms))
    z.writestr("Metadata/project_settings.config", json.dumps(d, indent=4))
# ---- matching STLs (binary), one per square, at their plate positions ------------------
import os, struct
stl_dir = os.path.join(os.path.dirname(OUT), "stl")
os.makedirs(stl_dir, exist_ok=True)
for name, f, x, y in objs:
    _, v, t = mesh((x - h, y - h, 0, x + h, y + h, T))
    out = bytearray(b"H2C preload test".ljust(80, b" ")) + struct.pack("<I", len(t))
    for a, b, c in t:
        p0, p1, p2 = v[a], v[b], v[c]
        u = [p1[k] - p0[k] for k in range(3)]; w = [p2[k] - p0[k] for k in range(3)]
        n = [u[1]*w[2] - u[2]*w[1], u[2]*w[0] - u[0]*w[2], u[0]*w[1] - u[1]*w[0]]
        ln = sum(c_ * c_ for c_ in n) ** 0.5 or 1.0
        out += struct.pack("<12fH", *[c_ / ln for c_ in n], *p0, *p1, *p2, 0)
    fn = "square_filament%d_%s.stl" % (f, NAMES[f - 1].lower())
    open(os.path.join(stl_dir, fn), "wb").write(out)

print("objects:", len(objs), "size: %gx%gx%g mm" % (S, S, T))
for name, f, x, y in objs: print("  F%d at (%g, %g)  %s" % (f, x, y, name))
