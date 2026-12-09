// Written for Video Creator V2 using the papercraft library (MIT, commit 30e9aaf).
import * as P2 from 'papercraft/lib/paperkit-2d.js';
import {
  smootherstep,
  polarCameraPos,
  checkContinuity,
} from 'papercraft/lib/paper-motion.js';
import { createLife } from 'papercraft/lib/paper-life.js';
import { createHarness } from 'papercraft/templates/popup-3d/harness.js';
import {
  PALETTE,
  buildLanternShophouse,
  makeOverheadLanternSpan,
  makeRiverfrontLanternPost,
  buildMooredWoodenSampan,
  makeBougainvilleaPlanter,
  makePottedKumquatTree,
  makeQuayStoneBollard,
  buildWoodenTeaBench,
  makeSleepingQuayCat,
  makeRiverbankFloraTuft,
  buildOldTownBackdropSails,
} from './pieces.js';

const Q = new URLSearchParams(location.search);
const IS_GLIDE = Q.get('cam') === 'glide';
const GLIDE_DUR = Math.max(1, Number(Q.get('dur')) || 8);
const GLIDE_FROM = 3.2;

// Moods for "Phố đèn lồng" (C1, C4, C6):
// - `day`: base world lighting (`glow = 0.35`, `lamp = 0`, lanterns unlit, no glow on water).
// - `dusk`: warm sunset (`glow = 1.12`, `lamp = 2.6`), lanterns turn on; warm plum-amber leak
//   and unobstructed front-left key keep every shophouse facade in its own yellow-ochre colour (C6).
// - `night`: lanterns are the primary light source (`glow = 1.54`, `lamp = 3.35`), shining as the
//   brightest areas alongside lit windows while far haze (`hazeStart = 24`) stays behind the street!
const LANTERN_MOODS = {
  dusk: {
    key: '#ffb88e',
    ki: 2.68,
    dir: [-0.48, 0.54, 0.76],
    fill: '#8678b6',
    fi: 0.92,
    sky: '#b3a0d6',
    skyG: '#5c4d78',
    si: 0.74,
    leak: '#7c5576',
    glow: 1.12,
    lamp: 1.85,
    post: {
      exposure: 0.79,
      tint: [1.015, 0.982, 1.0],
      saturation: 0.96,
      haze: '#c48fa2',
      hazeStart: 28,
      hazeEnd: 84,
      hazeAmount: 0.4,
      vignette: 0.14,
      vignetteColor: '#1b1430',
      shadowTint: '#222150',
      shadowLift: 0.025,
    },
  },
  night: {
    key: '#c8d6ff',
    ki: 0.92,
    dir: [-0.45, 0.88, 0.78],
    fill: '#667fc4',
    fi: 0.44,
    sky: '#354fa4',
    skyG: '#1a1f34',
    si: 0.48,
    leak: '#23347e',
    wrap: 0.42,
    glow: 1.56,
    lamp: 2.35,
    post: {
      exposure: 0.78,
      tint: [0.995, 0.988, 1.02],
      saturation: 1.08,
      haze: '#0e1840',
      hazeStart: 24,
      hazeEnd: 64,
      hazeAmount: 0.85,
      vignette: 0.2,
      vignetteColor: '#070b1e',
      shadowTint: '#111940',
      shadowLift: 0.022,
    },
  },
};

// Gently curving riverfront stone quay line (`bờ kè đá` around z ~ +1.15)
const quayZ = (x) =>
  1.18 + Math.sin(x * 0.15 + 0.3) * 0.34 + Math.cos(x * 0.27) * 0.16;

const H = createHarness({
  stock: PALETTE.stock,
  ground: PALETTE.ground,
  bounds: { x0: -60, x1: 60, z0: -62, z1: 42 },
  view: {
    yaw: 0,
    pitch: 42.5,
    dist: 53.5,
    fov: 26,
    closer: 1.32,
    subjectY: 0.14,
    target: [-0.1, 2.35, -4.15],
  },
  subject: [-0.1, 2.85, -4.45],
  focus: [-0.1, 2.65, -3.95],
  roam: IS_GLIDE,
  crossTurn: IS_GLIDE ? 34 : 24,
  camBox: { x0: -6.0, x1: 6.0, z0: -8.5, z1: -1.0 },
  moods: LANTERN_MOODS,
  light: {
    // Front-left daylight key (`z = +0.78`) illuminates EVERY shophouse facade directly without
    // neighbour-on-neighbour cast shadow occlusion while throwing warm amber shadows onto the street!
    keyDir: [-0.46, 0.88, 0.78],
    key: '#ffe1bc',
    keyIntensity: 2.95,
    fill: '#f1dcc4',
    fillIntensity: 0.64,
    sky: '#fff2de',
    ground: '#a69178',
    skyIntensity: 0.35,
    leak: '#945528',
    distance: 118,
    shadowExtent: 54,
  },
  lens: {
    haze: '#d8c5a2',
    hazeStart: 34,
    hazeEnd: 94,
    hazeAmount: 0.26,
    exposure: 0.77,
    contrast: 1.19,
    tint: [1.012, 0.996, 0.99],
    saturation: 0.96,
    // C5 & `look.md` section 9: keep `greenDesat <= 0.1` so teal shutters & river water stay true teal!
    greenDesat: 0.08,
    aoTint: '#522b12',
    shadowTint: '#361c0b',
    vignette: 0.08,
  },
});

const { flags } = H;

// ---- 1. Printed Ground: pale desaturated limestone street & sidewalk (`palettes.md` Rule 9 & C5),
//         cut-stone riverbank embankment (`bờ kè đá in vào trang`), and calm printed teal river (`mép sông nhỏ`)!
//         NOTE (C4): ZERO baked light reflections on the street or water so `day` stays completely natural!
H.printGround(({ g, ppu, X, Z, rnd, washes, torn, drifts, water }) => {
  washes([
    PALETTE.stoneLight,
    PALETTE.ground,
    PALETTE.stoneMid,
    '#ebe7de',
  ]);

  // Soft muted olive-sage garden courtyard patches behind the shophouses (`z < -10.5`)
  const backGarden = [
    [-46, -54],
    [46, -54],
    [46, -10.5],
    [-46, -10.5],
  ];
  torn(backGarden, '#cfd5c4', 'rgba(250, 246, 236, 0.6)');

  // Pale limestone riverfront street & promenade slab (`z = -10.5 .. quayZ(x)`)
  const promPoly = [[-54, -10.8], [54, -10.8]];
  for (let x = 54; x >= -54; x -= 1.5) {
    promPoly.push([x, quayZ(x) + 0.18]);
  }
  torn(promPoly, PALETTE.stoneLight, 'rgba(255, 252, 245, 0.8)');

  // Subtle pedestrian stone walkway band running along the shophouse fronts (`z = -5.6 .. -2.1`)
  const walkBand = [
    [-48, -5.8],
    [48, -5.8],
    [48, -2.0],
    [-48, -2.0],
  ];
  torn(walkBand, '#f5f2eb', 'rgba(255, 253, 248, 0.75)');

  // Clustered hand-printed pale limestone flagstone pavers on the promenade (subtle, low-saturation)
  drifts(
    (px, py) => {
      const wz = py / ppu + H.bounds.z0;
      if (wz > 0.7 || wz < -10.5) return;
      const pw = (0.48 + rnd() * 0.36) * ppu;
      const ph = (0.28 + rnd() * 0.2) * ppu;
      g.fillStyle =
        rnd() < 0.52
          ? P2.rgba(PALETTE.stoneDark, 0.22)
          : P2.rgba('#ffffff', 0.28);
      g.beginPath();
      g.roundRect(px - pw / 2, py - ph / 2, pw, ph, ph * 0.22);
      g.fill();
    },
    { n: 4200, inside: 0.52, outside: 0.08, threshold: 0.58 }
  );

  // Calm printed teal river (`xanh cổ vịt`, `look.md` Section 9 & C5/C7) filling the lower river edge past the sheet bounds!
  const riverPoly = [];
  for (let x = -58; x <= 58; x += 1.5) {
    riverPoly.push([x, quayZ(x) + 0.52]);
  }
  riverPoly.push([58, 46], [-58, 46]);

  const deepRiverPoly = [];
  for (let x = -58; x <= 58; x += 2.0) {
    deepRiverPoly.push([x, quayZ(x) + 2.5]);
  }
  deepRiverPoly.push([58, 46], [-58, 46]);

  water(riverPoly, {
    colors: [PALETTE.waterShallow, PALETTE.waterMid],
    rim: PALETTE.waterFoam,
    deepPts: deepRiverPoly,
    edge: 'cut',
    marks: 'ripples',
    markColor: 'rgba(228, 245, 245, 0.58)',
    flow: 0.04,
    density: 0.42, // sparse, calm ripple dashes so lower 30% stays serene for `tiktok_karaoke` (C7)
  });

  // Third soft deeper-teal step further out in the river (`z > quayZ + 5.2`)
  g.fillStyle = P2.rgba(PALETTE.waterDeep, 0.34);
  g.beginPath();
  for (let x = -58; x <= 58; x += 2.0) {
    const px = X(x);
    const pz = Z(quayZ(x) + 5.2);
    if (x === -58) g.moveTo(px, pz);
    else g.lineTo(px, pz);
  }
  g.lineTo(X(58), Z(46));
  g.lineTo(X(-58), Z(46));
  g.closePath();
  g.fill();

  // ---- Printed Cut-Stone Riverbank Embankment (`bờ kè đá in vào trang`, C2) along `quayZ(x)`:
  //      Two stepped courses of dressed coping stones + mortar joints + crisp dark water-lip shadow!
  for (let x = -42; x < 42; x += 1.12) {
    const z0 = quayZ(x);
    const z1 = quayZ(x + 1.06);
    const zm = (z0 + z1) * 0.5;
    const tone =
      Math.abs(Math.round(x * 3)) % 3 === 0
        ? PALETTE.stoneLight
        : Math.abs(Math.round(x * 3)) % 3 === 1
          ? PALETTE.stoneQuay
          : PALETTE.stoneMid;

    // Upper stone coping block
    g.fillStyle = tone;
    g.beginPath();
    g.roundRect(X(x), Z(zm - 0.34), 1.04 * ppu, 0.54 * ppu, 0.07 * ppu);
    g.fill();
    g.strokeStyle = P2.rgba(PALETTE.mortar, 0.52);
    g.lineWidth = 0.045 * ppu;
    g.stroke();

    // Lower stepped stone embankment face meeting the water
    g.fillStyle = P2.shade(tone, -0.14);
    g.beginPath();
    g.roundRect(X(x + 0.03), Z(zm + 0.2), 1.0 * ppu, 0.32 * ppu, 0.04 * ppu);
    g.fill();
  }

  // Thin crisp masonry lip shadow where the stone quay meets the teal river water
  g.strokeStyle = P2.rgba(PALETTE.ink, 0.34);
  g.lineWidth = 0.08 * ppu;
  g.beginPath();
  for (let x = -46; x <= 46; x += 1.0) {
    const px = X(x);
    const pz = Z(quayZ(x) + 0.54);
    if (x === -46) g.moveTo(px, pz);
    else g.lineTo(px, pz);
  }
  g.stroke();

  // Sparse fallen pink bougainvillea petals drifted along the stone sidewalk near the shophouses
  for (let i = 0; i < 64; i++) {
    const px = -14 + rnd() * 28;
    const pz = -5.4 + rnd() * 3.2;
    g.fillStyle =
      i % 2 === 0
        ? P2.rgba(PALETTE.bougPink, 0.55)
        : P2.rgba(PALETTE.bougPale, 0.65);
    g.beginPath();
    g.ellipse(
      X(px),
      Z(pz),
      0.085 * ppu,
      0.055 * ppu,
      rnd() * Math.PI,
      0,
      Math.PI * 2
    );
    g.fill();
  }
});

// ---- 2. Distant Blurred Old-Town Roofline Sails (`z ~ -20.5`, calm top-12% miniature depth)
buildOldTownBackdropSails(H);

// ---- 3. Row of 4 Distinct Hoi-An-Inspired Yellow-Ochre Shophouses (`z ~ -6.2 .. -5.9`, facing `+Z`):
//         Aligned side-by-side along the street so EVERY facade receives direct front-left key light
//         without casting a purple/blue shadow block onto any neighbour at `dusk` or `night` (C6)!
const westHouse = buildLanternShophouse(H, {
  x: -9.15,
  z: -6.22,
  w: 5.85,
  d: 4.8,
  wallH: 5.18,
  roofH: 1.75,
  variant: 'west',
  seed: 17,
});
H.popup(null, null, {
  node: westHouse,
  x: -9.15,
  z: -6.22,
  yaw: 0.03,
  height: 6.95,
  solid: 2.6,
});

const grandHouse = buildLanternShophouse(H, {
  x: -2.6,
  z: -6.05,
  w: 6.65,
  d: 5.4,
  wallH: 6.82,
  roofH: 2.12,
  variant: 'grand',
  seed: 29,
});
H.popup(null, null, {
  node: grandHouse,
  x: -2.6,
  z: -6.05,
  yaw: 0.01,
  height: 8.95,
  solid: 3.1,
});

const teaHouse = buildLanternShophouse(H, {
  x: 3.62,
  z: -5.92,
  w: 5.35,
  d: 5.1,
  wallH: 6.32,
  roofH: 1.96,
  variant: 'tea',
  seed: 43,
});
H.popup(null, null, {
  node: teaHouse,
  x: 3.62,
  z: -5.92,
  yaw: -0.02,
  height: 8.28,
  solid: 2.6,
});

const eastHouse = buildLanternShophouse(H, {
  x: 9.45,
  z: -6.15,
  w: 5.8,
  d: 4.8,
  wallH: 5.3,
  roofH: 1.8,
  variant: 'east',
  seed: 59,
});
H.popup(null, null, {
  node: eastHouse,
  x: 9.45,
  z: -6.15,
  yaw: -0.03,
  height: 7.1,
  solid: 2.6,
});

// ---- 4. Overhead Strings of Round Paper Lanterns Hung Across the Street (`hàng đèn lồng tròn giăng ngang phố`, C2–C4, C7):
//         Four staggered single-cord diagonal spans in two depth planes (`z ~ -3.2` and `z ~ -1.75`)
//         so every cord has 100% open air around its hanging red, orange, and golden lanterns,
//         keeping the street promenade open while spanning edge-to-edge across the entire `glide`!
const spanConfigs = [
  { x: -4.85, z: -1.92, yaw: 0.18, spanW: 7.4, postH: 4.92, sag: 0.64, count: 6, res: 0.95, seed: 101 },
  { x: 4.75, z: -1.9, yaw: -0.18, spanW: 7.4, postH: 4.92, sag: 0.64, count: 6, res: 0.95, seed: 113 },
  { x: -0.05, z: -3.15, yaw: -0.11, spanW: 8.2, postH: 5.26, sag: 0.62, count: 7, res: 0.92, seed: 127 },
  { x: 0.05, z: -1.38, yaw: 0.09, spanW: 6.6, postH: 4.82, sag: 0.56, count: 5, res: 0.95, seed: 139 },
];

const spanHandles = [];
for (const cfg of spanConfigs) {
  const span = makeOverheadLanternSpan(cfg);
  const h = H.popup(span.pts, span.paint, {
    x: cfg.x,
    z: cfg.z,
    yaw: cfg.yaw,
    res: cfg.res,
    sway: 0.32,
    solid: 0.35,
  });
  H.glowing(h.group);
  spanHandles.push(h);
}

// Carved 3D slotted-cross riverfront lantern posts along the stone quay walkway (`cross: true` + `H.glowing`)
for (const [px, pz, sc, sd] of [
  [-7.4, 0.35, 0.94, 131],
  [-1.95, 0.58, 0.98, 137],
  [3.95, 0.55, 0.96, 143],
  [8.65, 0.32, 0.93, 149],
]) {
  const post = makeRiverfrontLanternPost(sd);
  const h = H.popup(post.pts, post.paint, {
    x: px,
    z: pz,
    cross: true,
    scale: sc,
    sway: 0.14,
    solid: 0.35,
  });
  H.glowing(h.group);
}

// ---- 5. Street & Stone Embankment Dressing: Bougainvillea tubs, Kumquat pots, Empty Tea Benches,
//         Stone Quay Bollards, Sleeping Cat, and Empty Moored Wooden Sampan Boat!
for (const [bx, bz, sc, sd] of [
  [-5.75, -4.65, 0.92, 171],
  [0.62, -4.55, 0.96, 177],
  [6.35, -4.62, 0.9, 183],
]) {
  const boug = makeBougainvilleaPlanter(sd);
  H.popup(boug.pts, boug.paint, {
    x: bx,
    z: bz,
    cross: true,
    scale: sc,
    sway: 0.28,
    solid: 0.42,
  });
}

for (const [kx, kz, sc, sd] of [
  [-3.95, -4.68, 0.86, 191],
  [-1.18, -4.68, 0.86, 197],
  [2.18, -4.48, 0.88, 203],
]) {
  const kum = makePottedKumquatTree(sd);
  H.popup(kum.pts, kum.paint, {
    x: kx,
    z: kz,
    cross: true,
    scale: sc,
    sway: 0.22,
    solid: 0.38,
  });
}

// Empty dark-timber street benches outside shophouses (NO people)
const benchA = buildWoodenTeaBench(H, { x: -4.45, z: -3.85, seed: 211 });
H.popup(null, null, { node: benchA, x: -4.45, z: -3.85, yaw: 0.05, height: 0.7, solid: 0.5 });

const benchB = buildWoodenTeaBench(H, { x: 4.95, z: -3.75, seed: 217 });
H.popup(null, null, { node: benchB, x: 4.95, z: -3.75, yaw: -0.06, height: 0.7, solid: 0.5 });

// Cut-stone mooring bollards spaced along the stone riverbank embankment (`bờ kè đá`)
for (const [qx, sd] of [
  [-5.4, 223],
  [-0.45, 227],
  [1.35, 233],
  [6.15, 239],
]) {
  const bol = makeQuayStoneBollard(sd);
  H.popup(bol.pts, bol.paint, {
    x: qx,
    z: quayZ(qx) - 0.08,
    scale: 0.94,
    solid: 0.32,
  });
}

// Curled sleeping calico cat on the warm stone quay (`paper-life` `perch`)
const catPiece = makeSleepingQuayCat(241);
const catHandle = H.popup(catPiece.pts, catPiece.paint, {
  x: -0.95,
  z: quayZ(-0.95) - 0.32,
  scale: 0.96,
});

// Empty moored wooden sampan boat gently floating near the stone embankment (`không người`, `không số`)
const sampanNode = buildMooredWoodenSampan(H, { x: 2.35, z: 2.68, seed: 251 });
const sampanHandle = H.popup(null, null, {
  node: sampanNode,
  x: 2.35,
  z: 2.68,
  yaw: -0.14,
  height: 1.55,
  level: true,
});

// Soft riverbank reed & blossom tufts tucked ONLY along the stone riverbank edges
// so the lower 30% river water stays 100% calm, flat, and serene for `tiktok_karaoke` subtitles (C7)!
for (const [fx, fz, sc, sd] of [
  [-6.35, quayZ(-6.35) + 0.12, 0.95, 261],
  [7.15, quayZ(7.15) + 0.12, 0.95, 267],
]) {
  const tuft = makeRiverbankFloraTuft(sd);
  H.popup(tuft.pts, tuft.paint, {
    x: fx,
    z: fz,
    scale: sc,
    sway: 0.35,
  });
}

// ---- 6. Practical Warm Lamp Pools (`H.lamp`, C4: TOTAL = 7 <= 8!):
//         - 3 warm pools beneath the overhead lantern clusters across the street
//         - 2 warm doorway/window pools outside the main shophouses
//         - 2 low water-surface reflection pools so warm lantern glow shimmers on the river
//           ONLY at `dusk` and `night` (`lamp = 0` at `day`!)
H.lamp(-4.8, 3.85, -2.3, 0.95, 11.5);
H.lamp(0.0, 4.05, -2.0, 1.15, 12.5);
H.lamp(4.8, 3.85, -2.2, 1.0, 11.5);
H.lamp(-2.6, 2.15, -4.6, 0.85, 9.5);
H.lamp(3.6, 2.1, -4.4, 0.8, 9.5);
H.lamp(-1.6, 1.25, 2.35, 0.78, 10.5);
H.lamp(2.5, 1.25, 2.75, 0.85, 10.5);

// ---- 7. Paper Life & Gentle Idle Motion (`paper-life.js` + `H.onStep`)
const life = createLife({
  scene: H.scene,
  camera: H.camera,
  heroHeight: H.heroHeight,
  seed: 31,
  wind: [0.88, 0.32],
});
life.setNight(flags.MOOD === 'night' ? 1 : flags.MOOD === 'dusk' ? 0.55 : 0);

// Sparse drifting pink bougainvillea petals (kept light so lower third stays calm)
life.fallers({
  count: 14,
  cut: 'petal',
  colors: [PALETTE.bougPink, PALETTE.bougPale, '#fff6ea'],
  size: [0.1, 0.16],
  fall: [0.35, 0.62],
  sway: 0.45,
  day: 1,
  night: 0.35,
});

// Daytime paper butterflies near the bougainvillea balconies
life.flyers({
  count: 5,
  colors: ['#fff5df', PALETTE.bougPale, PALETTE.lanternGold],
  size: 0.16,
  roam: 1.35,
  height: [0.85, 1.65],
  anchors: [
    [-2.6, -4.6],
    [3.6, -4.5],
    [0.6, -4.2],
  ],
  day: 1,
  night: 0,
});

// Soft glowing evening lantern-motes at dusk/night only (`day: 0`), kept inside the sharp focal band
life.motes({
  count: 20,
  colors: [PALETTE.amberCore, PALETTE.lanternGold, '#ffd584'],
  size: [0.028, 0.044],
  speed: [0.12, 0.28],
  height: [0.45, 1.2],
  rise: 0.04,
  glow: 1.18,
  day: 0,
  night: 1,
});

life.critter(catHandle.group, { behaviour: 'perch' });

const sampanBaseY = sampanHandle.group.position.y;
H.onStep((time, dt) => {
  life.update(dt, H.target);
  // Calm moored river bobbing on the empty wooden sampan
  sampanHandle.group.position.y = sampanBaseY + Math.sin(time * 1.45) * 0.045;
  sampanHandle.group.rotation.z = Math.sin(time * 1.1 + 0.6) * 0.022;
});
H.onRestart(() => {
  life.reset(H.target);
  sampanHandle.group.position.y = sampanBaseY;
  sampanHandle.group.rotation.z = 0;
});

// ---- 8. Smooth `glide` Camera Controller (`?cam=glide&dur=<seconds>`, C7):
//         Glides parallel to the shophouse facades along the riverfront street (`x: -2.1 -> +2.1`)
//         with a ~12.5% push-in (`1.06 -> 0.928`), keeping the yellow-ochre shophouses and overhead
//         lantern garlands framed inside the middle 9:16 band from 0% through 100%!
if (IS_GLIDE) {
  const baseTarget = [H.target.x, H.target.y, H.target.z];
  const baseDist = H.view.dist;

  const evalGlide = (filmT) => {
    const u = smootherstep(0, GLIDE_DUR, filmT);
    const tgt = [
      baseTarget[0] - 2.1 + 4.2 * u,
      baseTarget[1] + 0.1 * u,
      baseTarget[2] + 0.14 - 0.34 * u,
    ];
    const azim = -0.055 + 0.11 * u;
    const pitchDeg = 42.8 - 1.2 * u;
    const dist = baseDist * (1.06 - 0.132 * u); // 12.45% smooth push-in
    const pos = polarCameraPos({
      target: tgt,
      azim,
      pitchDeg,
      dist,
      time: GLIDE_FROM + filmT,
      drift: 0.04,
    });
    return { tgt, azim, pitchDeg, dist, pos };
  };

  const continuity = checkContinuity(evalGlide, {
    duration: GLIDE_DUR,
    fps: 30,
  });
  if (!continuity.ok) {
    console.warn('lantern_street glide continuity warning:', continuity.issues);
  }

  H.setCameraController((time, _dt, ctx) => {
    const filmT = Math.max(0, Math.min(GLIDE_DUR, time - GLIDE_FROM));
    const u = smootherstep(0, GLIDE_DUR, filmT);
    const c = evalGlide(filmT);
    ctx.target.set(c.tgt[0], c.tgt[1], c.tgt[2]);
    ctx.camera.position.set(c.pos[0], c.pos[1], c.pos[2]);
    ctx.camera.lookAt(ctx.target);
    ctx.setFocus(-2.0 + 4.0 * u, 2.65, -3.95);
    if (ctx.target.distanceTo(ctx.shadowAt) > 1.0) {
      ctx.shadowAt.copy(ctx.target);
      ctx.fitShadow(ctx.lights, ctx.shadowAt);
    }
  });
}

H.start();
