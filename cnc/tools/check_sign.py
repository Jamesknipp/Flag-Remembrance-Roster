#!/usr/bin/env python3
"""Independent checks + carve simulation for the files written by build_sign.py.
usage: check_sign.py WORK_DIR OUT_DIR
Re-reads the PNG heightmaps and the SVG from disk (never the builder's arrays)."""
import sys, json, math, os
import numpy as np, cv2
from PIL import Image
import svgelements as se
from shapely.geometry import Polygon
WORK, OUT = sys.argv[1], sys.argv[2]
P = json.load(open(os.path.join(WORK, 'params.json')))
PPI, W, H, SW, SH, COMP_H, DEPTH = P['PPI'], P['W'], P['H'], P['STOCK_W'], P['STOCK_H'], P['COMP_H'], P['DEPTH']
name = P['name']; fails = []
def check(cond, msg):
    print(('PASS ' if cond else 'FAIL ') + msg)
    if not cond: fails.append(msg)
# ---------------- heightmaps
imA = Image.open(f'{OUT}/{name}_heightmap_A_black-is-high.png'); imB = Image.open(f'{OUT}/{name}_heightmap_B_white-is-high.png')
for nm, im in (('A', imA), ('B', imB)):
    dpi = im.info.get('dpi')
    check(im.mode == 'L' and im.size == (W, H) and dpi and abs(dpi[0] - PPI) < 1e-6,
          f'heightmap {nm}: 8-bit grey, {im.size[0]} x {im.size[1]} px at exactly {dpi[0]:.4f} dpi = {im.size[0]/dpi[0]:.3f} x {im.size[1]/dpi[1]:.3f} in')
a = np.asarray(imA).astype(np.float32); b = np.asarray(imB).astype(np.float32)
check(np.array_equal(a + b, np.full_like(a, 255)), 'B is the exact inverse of A')
Z = -(a/255)*COMP_H
yy, xx = np.mgrid[0:H, 0:W]; X = (xx + 0.5)/PPI - SW/2; Y = SH/2 - (yy + 0.5)/PPI
carve = (X/P['CARVE_A'])**2 + (Y/P['CARVE_B'])**2 <= 1.0
check((a[~carve] == 0).all(), f"nothing is cut outside the {2*P['CARVE_A']:g} x {2*P['CARVE_B']:g} in carved oval")
check(abs(Z.min() + DEPTH) < 0.0015 and Z.max() == 0, f'depth range {Z.min():.4f} .. {Z.max():.4f} in (max {DEPTH} deep)')
check(a.max() < 255 and b.min() > 0, f'no zero-height pixels in either file (A max {a.max():.0f}, B min {b.min():.0f})')
spk = np.abs(a - cv2.medianBlur(a.astype(np.uint8), 3).astype(np.float32))
check(np.percentile(spk, 99.99)/255*COMP_H < 0.012, f'no single-pixel spikes (99.99th pct {np.percentile(spk, 99.99)/255*COMP_H:.4f} in)')
# ---------------- SVG
svg = se.SVG.parse(f'{OUT}/{name}_vectors.svg', ppi=96)
check(abs(svg.width/96 - SW) < 1e-6 and abs(svg.height/96 - SH) < 1e-6, f'SVG page {svg.width/96:.3f} x {svg.height/96:.3f} in')
paths = [e for e in svg.elements() if isinstance(e, se.Path)]
check(len(paths) == 2 + P['n_text'], f"{len(paths)} vectors (stock outline + boundary + {P['n_text']} letter contours)")
def closed_single(p):
    segs = list(p.segments()); return len(list(p.as_subpaths())) == 1 and isinstance(segs[-1], se.Close)
check(all(closed_single(p) for p in paths), 'every vector is one closed contour')
polys = {p.id: Polygon([(q.x/96, SH - q.y/96) for q in (p.point(t) for t in np.linspace(0, 1, 2000))]) for p in paths}
check(all(pg.is_valid for pg in polys.values()), 'no self-intersecting vectors')
bb = polys['stock_outline'].bounds
check(max(abs(bb[0]), abs(bb[1]), abs(bb[2] - SW), abs(bb[3] - SH)) < 1e-3, f'stock outline = {bb[2]-bb[0]:.3f} x {bb[3]-bb[1]:.3f} in at the origin')
bb = polys['toolpath_boundary'].bounds
check(abs(bb[2] - bb[0] - 2*P['BOUND_A']) < 1e-3 and abs(bb[3] - bb[1] - 2*P['BOUND_B']) < 1e-3 and abs((bb[0] + bb[2])/2 - SW/2) < 1e-3 and abs((bb[1] + bb[3])/2 - SH/2) < 1e-3,
      f'toolpath boundary = {bb[2]-bb[0]:.3f} x {bb[3]-bb[1]:.3f} in, centred')
txt = [k for k in polys if k.startswith('text_')]
outers = [k for k in txt if not any(polys[j].contains(polys[k]) for j in txt if j != k)]
check(len(outers) == 19 and len(txt) - len(outers) == 2, f'{len(outers)} letter outlines + {len(txt) - len(outers)} counters (A, O)')
mind = min(polys[i].distance(polys[j]) for n, i in enumerate(outers) for j in outers[n + 1:])
check(mind >= 0.015, f'closest gap between neighbouring letters {mind:.3f} in (letters never touch)')
m = np.zeros((H*4, W*4), np.uint8)
for k in txt:
    tmp = np.zeros_like(m); cv2.fillPoly(tmp, [np.array([(x*PPI*4, (SH - y)*PPI*4) for x, y in polys[k].exterior.coords], np.int32)], 1); m ^= tmp
m = cv2.resize(m, (W, H), interpolation=cv2.INTER_AREA) > 0
dnf = cv2.distanceTransform((a == 0).astype(np.uint8), cv2.DIST_L2, 5)/PPI
check(dnf[m].min() >= 0.06, f'all lettering sits on the dead-flat banner panel at stock top, nearest slope {dnf[m].min():.3f} in away')
check(all(polys['toolpath_boundary'].contains(polys[k]) for k in txt), 'lettering is inside the toolpath boundary')
dt = cv2.distanceTransform(m.astype(np.uint8), cv2.DIST_L2, 5)/PPI
tb = np.array([polys[k].bounds for k in txt])
info = dict(stroke=float(2*dt.max()), v90=float(dt.max()), v60=float(dt.max()/math.tan(math.radians(30))),
            text_x=(float(tb[:, 0].min()), float(tb[:, 2].max())), text_y=(float(tb[:, 1].min()), float(tb[:, 3].max())), min_gap=float(mind))
print(f"INFO widest letter stroke {info['stroke']:.3f} in -> V-carve depth {info['v90']:.3f} in (90 deg) / {info['v60']:.3f} in (60 deg)")
print(f"INFO lettering spans x {info['text_x'][0]:.3f}-{info['text_x'][1]:.3f}, y {info['text_y'][0]:.3f}-{info['text_y'][1]:.3f} in")
# ---------------- carve simulation: ball-nose finishing, then 90-degree V-carve
def ball_cut(Zs, r_in):
    r = r_in*PPI; R = int(math.ceil(r)); gy, gx = np.mgrid[-R:R + 1, -R:R + 1]; d = np.hypot(gx, gy); fp = d <= r
    bz = np.where(fp, (r - np.sqrt(np.clip(r*r - d*d, 0, None)))/PPI, 0).astype(np.float32)
    # tool-tip height at every XY: the ball must clear the model everywhere under it
    Zp = np.pad(Zs, R, mode='edge'); T = np.full_like(Zs, -np.inf)
    for dy in range(-R, R + 1):
        for dx in range(-R, R + 1):
            if fp[dy + R, dx + R]: np.maximum(T, Zp[R + dy:R + dy + H, R + dx:R + dx + W] - bz[dy + R, dx + R], out=T)
    # surface left behind: lowest point the ball reaches over all tool positions
    Tp = np.pad(T, R, mode='edge'); M = np.full_like(Zs, np.inf)
    for dy in range(-R, R + 1):
        for dx in range(-R, R + 1):
            if fp[dy + R, dx + R]: np.minimum(M, Tp[R - dy:R - dy + H, R - dx:R - dx + W] + bz[dy + R, dx + R], out=M)
    return M
cut = {}
for label, r in (('1/8', 0.0625), ('1/16', 0.03125)):
    cut[label] = ball_cut(Z, r)
    info[f'left_{label}'] = float(100*((cut[label] - Z) > 0.01).sum()/(Z < 0).sum())
    print(f"INFO {label} in ball nose leaves >0.010 in of extra wood on {info[f'left_{label}']:.1f}% of the carved area")
def shade(Zr):
    gy, gx = np.gradient(Zr*PPI)
    n = np.dstack([-gx, gy, np.ones_like(Zr)]); n /= np.linalg.norm(n, axis=2, keepdims=True)
    l = np.array([-0.45, 0.55, 0.70]); l /= np.linalg.norm(l)
    dep = (Zr + DEPTH)/DEPTH
    base = np.dstack([0.42 + 0.25*dep, 0.62 + 0.22*dep, 0.80 + 0.12*dep])
    out = (np.clip((0.30 + 0.70*np.clip((n*l).sum(2), 0, 1))[..., None]*base, 0, 1)*255).astype(np.uint8)
    out[(X/(SW/2))**2 + (Y/(SH/2))**2 > 1] = 255
    return out
F = cut['1/8'] - dt/math.tan(math.radians(45))
cv2.imwrite(f'{OUT}/preview_carved_result.jpg', shade(F), [cv2.IMWRITE_JPEG_QUALITY, 90])
ov = cv2.cvtColor((255 - a).astype(np.uint8), cv2.COLOR_GRAY2BGR)
for pid, pg in polys.items():
    col = (0, 0, 255) if pid.startswith('text_') else ((255, 120, 0) if pid == 'toolpath_boundary' else (0, 160, 0))
    cv2.polylines(ov, [np.array([(x*PPI*16, (SH - y)*PPI*16) for x, y in pg.exterior.coords], np.int32)], True, col, 2, cv2.LINE_AA, shift=4)
cv2.imwrite(f'{OUT}/preview_vectors_on_heightmap.jpg', ov, [cv2.IMWRITE_JPEG_QUALITY, 88])
json.dump(info, open(os.path.join(WORK, 'check.json'), 'w'), indent=1)
print('\nRESULT:', 'ALL CHECKS PASSED' if not fails else f'{len(fails)} FAILED')
sys.exit(1 if fails else 0)
