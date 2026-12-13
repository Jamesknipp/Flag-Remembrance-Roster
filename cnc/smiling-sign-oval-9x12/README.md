# "Smiling's My Favorite" relief sign: Carbide Create (Pro) files, 9 x 12 in oval

Built for a **9" x 12" basswood oval plaque**.

![Simulated carved result](preview_carved_result.jpg)

## What's in this folder

| File | What it is |
|---|---|
| **`smiling-sign.c2d`** | Carbide Create project. Stock is 9 x 12 x 0.75 in, zeroed at the center and the stock top. It has 3 vector layers (stock outline, 3D boundary, banner text) and the banner V-carve toolpath (#301 90° bit, start depth 0). **It does not contain the 3D relief**; you add that in step 4. |
| `smiling-sign_heightmap_A_black-is-high.png` | 3D relief heightmap, 9.000" x 12.000" (1143 x 1524 px at 127 px/in). **Try this one first.** |
| `smiling-sign_heightmap_B_white-is-high.png` | Exact same relief, colors inverted. Use **only** if A shows up pushed in. |
| `smiling-sign_vectors.svg` | The same vectors as the `.c2d`, as a backup import. |
| `preview_carved_result.jpg` | Simulation of a 1/8" ball nose finish plus the V-carve |
| `preview_vectors_on_heightmap.jpg` | Proof that the text and boundary line up with the relief |

### About the `.c2d`

The `.c2d` is written in the Carbide Create V8 SQLite format, based on a [public format reference](https://github.com/VoriaLabs/c2d-tool/blob/main/docs/C2D-FORMAT.md). A script compared it field by field with a file saved by Carbide Create build 815: same tables, the same 32 job settings, the same JSON keys on every layer, vector and toolpath, and every vector within 0.0004" of the SVG. It has not been opened in Carbide Create itself.

The 3D image component and the 3D roughing/finishing toolpaths are **not** in the file. Their storage format isn't documented, and no public sample file contains one, so writing them would be guessing.

> 3D roughing and finishing need **Carbide Create Pro**. The free version can still run the V-carve that's already in the file.

## Design numbers (all checked by script)

* Stock: 9.000" x 12.000" oval. Center at X 4.5, Y 6.0 from the lower-left of the 9 x 12 box.
* Carved area: 7.50" x 10.50" oval with a rolled bead frame. Everything outside it is left untouched.
* Toolpath boundary vector: 7.75" x 10.75" oval, 1/8" outside the carved area, so the finishing bit can clean the frame edge.
* Relief depth: **0.250" maximum** below the stock top. The banner panel is left flat at the **original stock surface** (Z = 0).
* Lettering: Cinzel Black, 0.375" capitals, centered on the flat banner panel. The nearest slope is 0.107" from any letter. The widest stroke is 0.126", which gives a V-carve depth of **0.063" with the 90° #301** (0.109" with a 60° bit).

## 1. Check your blank

Measure the **flat top** of the plaque, not counting the routed edge. It must be at least **7.75" x 10.75"**. If it's smaller, the design has to be rebuilt smaller (see "Rebuilding at another size"). Don't scale it in Carbide Create, because the text clearances were computed for this size.

## 2. Open the project

Open `smiling-sign.c2d`. A Notes panel shows the remaining steps.

## 3. Check Job Setup

* Thickness is set to **0.75**. Measure your plaque and fix the value if it differs.
* Pick **your machine**. The file says Shapeoko 5 Pro.
* Zero must read **Center** for X/Y and **Top** for Z. If it shows anything else, set it to Center before making toolpaths.
* Leave width 9 and height 12 alone.

## 4. Add the 3D relief (the only part not pre-filled)

1. Click the **grey stock-outline oval**, the biggest one.
2. On the **Model** tab, add an **Image** component → `smiling-sign_heightmap_A_black-is-high.png`
   * **Height: 0.30**. This includes a 0.05" built-in base that never gets cut, so the deepest carve stays at 0.25".
   * Base height **0**, Invert **unchecked**, Mode **Add**
   * If it asks for a size instead of using the selected oval, use **W 9.000, H 12.000**, centered on the stock.
3. **Look at the 3D view.** The face, hat and banner should stick **out** like a coin. If it looks pushed **in**, like a mold, delete that component and use `smiling-sign_heightmap_B_white-is-high.png` instead, still with Invert unchecked.
4. Click the **blue 3D-boundary oval** and add the two 3D toolpaths from the table below.

Why two heightmap files instead of the Invert box: neither file contains a pure-white or pure-black "zero height" pixel, which can create holes in a Carbide Create model. Inverting a file would bring that pixel value back.

## 5. Toolpaths (basswood, Shapeoko-class machine)

Rows 1 and 2 are yours to add. **Row 3 is already in the `.c2d`.** Select the **blue 7.75 x 10.75 boundary oval** before creating each 3D toolpath.

| # | Toolpath | Bit | Key settings | Feed / plunge / RPM |
|---|---|---|---|---|
| 1 | **3D Roughing** | 1/4" flat end mill | Stepover 40%, depth per pass 0.08", stock to leave 0.015" | 70 ipm / 25 ipm / 18k |
| 2 | **3D Finishing** | 1/16" ball nose | Stepover **0.006"**, angle 45° | 50 ipm / 15 ipm / 18k |
| 2 alt | 3D Finishing, faster and softer | 1/8" ball nose | Stepover 0.010", angle 45° | 60 ipm / 20 ipm / 18k |
| 3 | **V-Carve** *(already in file)*: Banner text layer | #301 90° V-bit | Start depth **0**, max 0.100" (letters bottom out at 0.063") | 45 ipm / 12 ipm / 18k |

* At this size the 1/16" ball nose is the better finisher. In simulation the 1/8" ball leaves more than 0.010" of extra wood on 5.0% of the carved area (hair curls, snowflakes, the "SYRUP" label); the 1/16" ball leaves that on 1.3%.
* Carbide Create's built-in Soft Wood values for these bits are also fine.
* The letters sit on the uncut stock surface, so a V-carve start depth of 0 is correct and the toolpath order doesn't matter. If you'd rather use a 60° V-bit, swap the tool in the V-carve; letters then cut 0.109" deep.
* Rough time estimate: roughing about 30 min, finishing about 3.5 h with the 1/16" ball (about 2 h with the 1/8"), V-carve about 10 min.

## 6. Simulate before you cut

Check every item:

- [ ] The ring of plaque outside the carved oval is **untouched**.
- [ ] The banner panel is flat and uncut except for the letters.
- [ ] The deepest areas (background) are about **0.25"** down. Nothing goes deeper.
- [ ] The letters read **SMILING'S / MY FAVORITE** and aren't mirrored.

If any item fails, don't cut.

## 7. Workholding and zero

* The profiled oval edge doesn't clamp well. Use the **painter's tape + CA glue** method on the back, or double-sided carpet tape.
* Keep clamps or screws outside the 7.75 x 10.75 boundary plus the bit radius.
* XY zero at the **center** of the plaque, matching the `.c2d`. Find it by marking the midpoint of the 9" width and of the 12" length.
* Z zero on the **top surface** near the center.
* Cut order: 1 → 2 → 3. Change bits and re-zero Z after every bit change.

## 8. Save

**File → Save** once the 3D component and toolpaths are added.

## Rebuilding at another size

Everything here is generated by the scripts in [`../tools`](../tools). The plaque size is two numbers:

```bash
python3 cnc/tools/build_sign.py SOURCE.png MODELS_DIR Cinzel.ttf WORK_DIR OUT_DIR --stock-w 9 --stock-h 12
python3 cnc/tools/check_sign.py WORK_DIR OUT_DIR
python3 cnc/tools/make_c2d.py   WORK_DIR OUT_DIR notes.txt 0.75
```

`SOURCE.png` is the round source picture (not stored in this repo). `MODELS_DIR` holds `depth_anything_v2_vits.onnx` and `depth_anything_v2_vitb.onnx` from the [Depth-Anything-ONNX v2.0.0 release](https://github.com/fabio-sim/Depth-Anything-ONNX/releases/tag/v2.0.0). `Cinzel.ttf` is the variable font from [Google Fonts](https://github.com/google/fonts/tree/main/ofl/cinzel) (OFL).
