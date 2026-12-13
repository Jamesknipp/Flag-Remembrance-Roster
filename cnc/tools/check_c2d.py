#!/usr/bin/env python3
"""Compare a generated .c2d field by field with a file saved by Carbide Create, and with the SVG.
usage: check_c2d.py NATIVE_SAMPLE.c2d GENERATED.c2d VECTORS.svg"""
import sqlite3, zlib, json, struct, sys, numpy as np
import svgelements as se
from shapely.geometry import Polygon
SAMPLE, C2D, SVG = sys.argv[1:4]; fails = []
def check(c, m):
    print(('PASS ' if c else 'FAIL ') + m)
    if not c: fails.append(m)
a = sqlite3.connect(f'file:{SAMPLE}?mode=ro', uri=True); b = sqlite3.connect(f'file:{C2D}?mode=ro', uri=True)
check(b.execute('pragma integrity_check').fetchone()[0] == 'ok', 'SQLite integrity_check = ok')
ddl = lambda c: list(c.execute("select type,name,sql from sqlite_master order by name"))
check(ddl(a) == ddl(b), 'table definitions identical to the Carbide Create file')
keys = lambda c: [k for k, in c.execute('select key from params order by rowid')]
pb = dict(b.execute('select key,value from params'))
check(keys(a) == keys(b), f'same {len(pb)} job settings as the Carbide Create file, same order')
W, H = float(pb['width']), float(pb['height'])
print(f"     stock {W/25.4:.3f} x {H/25.4:.3f} x {float(pb['thickness'])/25.4:.3f} in; zero X {float(pb['zero_x'])/25.4:.3f} Y {float(pb['zero_y'])/25.4:.3f} in from lower-left, Z {pb['zero_z']} (top)")
def keyset(c, typ): return {frozenset(json.loads(zlib.decompress(d)).keys()) for d, in c.execute('select data from items where type=?', (typ,))}
for typ in ('layer', 'element', 'toolpath_group', 'toolpath'):
    nat = {k for k in keyset(a, typ) if typ != 'element' or 'center' not in k}
    check(keyset(b, typ) <= nat, f'{typ}: JSON keys exactly match a native {typ}')
nat_tp = [json.loads(zlib.decompress(d)) for d, in a.execute("select data from items where type='toolpath' and name='advanced_vcarve_toolpath'")][0]
rows = list(b.execute('select id,uuid,name,type,version,sz,data from items order by id'))
n_el = sum(r[3] == 'element' for r in rows)
check([r[3] for r in rows] == ['layer']*3 + ['element']*n_el + ['toolpath_group', 'toolpath', 'model'], 'row order: layers, vectors, group, toolpath, model')
layers = {}; ok = dict(sz=True, inv=True, arr=True, close=True, lay=True)
for id_, u, nm, typ, ver, sz, data in rows:
    raw = zlib.decompress(data); ok['sz'] &= data[:2] == b'\x78\x01'
    if typ == 'model':
        v = struct.unpack('<qdd16xiii', raw)
        check(ver == 'model_2' and u == 'MODEL' and sz == len(data) and v[0] == 2 and v[2] == 1.0 and v[5] == 0 and abs(v[3]*v[1] - W) < 1e-6 and v[4]*v[1] >= H - 1e-6,
              f'empty 3D model grid {v[3]} x {v[4]} cells covers the stock'); continue
    ok['sz'] &= sz == len(raw) and ver == 'J1'; j = json.loads(raw)
    if typ == 'layer': layers[j['uuid']] = j; ok['inv'] &= u == j['uuid']
    elif typ == 'element':
        n = len(j['points']); pt = j['point_type']
        ok['inv'] &= u == j['id']; ok['arr'] &= all(len(j[k]) == n for k in ('cp1', 'cp2', 'point_type', 'smooth'))
        ok['close'] &= pt[0] == 0 and pt[-1] == 4 and set(pt[1:-1]) <= {3} and j['points'][-1] == j['points'][0]
        ok['lay'] &= j['layer'] == layers.get(j['layer']['uuid'])
    else: ok['inv'] &= u == j['uuid']
check(ok['sz'], 'every JSON item: version J1, zlib level-1, sz = uncompressed length')
check(ok['inv'], 'uuid invariants hold'); check(ok['arr'], 'every vector: point arrays equal length')
check(ok['close'], 'every vector is a closed path'); check(ok['lay'], 'every vector embeds an exact copy of its layer')
tp = json.loads(zlib.decompress(rows[-2][6])); grp = json.loads(zlib.decompress(rows[-3][6]))
check(tp['tool'] == nat_tp['tool'] and tp['tool_pocket'] == nat_tp['tool_pocket'], 'V-carve tool records identical to the #301 / #102 records Carbide Create saved')
check(tp['toolpath_group'] == grp['uuid'] and tp['toolpath_layers'] == [k for k, v in layers.items() if v['name'].startswith('Banner')], 'V-carve points at the Banner text layer and its group')
check(pb['num_toolpaths'] == '1' and pb['active_layer'] in layers, 'num_toolpaths = 1, active layer exists')
print(f"     V-carve: tool #{tp['tool']['number']} (half-angle {tp['tool']['angle']}), start {tp['start_depth']} mm, max {tp['end_depth']} mm, feed {tp['speeds']['feedrate']} mm/min, plunge {tp['speeds']['plungerate']:.1f} mm/min, {tp['speeds']['rpm']} rpm")
def poly(j, n=40):
    Pt, C1, C2 = j['points'], j['cp1'], j['cp2']; out = [Pt[0]]
    for i in range(1, len(Pt)):
        if j['point_type'][i] == 4: break
        p0, p1, p2, p3 = map(np.array, (Pt[i - 1], C1[i], C2[i], Pt[i]))
        out += [list((1 - t)**3*p0 + 3*(1 - t)**2*t*p1 + 3*(1 - t)*t*t*p2 + t**3*p3) for t in np.linspace(0, 1, n)[1:]]
    return Polygon(np.array(out)/25.4)
ours = [poly(json.loads(zlib.decompress(r[6]))) for r in rows if r[3] == 'element']
ref = [Polygon([(q.x/96, H/25.4 - q.y/96) for q in (e.point(t) for t in np.linspace(0, 1, 3000))]) for e in se.SVG.parse(SVG, ppi=96).elements() if isinstance(e, se.Path)]
dev = max(o.hausdorff_distance(r) for o, r in zip(ours, ref))
check(len(ours) == len(ref) and dev < 0.002, f'all {len(ours)} vectors match the SVG within {dev:.5f} in (no mirroring, scaling or offset)')
check(all(p.is_valid for p in ours), 'no self-intersecting vectors')
bb = ours[0].bounds; check(max(abs(bb[0]), abs(bb[1]), abs(bb[2] - W/25.4), abs(bb[3] - H/25.4)) < 1e-3, 'stock outline fills the stock exactly')
print('\nRESULT:', 'ALL CHECKS PASSED' if not fails else f'{len(fails)} FAILED'); sys.exit(1 if fails else 0)
