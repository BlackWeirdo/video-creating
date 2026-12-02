---
videomd: 1
part: remake
tokens: 1631
---

## Remake plan

### Step by step

This is a motion-graphics explainer. Do the steps in this order; the detail for each is in the matching subsection below.

1. **Write the content**: one picture of your own for each of the 2 shots in the shot list
2. **Motion graphics**: have the agent make an editable first version and change the text and pictures on top of it rather than starting from scratch; the first version is only a start, where it differs from the original is under “Code build”
3. **Put it together and compare**: hand the shots you made to the agent; it places them on the original timeline, keeps the original where yours are missing, and renders a side-by-side comparison with the original

**code render / screen capture 2 shots → 1 code project**

### Code composition

Have a strong coding model (such as Claude Opus 5.5 or later, or the Gemini 4 series) rebuild it in code as one project, optionally on an HTML video framework such as HyperFrames or Remotion: cuts, transitions and each shot's key frames from "Rhythm and key frames", layout, colours and elements from the scenes below. Text and UI are 100% controllable, changing copy is a data change.

- Part 1: shots #1, #2 (0.0–6.0s)

Remake assets (all in the report folder; hand them over together with the data below to whoever writes the code, or to an LLM):
- `shots/shot_XXX_first.jpg` / `_last.jpg`: first / last frame of each shot at full size, for layout, type size and margins
- `shots/shot_XXX_strip.jpg`: key frames about every 0.5 s, to follow the animation
- `shots/shot_XXX_elements.jpg` and `_el_NN.jpg` / `_st_NN.jpg` / `_ly_NN.jpg`: full-size crop of every element once settled, numbered as in the motion timeline; redraw shapes from them, cut out icons, logos and illustrations that cannot be redrawn
- `packaging/overlays.ass`, `packaging/timeline.json`: timing, position and colour of the text

How to build the pictures (by the measured picture type):
- procedural colour field: GLSL fragment shader (fractal / noise / plasma) via Three.js ShaderMaterial or a WebGL canvas, time passed as a uniform each frame
- gradients / colour fields: CSS linear / radial gradients, or a few large circles with filter: blur() drifting slowly; glass cards with backdrop-filter

| Shot | Time | Build | Picture | Camera | Colours | On-screen text |
|---|---|---|---|---|---|---|
| #1 | 0.0–3.0s | procedural colour field | (to fill from the images: what the elements form and how they move) | static frame, elements move inside it | ground #f90904 · #00fbfd #fdfd17 #01fb10 #000cfa · drawn #3f16fd #fffd03 #00fe03 #f10301 | 00:00:00.733 / 00:00:01.733 / 82 |
| #2 | 3.0–6.0s | gradients / colour fields | (to fill from the images: what the elements form and how they move) | static | ground #221c9a · #010308 #cecfd1 #13babe #b81b13 · drawn #019f1a #bf0001 #ecebed #c1be02 | — |

**Picture scenes** (a new scene whenever what is drawn moves or changes shape as a whole inside a shot. `frames/` holds first / middle / last full-size frames per scene, `scene_XX_layer.png` the drawn layer of the middle frame (background and text removed, alpha by how strongly it stands out), `frames/points/scene_XX.json` samples of that layer, one `x y r g b a` per row with x, y in 0–1. Place particles, trace lines or redraw shapes from these instead of guessing from a description. `track` in `frames/scenes.json` follows the layer's centre and spread over time)

| Scene | Shot | Time | Ground | Background glow | Drawn colours | Pieces | Area (x0 y0 x1 y1) | Motion |
|---|---|---|---|---|---|---|---|---|
| scene_01 | #1 | 0.0–1.5s | #da5f0d | #9de715, centre (0.52, 0.49), radius 0.56 | #01fe42 #0701fd #fef701 | 103 | 0.17 0.02 0.89 0.98 | near still |
| scene_02 | #1 | 1.5–3.0s | #daf70c | #6514ea, centre (0.44, 0.49), radius 0.57 | #0201fd #f70768 #02fe03 | 37 | 0.07 0.02 0.82 0.98 | morphs in from the last scene |
| scene_03 | #2 | 3.0–6.0s | #0003be | #b9bbd2, centre (0.23, 0.41), radius 0.48 | #be4200 #009f18 #ededed | 6 | 0.15 0.02 0.92 0.97 | near still |

Per-shot motion timeline (measured: positions in % of frame width / height, colours sampled once the element settles; read together with the key-frame strip)

**Motion #1 0.0–3.0s · 3 events**

- Ground #f90904; other main colours #00fbfd #fdfd17 #01fb10 #000cfa; drawn layer #3f16fd #fffd03 #00fe03 #f10301
Element crops (numbers match the motion list below; L = the continuously moving layer mid-shot and at the end, S = elements that never move), full-size files in `shots/`:

- S1. never moves: shape / text block · x 0%–7%, y 0%–2% · #7e0000 · text “00:00:00.733 / 2210:00:00 / 00:00:01.733” · [crop](shots/shot_001_st_01.jpg)
- S2. never moves: shape / text block · x 9%–100%, y 0%–25% · #0000ff · text “82” · [crop](shots/shot_001_st_02.jpg)
- S3. never moves: shape / text block · x 9%–16%, y 6%–10% · #fe0000 · [crop](shots/shot_001_st_03.jpg)
- S4. never moves: shape / text block · x 0%–9%, y 15%–20% · #fe0000 · [crop](shots/shot_001_st_04.jpg)
- S5. never moves: shape / text block · x 20%–36%, y 15%–36% · #00fe01 · [crop](shots/shot_001_st_05.jpg)
- S6. never moves: shape / text block · x 56%–64%, y 22%–28% · #0000ff · [crop](shots/shot_001_st_06.jpg)
- S7. never moves: shape / text block · x 2%–13%, y 32%–39% · #fe0000 · [crop](shots/shot_001_st_07.jpg)
- S8. never moves: shape / text block · x 11%–20%, y 34%–39% · #fe0000 · [crop](shots/shot_001_st_08.jpg)
- [crop L1](shots/shot_001_ly_01.jpg) [crop L2](shots/shot_001_ly_02.jpg) · Continuous layer: 6% of the frame moves through the whole shot (x 7%–84%, y 0%–88%), e.g. drifting gradients, particle flow, breathing glow
1. 0.07–0.47s · top (x 0%–87%, y 0%–44%) · changes, moves rightward, ease-out · #cb2c2c · text “00:00:00.733 / 2210:00:00 / 00:00:01.733” · [crop](shots/shot_001_el_01.jpg)
2. 0.13–0.80s · top left (x 0%–40%, y 8%–45%) · changes, unfolds downward (draw-on / grow / wipe), linear · #fefe00 · [crop](shots/shot_001_el_02.jpg)
3. 0.93–2.73s · top right (x 76%–100%, y 11%–44%) · changes, unfolds downward (draw-on / grow / wipe), ease-in · #dc97d5 · [crop](shots/shot_001_el_03.jpg)

**Motion #2 3.0–6.0s · 0 events**

- Ground #221c9a; other main colours #010308 #cecfd1 #13babe #b81b13; drawn layer #019f1a #bf0001 #ecebed #c1be02
- No element motion measured (still picture or only slight changes)
