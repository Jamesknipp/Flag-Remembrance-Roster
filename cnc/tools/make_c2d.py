#!/usr/bin/env python3
"""Write a Carbide Create project (.c2d, V8 SQLite format) for the sign.

Contains: stock + zero, three vector layers (stock outline, 3D toolpath boundary, banner text)
and the banner V-carve toolpath. The 3D image component and 3D toolpaths are NOT written:
their storage format is undocumented, so they are added inside Carbide Create.

Format reference: github.com/VoriaLabs/c2d-tool docs/C2D-FORMAT.md (CC0), build 815.
usage: make_c2d.py WORK_DIR OUT_DIR NOTES.txt [THICKNESS_IN]
"""
import sqlite3, zlib, json, math, struct, uuid, sys, os, time, copy
import svgelements as se
WORK, OUT, NOTES = sys.argv[1:4]
T_IN = float(sys.argv[4]) if len(sys.argv) > 4 else 0.75
P = json.load(open(os.path.join(WORK, 'params.json')))
W_IN, H_IN, IN = P['STOCK_W'], P['STOCK_H'], 25.4
V90 = json.load(open(os.path.join(WORK, 'check.json')))['v90']      # deepest point of the lettering with a 90-degree bit

DDL = [
"""CREATE TABLE metadata(
    key TEXT PRIMARY KEY,  -- name of the parameter
    value TEXT              -- value of the parameter
)""",
"""CREATE TABLE sqlar(
    name TEXT PRIMARY KEY,  -- name of the file
    mode INT,               -- access permissions
    mtime INT DEFAULT CURRENT_TIMESTAMP, -- last modification time
    sz INT,                 -- original file size
    data BLOB               -- compressed content
)""",
"""CREATE TABLE params(
    key TEXT PRIMARY KEY,  -- name of the parameter
    value TEXT              -- value of the parameter
)""",
"""CREATE TABLE items(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uuid TEXT UNIQUE,
    name TEXT, -- optional nice name for debugging
    type TEXT,  -- type of the element (Group, element, layer, component, toolpaths, ...)
    version TEXT, -- version of the element format
    sz INT,       -- original size
    data BLOB
)""",
"""CREATE TABLE log(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    time INT DEFAULT CURRENT_TIMESTAMP,
    type TEXT,
    name TEXT,
    data TEXT
)"""]
r6 = lambda v: repr(round(float(v), 6))
PARAMS = [("num_toolpaths", "1"), ("minimum_carbide_motion_version", "565"), ("requires_pro", "0"), ("active_layer", None),
          ("version", "100"), ("build_num", "815"), ("minimum_build_num", "810"),
          ("width", r6(W_IN*IN)), ("height", r6(H_IN*IN)), ("thickness", r6(T_IN*IN)), ("display_mm", "0"),
          ("grid_enabled", "1"), ("grid_spacing", "6.35"),
          ("zero_z", "0.0"), ("zero_x", r6(W_IN*IN/2)), ("zero_y", r6(H_IN*IN/2)),      # zero = centre of plaque, top of stock
          ("material", "Hardwood"), ("machine", "Shapeoko 5 Pro"), ("machine_type", "Shapeoko"), ("retract", "3.175"),
          ("tiling_enabled", "0"), ("tile_margin_x", "25.4"), ("tile_overlap_y", "12.7"), ("tile_height", r6(H_IN*IN)),
          ("tile_current_index", "0"), ("background_visible", "0"), ("background_rotation", "0.0"), ("background_scale", "1.0"),
          ("background_position_x", "0.0"), ("background_position_y", "0.0"), ("background_opacity", "0.5"), ("show_notes", "1")]
# Carbide 3D #301 90-degree V-bit and the unused pocket tool, exactly as build 815 stores them
TOOL_301 = {"angle": 45, "corner_radius": 0, "diameter": 12.7, "display_mm": False, "finish_allowance": 0, "flutes": 2, "length": 6.35,
            "model": "301", "name": "", "number": 301, "overall_length": 3.175, "plungerate": 304.79999999999995, "read_only": True,
            "slot_depth": 2.54, "slot_feedrate": 1143, "slot_rpm": 18000, "surfacing_feedrate": 1143, "surfacing_rpm": 18000,
            "surfacing_stepover": 2, "type": 2, "url": "https://shop.carbide3d.com/products/301-50-v-bit-cutter",
            "uuid": "{00000000-0000-0000-0000-000000000000}", "vendor": "Carbide 3D"}
TOOL_102 = {"angle": 0, "corner_radius": 0, "diameter": 3.175, "display_mm": False, "finish_allowance": 2.54, "flutes": 2, "length": 12.7,
            "model": "", "name": "#102 1/8\" DEFAULT", "number": 102, "overall_length": 38.099999999999994, "plungerate": 203.2,
            "read_only": True, "slot_depth": 1.27, "slot_feedrate": 254, "slot_rpm": 10000, "surfacing_feedrate": 508,
            "surfacing_rpm": 10000, "surfacing_stepover": 20, "type": 0, "url": "", "uuid": "{bd9486ed-fe3e-494f-a576-517df64df299}", "vendor": ""}

U = lambda: '{' + str(uuid.uuid4()) + '}'
def num(v):
    v = float(v); return int(v) if v.is_integer() else v
def qt_json(obj):       # Qt style: keys sorted, 4-space indent, empty arrays on two lines, trailing newline
    out = []
    for line in json.dumps(obj, indent=4, sort_keys=True, ensure_ascii=False).split('\n'):
        st = line.rstrip()
        if st.endswith('[]') or st.endswith('[],'):
            tail = ',' if st.endswith(',') else ''
            out += [st[:-(3 if tail else 2)] + '[', ' '*(len(line) - len(line.lstrip())) + ']' + tail]
        else: out.append(line)
    return ('\n'.join(out) + '\n').encode('utf-8')
layers = {'stock': dict(uuid=U(), name='Stock outline (reference only)', visible=True, locked=False, red=128, green=128, blue=128),
          'bound': dict(uuid=U(), name='3D toolpath boundary', visible=True, locked=False, red=0, green=112, blue=255),
          'text':  dict(uuid=U(), name='Banner text (V-carve)', visible=True, locked=False, red=0, green=0, blue=0)}
to_mm = lambda p: [num(round(p.x/96*IN, 6)), num(round((H_IN*96 - p.y)/96*IN, 6))]      # SVG (96/in, y down) -> mm, origin lower-left
def element(path, layer):
    pts, c1, c2, pt, sm = [], [], [], [], []; start = None
    for seg in path.segments():
        if isinstance(seg, se.Move):
            start = to_mm(seg.end); pts.append(start); c1.append(start); c2.append(start); pt.append(0); sm.append(1)
        elif isinstance(seg, se.CubicBezier):
            pts.append(to_mm(seg.end)); c1.append(to_mm(seg.control1)); c2.append(to_mm(seg.control2)); pt.append(3); sm.append(0)
        elif isinstance(seg, se.Line):
            p0, p1 = pts[-1], to_mm(seg.end)
            if p0 != p1: pts.append(p1); c1.append(p0); c2.append(p1); pt.append(3); sm.append(0)
        elif isinstance(seg, se.Close):
            if pts[-1] != start:
                p0 = pts[-1]; pts.append(start); c1.append(p0); c2.append(start); pt.append(3); sm.append(0)
            pts.append(start); c1.append(start); c2.append(start); pt.append(4); sm.append(1)
        else: raise RuntimeError(f'unexpected segment {seg!r}')
    assert pt[0] == 0 and pt[-1] == 4 and pts[-1] == pts[0]
    eid = U()
    return eid, dict(behavior=0, cp1=c1, cp2=c2, geometryType='path', group_id=[], id=eid, layer=copy.deepcopy(layer),
                     point_type=pt, points=pts, position=[0, 0], smooth=sm, tabs=[])
elements = []
for e in se.SVG.parse(os.path.join(OUT, f"{P['name']}_vectors.svg"), ppi=96).elements():
    if isinstance(e, se.Path):
        key = 'stock' if e.id == 'stock_outline' else 'bound' if e.id == 'toolpath_boundary' else 'text'
        assert key != 'text' or e.id.startswith('text_'), e.id
        elements.append(element(e, layers[key]))
assert len(elements) == 2 + P['n_text']
group = dict(enabled=True, expanded=True, name='Banner lettering', uuid=U())
end_mm = max(2.54, math.ceil((V90 + 0.02)*IN*10)/10)        # never clips the letters
vcarve = {"angle": 0, "automatic_parameters": True, "elements": [], "enable_ramping": False, "enabled": True,
          "end_depth": f"{end_mm:.3f}", "inlay_enabled": False, "link_type": 0, "link_uuid": "",
          "name": "Banner text V-carve (#301 90deg)", "pocket_enabled": False, "pocket_first": True, "ramp_angle": 20,
          "speeds": {"feedrate": 1143, "plungerate": 304.79999999999995, "rpm": 18000},
          "speeds_pocket": {"feedrate": 254, "plungerate": 203.2, "rpm": 10000},
          "start_depth": "0.000", "stepdown": 2.54, "stepdown_pocket": 1.27, "stepover": 0.2, "stepover_pocket": 1.5875,
          "stock_to_leave": 0, "stock_to_leave_pocket": 2.54, "tolerance": 0.01, "tool": TOOL_301, "tool_pocket": TOOL_102,
          "toolpath_group": group['uuid'], "toolpath_layers": [layers['text']['uuid']], "type": "advanced_vcarve_toolpath",
          "uuid": U(), "version": 1}
def model_blob(w, h):       # empty 3D model grid (about 1e6 cells), as a job without components stores it
    cell = math.sqrt(w*h)/1000.0; nx = max(1, math.ceil(w/cell - 1e-6)); cell = w/nx; ny = max(1, math.ceil(h/cell - 1e-6))
    return struct.pack('<qdd16xiii', 2, cell, 1.0, nx, ny, 0)
dst = os.path.join(OUT, f"{P['name']}.c2d")
if os.path.exists(dst): os.remove(dst)
db = sqlite3.connect(dst)
for d in DDL: db.execute(d)
for k, v in PARAMS:
    db.execute('insert into params(key,value) values(?,?)', (k, layers['text']['uuid'] if k == 'active_layer' else v))
def put(uid, nm, typ, obj=None, raw=None, version='J1'):
    payload = qt_json(obj) if obj is not None else raw
    comp = zlib.compress(payload, 1)
    db.execute('insert into items(uuid,name,type,version,sz,data) values(?,?,?,?,?,?)',
               (uid, nm, typ, version, len(payload) if obj is not None else len(comp), comp))
for k in ('stock', 'bound', 'text'): put(layers[k]['uuid'], layers[k]['name'], 'layer', layers[k])
for eid, el in elements: put(eid, 'path', 'element', el)
put(group['uuid'], '', 'toolpath_group', group)
put(vcarve['uuid'], vcarve['type'], 'toolpath', vcarve)
put('MODEL', '', 'model', raw=model_blob(W_IN*IN, H_IN*IN), version='model_2')
now = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime())
for nm, data in (('notes.txt', open(NOTES, 'rb').read()), ('debug.txt', b'OS: Mac\nCC Build: 815\n')):
    comp = zlib.compress(data, 9); stored = comp if len(comp) < len(data) else data
    db.execute('insert into sqlar(name,mode,mtime,sz,data) values(?,?,?,?,?)', (nm, 33188, now, len(data), stored))
db.commit(); db.execute('vacuum'); db.close()
print('wrote', dst, os.path.getsize(dst), 'bytes; V-carve max depth', f'{end_mm:.3f} mm')
