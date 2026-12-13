#!/usr/bin/env python3
"""Build the "Smiling's My Favorite" relief sign for an oval plaque.

Turns the round source picture into:
  * a 3D relief heightmap (two colour conventions) for Carbide Create Pro
  * an SVG with the stock outline, 3D toolpath boundary and banner lettering
  * work files (Z.npy, text.json) used by check_sign.py and make_c2d.py

usage: build_sign.py SOURCE.png MODELS_DIR CINZEL.ttf WORK_DIR OUT_DIR [--stock-w 9 --stock-h 12]

MODELS_DIR must hold depth_anything_v2_vits.onnx and depth_anything_v2_vitb.onnx
(github.com/fabio-sim/Depth-Anything-ONNX releases, v2.0.0).
"""
import argparse, json, math, os
import numpy as np, cv2
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument('source'); ap.add_argument('models'); ap.add_argument('font'); ap.add_argument('work'); ap.add_argument('out')
ap.add_argument('--stock-w', type=float, default=9.0)     # plaque outside width  (in)
ap.add_argument('--stock-h', type=float, default=12.0)    # plaque outside height (in)
ap.add_argument('--edge', type=float, default=0.75)       # uncut ring between plaque edge and carving (in, per side)
ap.add_argument('--depth', type=float, default=0.25)      # deepest cut below the stock top (in)
ap.add_argument('--name', default='smiling-sign')
a = ap.parse_args()
os.makedirs(a.work, exist_ok=True); os.makedirs(a.out, exist_ok=True)

STOCK_W, STOCK_H, DEPTH = a.stock_w, a.stock_h, a.depth
CARVE_A, CARVE_B = STOCK_W/2 - a.edge, STOCK_H/2 - a.edge          # carved oval semi-axes
BOUND_A, BOUND_B = CARVE_A + 0.125, CARVE_B + 0.125                # toolpath boundary semi-axes
RIM = 0.30                 # width of the bead frame inside the carved oval
COMP_H = DEPTH + 0.05      # component height typed into Carbide Create (0.05 in base never cut)
PPI = 127                  # 127 px/in = exactly 5000 px/m, so the PNG dpi tag is exact
CX_SRC, CY_SRC, RS = 623.0, 626.0, 585.0     # medallion centre / usable radius in the source picture (px)
G = lambda arr, s: cv2.GaussianBlur(arr, (0, 0), s)
W, HPX = int(round(STOCK_W*PPI)), int(round(STOCK_H*PPI))

# ------------------------------------------------------------------ 1. depth estimate
def fused_depth():
    cache = os.path.join(a.work, 'fused.npy')
    if os.path.exists(cache):
        return np.load(cache)
    import onnxruntime as ort
    img = cv2.cvtColor(cv2.imread(a.source), cv2.COLOR_BGR2RGB)
    N = img.shape[0]
    mean = np.array([0.485, 0.456, 0.406], np.float32); std = np.array([0.229, 0.224, 0.225], np.float32)
    def run(sess, rgb):
        x = cv2.resize(rgb, (518, 518), interpolation=cv2.INTER_CUBIC).astype(np.float32)/255.
        x = ((x - mean)/std).transpose(2, 0, 1)[None]
        return sess.run(None, {sess.get_inputs()[0].name: x})[0].squeeze()
    results = []
    for m in ('vits', 'vitb'):
        sess = ort.InferenceSession(os.path.join(a.models, f'depth_anything_v2_{m}.onnx'), providers=['CPUExecutionProvider'])
        g = cv2.resize(run(sess, img), (N, N), interpolation=cv2.INTER_CUBIC)
        T = 640; pos = [0, (N - T)//2, N - T]
        acc = np.zeros((N, N)); wacc = np.zeros((N, N))
        win = np.sin(np.linspace(0, np.pi, T))**2 + 1e-3; Wn = np.outer(win, win)
        for y in pos:
            for x in pos:      # high-detail tiles, each fitted (scale+shift) to the global estimate
                t = cv2.resize(run(sess, img[y:y+T, x:x+T]), (T, T), interpolation=cv2.INTER_CUBIC)
                gt = g[y:y+T, x:x+T]
                A = np.vstack([t.ravel(), np.ones(t.size)]).T
                (k, b), *_ = np.linalg.lstsq(A, gt.ravel(), rcond=None)
                acc[y:y+T, x:x+T] += (k*t + b)*Wn; wacc[y:y+T, x:x+T] += Wn
        f = acc/np.maximum(wacc, 1e-9)
        f = f + cv2.GaussianBlur((g - f).astype(np.float32), (0, 0), 25)
        f = (f - np.percentile(f, 1))/(np.percentile(f, 99.9) - np.percentile(f, 1))
        results.append(f)
    d = (0.5*results[0] + 0.5*results[1]).astype(np.float32)
    np.save(cache, d)
    return d

D = fused_depth().astype(np.float64)
img = cv2.imread(a.source)
N = D.shape[0]

# ------------------------------------------------------------------ 2. flatten the dished background
yy, xx = np.mgrid[0:N, 0:N].astype(np.float64)
u = (xx - CX_SRC)/RS; v = (yy - CY_SRC)/RS; rr = np.hypot(u, v); inside = rr < 1.0
terms = [np.ones_like(u)] + [u**(d - i)*v**i for d in range(1, 3) for i in range(d + 1)]
B = np.stack(terms, -1)
M = inside & (rr < 0.995)
for it in range(25):
    c, *_ = np.linalg.lstsq(B[M][::7], D[M][::7], rcond=None)
    fit = B @ c; res = D - fit
    M = inside & (rr < 0.995) & (res < (np.percentile(res[M], 35) if it < 5 else 0.01))
H = np.clip(D - fit, 0, None); H[~inside] = 0
H = (H/np.percentile(H[inside], 99.8)).astype(np.float32)

# ------------------------------------------------------------------ 3. shape the relief (source space)
Hc = np.power(H, 0.72)
Hc = Hc + 0.45*(Hc - G(Hc, 14))
L = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)[..., 0].astype(np.float32)/255.
relmask = np.clip((G(H, 3) - 0.02)/0.08, 0, 1)
Hc = Hc + relmask*(0.03*(G(L, 1.0) - G(L, 4.0)) + 0.06*(G(L, 2.5) - G(L, 12.0)))
Hc[~inside] = 0; Hc = np.clip(Hc, 0, None)
# banner face (source px): top edge arches, bottom edge nearly flat
tq = np.linspace(0, 1, 40)
quad = lambda p0, p1, p2, t: (1 - t)**2*np.array(p0) + 2*(1 - t)*t*np.array(p1) + t**2*np.array(p2)
poly = np.array([quad((262, 893), (628, 832), (1002, 888), t) for t in tq] + [quad((980, 1046), (628, 1034), (282, 1048), t) for t in tq], np.float32)
ban_src = np.zeros((N, N), np.uint8)
cv2.fillPoly(ban_src, [np.round(poly*8).astype(np.int32)], 255, lineType=cv2.LINE_AA, shift=3)

# ------------------------------------------------------------------ 4. warp the round picture onto the oval
ox = (np.arange(W) + 0.5)/PPI - STOCK_W/2
oy = STOCK_H/2 - (np.arange(HPX) + 0.5)/PPI
X, Y = np.meshgrid(ox, oy)
a_c, b_c = CARVE_A - RIM, CARVE_B - RIM
k_a, k_b = RS/a_c, RS/b_c
kc = k_b + 0.55*(k_a - k_b)                 # centre keeps true proportions; stretch grows toward the rim
t = np.sqrt((X/a_c)**2 + (Y/b_c)**2); w = np.clip(t, 0, 1)
mapx = (CX_SRC + X*(kc*(1 - w) + k_a*w)).astype(np.float32)
mapy = (CY_SRC - Y*(kc*(1 - w) + k_b*w)).astype(np.float32)
Hout = cv2.remap(Hc.astype(np.float32), mapx, mapy, cv2.INTER_CUBIC, borderValue=0)
ban = cv2.remap(ban_src.astype(np.float32)/255., mapx, mapy, cv2.INTER_LINEAR, borderValue=0)
content = t <= 1.0
banm = (ban > 0.5).astype(np.uint8)
Hout = np.clip(Hout/np.percentile(Hout[content & (banm == 0)], 99.9), 0, 1.0)
Zc = -DEPTH + DEPTH*Hout
# banner panel: dead flat at the original stock surface, small rounded bevel on its edge
BEV = 0.06
dist = cv2.distanceTransform(banm, cv2.DIST_L2, 5)/PPI
Zc = np.where(banm > 0, -0.04*(1 - np.clip(dist/BEV, 0, 1))**2, Zc)
# bead frame
carve = ((X/CARVE_A)**2 + (Y/CARVE_B)**2) <= 1.0
s = cv2.distanceTransform(carve.astype(np.uint8), cv2.DIST_L2, 5)/PPI
rim = np.full_like(s, -DEPTH)
m1 = s < 0.05;                      rim[m1] = -0.10*s[m1]/0.05
cb, hw = (0.05 + RIM)/2, (RIM - 0.05)/2
m2 = (s >= 0.05) & (s < RIM);       rim[m2] = -0.10 + 0.07*np.sqrt(np.clip(1 - ((s[m2] - cb)/hw)**2, 0, 1))
m3 = (s >= RIM) & (s < RIM + 0.10); rim[m3] = -DEPTH + (DEPTH - 0.10)*(1 - (s[m3] - RIM)/0.10)**2
Z = np.where(s < RIM, rim, np.maximum(rim, np.where(content, Zc, -DEPTH)))
Z[~carve] = 0.0
Z = np.where(carve, G(Z.astype(np.float32), 0.7), 0.0)
Z = np.where((banm > 0) & (dist > BEV), 0.0, Z)
Z = np.clip(Z, -DEPTH, 0.0).astype(np.float32)
np.save(os.path.join(a.work, 'Z.npy'), Z)

# ------------------------------------------------------------------ 5. banner lettering (Cinzel Black -> clean closed outlines)
import uharfbuzz as hb, pathops
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools.pens.transformPen import TransformPen
black = os.path.join(a.work, 'Cinzel-Black.ttf')
instancer.instantiateVariableFont(TTFont(a.font), {'wght': 900}).save(black)
font = TTFont(black); gs = font.getGlyphSet(); order = font.getGlyphOrder()
hbfont = hb.Font(hb.Face(hb.Blob.from_file_path(black)))
CAPH, TRACK, MIN_CLEAR = 700.0, 10, 45      # font units

def glyph_path(g, x, y):
    p = pathops.Path(); gs[g].draw(TransformPen(p.getPen(), (1, 0, 0, 1, x, y))); return pathops.simplify(p, fix_winding=True)
def bez(last, pts, n):
    last = np.array(last); P = [np.array(q) for q in pts]; out = []
    for tt in np.linspace(0, 1, n)[1:]:
        if len(P) == 2: out.append((1 - tt)**2*last + 2*(1 - tt)*tt*P[0] + tt*tt*P[1])
        else: out.append((1 - tt)**3*last + 3*(1 - tt)**2*tt*P[0] + 3*(1 - tt)*tt*tt*P[1] + tt**3*P[2])
    return out
def contour_points(c, n=7):
    pts = []; last = None
    for verb, ps in c:
        if verb in (pathops.PathVerb.QUAD, pathops.PathVerb.CUBIC):
            pts += bez(last, ps, n); last = ps[-1]
        elif ps:
            pts.append(np.array(ps[0])); last = ps[0]
    return pts
def rast_units(p, ox_, oy_, Wd, Hd, sc=0.5):
    m = np.zeros((Hd, Wd), np.uint8)
    for c in p.contours:
        pts = contour_points(c)
        if len(pts) > 2:
            tmp = np.zeros_like(m); cv2.fillPoly(tmp, [np.array([((q[0] - ox_)*sc, (oy_ - q[1])*sc) for q in pts], np.int32)], 1); m ^= tmp
    return m
def line_path(text):
    buf = hb.Buffer(); buf.add_str(text); buf.guess_segment_properties()
    hb.shape(hbfont, buf, {'kern': True, 'liga': False})
    x = 0; p = pathops.Path(); prev = None
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        g = order[info.codepoint]
        gp = glyph_path(g, x + pos.x_offset, pos.y_offset)
        if prev is not None and len(list(gp.contours)):
            for extra in range(0, 400, 5):     # push right until it clears the previous letter by MIN_CLEAR
                cand = glyph_path(g, x + pos.x_offset + extra, pos.y_offset)
                b1, b2 = prev.bounds, cand.bounds
                ox_, oy_ = min(b1[0], b2[0]) - 60, max(b1[3], b2[3]) + 60
                Wd = int((max(b1[2], b2[2]) - ox_ + 60)*0.5); Hd = int((oy_ - min(b1[1], b2[1]) + 60)*0.5)
                k = int(MIN_CLEAR*0.5)
                ma = cv2.dilate(rast_units(prev, ox_, oy_, Wd, Hd), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*k + 1, 2*k + 1)))
                if (ma & rast_units(cand, ox_, oy_, Wd, Hd)).sum() == 0:
                    break
            x += extra; gp = cand
        p.addPath(gp)
        if len(list(gp.contours)): prev = gp
        x += pos.x_advance + TRACK
    p = pathops.simplify(p, fix_winding=True)
    return p, p.bounds
paths = [line_path(tx) for tx in ('SMILING’S', 'MY FAVORITE')]
MARGIN = BEV + 0.08
safe = cv2.erode(banm, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*int(MARGIN*PPI) + 1,)*2))
ys, xs = np.nonzero(banm)
cx_in = (xs.min() + xs.max() + 1)/2/PPI
top_in = STOCK_H - ys.min()/PPI; bot_in = STOCK_H - (ys.max() + 1)/PPI
def raster(placed):
    m = np.zeros((HPX, W), np.uint8)
    for p, sc, dx, dy in placed:
        for c in p.contours:
            pts = np.round(np.array([((q[0]*sc + dx)*PPI*8, (STOCK_H - (q[1]*sc + dy))*PPI*8) for q in contour_points(c, 9)])).astype(np.int32)
            tmp = np.zeros_like(m); cv2.fillPoly(tmp, [pts], 1, shift=3); m ^= tmp
    return m
def layout(capin):
    sc = capin/CAPH; gap = 0.40*capin
    mid = (top_in + bot_in)/2 - 0.03*capin/0.47
    base1 = mid + (2*capin + gap)/2 - capin; base2 = base1 - gap - capin
    return [(p, sc, cx_in - (b[2] - b[0])*sc/2 - b[0]*sc, base) for (p, b), base in zip(paths, (base1, base2))]
for capin in np.arange(0.80, 0.15, -0.005):
    placed = layout(capin); tm = raster(placed)
    if (tm & (1 - safe)).sum() == 0:
        break
def fnum(v):
    v = round(v, 4) + 0.0
    return f'{v:.4f}'.rstrip('0').rstrip('.') if v != 0 else '0'
def svg_d(c, sc, dx, dy):
    U = 96.0; T = lambda pt: ((pt[0]*sc + dx)*U, (STOCK_H - (pt[1]*sc + dy))*U)
    out = []; last = None
    for verb, pts in c:
        if verb == pathops.PathVerb.MOVE:
            x, y = T(pts[0]); out.append(f'M{fnum(x)} {fnum(y)}'); last = pts[0]
        elif verb == pathops.PathVerb.LINE:
            x, y = T(pts[0]); out.append(f'L{fnum(x)} {fnum(y)}'); last = pts[0]
        elif verb == pathops.PathVerb.QUAD:      # exact quadratic -> cubic
            p0, p1, p2 = np.array(last), np.array(pts[0]), np.array(pts[1])
            q = [T(p0 + 2/3*(p1 - p0)), T(p2 + 2/3*(p1 - p2)), T(p2)]
            out.append('C' + ' '.join(f'{fnum(x)} {fnum(y)}' for x, y in q)); last = pts[1]
        elif verb == pathops.PathVerb.CUBIC:
            out.append('C' + ' '.join(f'{fnum(x)} {fnum(y)}' for x, y in map(T, pts))); last = pts[2]
        elif verb == pathops.PathVerb.CLOSE:
            out.append('Z')
    return ' '.join(out)
contours = [svg_d(c, sc, dx, dy) for p, sc, dx, dy in placed for c in p.contours]

# ------------------------------------------------------------------ 6. write heightmaps + SVG
hgt = Z + COMP_H
A = np.round((1 - hgt/COMP_H)*255).clip(0, 255).astype(np.uint8)        # A: black = high
Image.fromarray(A, 'L').save(os.path.join(a.out, f'{a.name}_heightmap_A_black-is-high.png'), dpi=(PPI, PPI), optimize=True)
Image.fromarray((255 - A).astype(np.uint8), 'L').save(os.path.join(a.out, f'{a.name}_heightmap_B_white-is-high.png'), dpi=(PPI, PPI), optimize=True)
U = 96.0
def ellipse_d(cx, cy, ea, eb, n=8):
    k = 4/3*math.tan(math.pi/(2*n)); f = lambda val: fnum(val*U)
    Pt = lambda th: (cx + ea*math.cos(th), cy + eb*math.sin(th)); Dv = lambda th: (-ea*math.sin(th), eb*math.cos(th))
    x0, y0 = Pt(0); d = [f'M{f(x0)} {f(STOCK_H - y0)}']
    for i in range(n):
        t0, t1 = 2*math.pi*i/n, 2*math.pi*(i + 1)/n
        p0, p1, d0, d1 = Pt(t0), Pt(t1), Dv(t0), Dv(t1)
        c1 = (p0[0] + k*d0[0], p0[1] + k*d0[1]); c2 = (p1[0] - k*d1[0], p1[1] - k*d1[1])
        d.append(f'C{f(c1[0])} {f(STOCK_H - c1[1])} {f(c2[0])} {f(STOCK_H - c2[1])} {f(p1[0])} {f(STOCK_H - p1[1])}')
    return ' '.join(d + ['Z'])
svg = ['<?xml version="1.0" encoding="UTF-8" standalone="no"?>',
       f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" width="{STOCK_W:g}in" height="{STOCK_H:g}in" viewBox="0 0 {STOCK_W*U:g} {STOCK_H*U:g}">',
       f'  <title>Smiling sign vectors - {STOCK_W:g} x {STOCK_H:g} in oval plaque</title>',
       '  <g id="STOCK_OUTLINE" fill="none" stroke="#888888" stroke-width="1">',
       f'    <path id="stock_outline" d="{ellipse_d(STOCK_W/2, STOCK_H/2, STOCK_W/2, STOCK_H/2)}"/>', '  </g>',
       '  <g id="TOOLPATH_BOUNDARY" fill="none" stroke="#0070ff" stroke-width="1">',
       f'    <path id="toolpath_boundary" d="{ellipse_d(STOCK_W/2, STOCK_H/2, BOUND_A, BOUND_B)}"/>', '  </g>',
       '  <g id="BANNER_TEXT_VCARVE" fill="#000000" stroke="none">']
svg += [f'    <path id="text_{i + 1:02d}" d="{d}"/>' for i, d in enumerate(contours)] + ['  </g>', '</svg>', '']
open(os.path.join(a.out, f'{a.name}_vectors.svg'), 'w').write('\n'.join(svg))
json.dump(dict(name=a.name, PPI=PPI, W=W, H=HPX, STOCK_W=STOCK_W, STOCK_H=STOCK_H, CARVE_A=CARVE_A, CARVE_B=CARVE_B,
               BOUND_A=BOUND_A, BOUND_B=BOUND_B, DEPTH=DEPTH, COMP_H=COMP_H, BEV=BEV, cap=float(capin), n_text=len(contours)),
          open(os.path.join(a.work, 'params.json'), 'w'), indent=1)
print(f'stock {STOCK_W:g} x {STOCK_H:g} in | carved oval {2*CARVE_A:g} x {2*CARVE_B:g} | boundary {2*BOUND_A:g} x {2*BOUND_B:g} | '
      f'heightmap {W} x {HPX} px | cap height {capin:.3f} in | {len(contours)} letter contours')
