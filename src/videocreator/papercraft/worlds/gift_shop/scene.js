// Written for Video Creator V2 using the papercraft library (MIT, commit 30e9aaf).
import * as P2 from 'papercraft/lib/paperkit-2d.js';
import { clusterLayout } from 'papercraft/lib/paperkit-3d.js';
import {
  smootherstep,
  polarCameraPos,
  checkContinuity,
} from 'papercraft/lib/paper-motion.js';
import { createLife } from 'papercraft/lib/paper-life.js';
import { createHarness } from 'papercraft/templates/popup-3d/harness.js';
import {
  PALETTE,
  buildGiftShopBoutique,
  buildNeighborTownhouse,
  makeCornerStreetLamp,
  makeStreetFairySpan,
  makePottedBoutiqueTree,
  makeGiftParcelTable,
  makeFlowerPotStand,
  buildBoutiqueBench,
  makeBlossomStreetTree,
  buildRoseHedge,
  makeCourtyardFence,
  makeSidewalkBollards,
  makeBlushFlowerTuft,
  makeBoutiqueCat,
  buildTownBackdropSails,
} from './pieces.js';

const Q = new URLSearchParams(location.search);
const IS_GLIDE = Q.get('cam') === 'glide';
const GLIDE_DUR = Math.max(1, Number(Q.get('dur')) || 8);
const GLIDE_FROM = 3.2;

// Moods for "Tiệm quà giấy" (D3):
// glow increases progressively: day (0.35 default) -> golden (0.62) -> dusk (1.15) -> night (1.55).
// At night, the arched showcase window and fairy lights carry the warm focal brightness.
const SHOP_MOODS = {
  golden: {
    key: '#ffc992',
    ki: 3.25,
    dir: [-0.85, 0.5, 0.52],
    fill: '#b9bedb',
    fi: 0.74,
    sky: '#ffe7cb',
    skyG: '#8f8074',
    si: 0.38,
    leak: '#8c4e31',
    glow: 0.58,
    lamp: 0.9,
    post: {
      exposure: 0.83,
      tint: [1.02, 0.99, 0.98],
      saturation: 0.99,
      haze: '#e5c191',
      hazeStart: 32,
      hazeEnd: 92,
      hazeAmount: 0.32,
      vignette: 0.07,
      vignetteColor: '#3a2214',
      shadowTint: '#402515',
    },
  },
  dusk: {
    key: '#ffb48d',
    ki: 2.75,
    dir: [-0.86, 0.44, 0.5],
    fill: '#7265ab',
    fi: 1.08,
    sky: '#a997d1',
    skyG: '#544573',
    si: 0.82,
    leak: '#644585',
    glow: 0.98,
    lamp: 2.5,
    post: {
      exposure: 0.89,
      tint: [1.02, 0.975, 1.0],
      saturation: 0.96,
      haze: '#c18ba0',
      hazeStart: 25,
      hazeEnd: 82,
      hazeAmount: 0.42,
      vignette: 0.14,
      vignetteColor: '#1b1430',
      shadowTint: '#202150',
      shadowLift: 0.026,
    },
  },
  night: {
    key: '#c4d3ff',
    ki: 0.88,
    dir: [-0.78, 0.9, 0.55],
    fill: '#5c75ba',
    fi: 0.38,
    sky: '#31499c',
    skyG: '#181c30',
    si: 0.45,
    leak: '#1d2c75',
    wrap: 0.4,
    glow: 1.38,
    lamp: 3.0,
    post: {
      exposure: 0.77,
      tint: [0.99, 0.985, 1.02],
      saturation: 1.08,
      haze: '#0d173d',
      hazeStart: 20,
      hazeEnd: 60,
      hazeAmount: 0.86,
      vignette: 0.22,
      vignetteColor: '#070b1e',
      shadowTint: '#10183d',
      shadowLift: 0.018,
    },
  },
};

const SHOP_POS = [0.6, -5.8];
const SHOP_YAW = -0.18;

// Quiet curving cobblestone lane curving twice across the 9:16 sheet
const laneX = (z) =>
  1.1 +
  z * 0.22 +
  Math.sin((z + 4.2) * 0.18) * 2.9 +
  Math.sin(z * 0.31 + 0.9) * 1.2;

const H = createHarness({
  stock: PALETTE.stock,
  ground: PALETTE.ground,
  bounds: { x0: -60, x1: 60, z0: -62, z1: 38 },
  view: {
    yaw: 0,
    pitch: 44.5,
    dist: 58,
    fov: 26,
    closer: 1.3,
    subjectY: 0.14,
    target: [0.1, 2.2, -5.2],
  },
  subject: [SHOP_POS[0] - 0.8, 2.5, SHOP_POS[1] + 0.6],
  focus: [SHOP_POS[0] - 0.8, 2.5, SHOP_POS[1] + 1.1],
  roam: IS_GLIDE,
  crossTurn: IS_GLIDE ? 34 : 24,
  camBox: { x0: -5.5, x1: 5.5, z0: -9.5, z1: -1.5 },
  moods: SHOP_MOODS,
  light: {
    keyDir: [-0.8, 0.92, 0.56],
    key: '#ffdcb6',
    keyIntensity: 2.9,
    fill: '#f0dac0',
    fillIntensity: 0.68,
    sky: '#fff1dc',
    ground: '#a89074',
    skyIntensity: 0.36,
    leak: '#8f5226',
    distance: 115,
    shadowExtent: 54,
  },
  lens: {
    haze: '#d8c09c',
    hazeStart: 34,
    hazeEnd: 94,
    hazeAmount: 0.28,
    exposure: 0.77,
    contrast: 1.2,
    tint: [1.03, 0.988, 0.98],
    saturation: 0.97,
    greenDesat: 0.16,
    aoTint: '#522c12',
    shadowTint: '#361c0b',
    vignette: 0.07,
  },
});

const { flags } = H;

// ---- 1. Printed ground: pale cream-stone street, curving cobblestone lane, boutique corner flagstone sidewalk & blush tile apron
H.printGround(({ g, ppu, X, Z, rnd, washes, torn, band, ribbon, drifts }) => {
  washes([
    PALETTE.cobbleLight,
    PALETTE.ground,
    PALETTE.cobbleMid,
    '#e4d8ca',
  ]);

  // Soft sage garden courtyard beds behind/beside the sidewalk
  const gardenLeft = [
    [-26, -24],
    [-6.5, -24],
    [-5.8, -4.5],
    [-10.5, 2.5],
    [-26, 2.5],
  ];
  const gardenRight = [
    [7.2, -24],
    [26, -24],
    [26, 3.5],
    [10.2, 3.5],
    [7.4, -3.5],
  ];
  torn(gardenLeft, '#cbd4c6', 'rgba(250, 244, 232, 0.65)');
  torn(gardenRight, '#cbd4c6', 'rgba(250, 244, 232, 0.65)');

  // Curving cobblestone street running from bottom foreground around the corner plaza to far upper background
  torn(
    band(laneX, (z) => 3.5 + 0.35 * Math.sin(z * 0.2), -58, 36),
    PALETTE.cobbleMid,
    'rgba(252, 246, 236, 0.72)'
  );
  ribbon(laneX, 4.4, PALETTE.cobbleLight, -58, 36, 0.18);

  // Raised-look corner boutique flagstone sidewalk plaza wrapping the shopfront
  const plazaPoly = [
    [-7.8, -11.5],
    [7.8, -11.5],
    [8.4, -1.6],
    [5.2, 0.4],
    [-5.8, 0.2],
    [-8.2, -2.2],
  ];
  torn(plazaPoly, PALETTE.plazaCream, 'rgba(255, 250, 242, 0.85)');

  // Inner blush-and-cream decorative tile apron outside the showcase & arched door
  const apronPoly = [
    [-4.6, -5.2],
    [5.4, -5.2],
    [5.6, -2.1],
    [-4.8, -2.2],
  ];
  torn(apronPoly, PALETTE.apronBlush, 'rgba(255, 249, 240, 0.8)');

  // Subtle hand-printed cobblestone & flagstone pavers in clustered drifts (no harsh grid)
  drifts(
    (px, py) => {
      const w = (0.34 + rnd() * 0.28) * ppu;
      const h = (0.2 + rnd() * 0.16) * ppu;
      g.fillStyle =
        rnd() < 0.5
          ? P2.rgba(PALETTE.cobbleShade, 0.24)
          : P2.rgba('#fff9ef', 0.34);
      g.beginPath();
      g.roundRect(px - w / 2, py - h / 2, w, h, h * 0.35);
      g.fill();
    },
    { n: 4600, inside: 0.55, outside: 0.08, threshold: 0.6 }
  );

  // Fallen blush & cream blossom petals drifted along the sidewalk curb
  drifts(
    (px, py) => {
      const r = (0.07 + rnd() * 0.06) * ppu;
      g.fillStyle =
        rnd() < 0.6
          ? P2.rgba(PALETTE.blushPale, 0.75)
          : P2.rgba(PALETTE.silverLight, 0.72);
      g.beginPath();
      g.ellipse(px, py, r, r * 0.68, rnd() * Math.PI, 0, Math.PI * 2);
      g.fill();
    },
    { n: 2200, inside: 0.48, outside: 0.02, threshold: 0.68 }
  );

  // Subtle flagstone seam dashes on the boutique sidewalk plaza
  g.strokeStyle = P2.rgba(PALETTE.cobbleShade, 0.28);
  g.lineWidth = 0.05 * ppu;
  for (let sx = -6.5; sx <= 6.5; sx += 1.65) {
    g.beginPath();
    g.moveTo(X(sx), Z(-5.1));
    g.lineTo(X(sx + 0.15), Z(-0.6));
    g.stroke();
  }
});

// ---- 2. Landmarks & Street Corner Composition
const LIFE = {
  flowerAnchors: [],
  lampAnchors: [],
  perchers: [],
  signPivot: null,
};

// Primary landmark: the corner Gift Shop boutique (`boxFold`)
const boutiqueNode = buildGiftShopBoutique(H, {
  x: SHOP_POS[0],
  z: SHOP_POS[1],
  seed: 11,
});
LIFE.signPivot = boutiqueNode.userData.signPivot;
H.popup(null, null, {
  node: boutiqueNode,
  x: SHOP_POS[0],
  z: SHOP_POS[1],
  yaw: SHOP_YAW,
  height: 8.9,
  level: true,
});

// Practical warm lamps focused right on the arched showcase window & shop entrance
// so at `night` the arched showcase window is the brightest focal region in the frame (D3)
const cosY = Math.cos(SHOP_YAW);
const sinY = Math.sin(SHOP_YAW);
const shopWorld = (lx, lz) => [
  SHOP_POS[0] + lx * cosY + lz * sinY,
  SHOP_POS[1] - lx * sinY + lz * cosY,
];

const [winWx, winWz] = shopWorld(-1.55, 1.05);
const [doorWx, doorWz] = shopWorld(3.05, 1.05);
H.lamp(winWx, 2.25, winWz, 1.25, 10.5);
H.lamp(doorWx, 2.2, doorWz, 0.55, 8.5);
LIFE.lampAnchors.push([winWx, 2.3, winWz], [doorWx, 2.2, doorWz]);

// Neighboring pastel buildings stepping back on left and right to frame the quiet street corner
const leftHouse = buildNeighborTownhouse(H, {
  x: -8.6,
  z: -10.8,
  w: 5.6,
  d: 4.6,
  h: 5.5,
  seed: 23,
});
H.popup(null, null, {
  node: leftHouse,
  x: -8.6,
  z: -10.8,
  yaw: 0.14,
  height: 7.2,
  level: true,
});

// Right neighboring building stepped forward along the street line (`z = -3.75`) so its front facade
// sits completely clear of the gift shop's cast shadow in every mood (`day`, `golden`, `dusk`, `night`) and `glide` position!
const rightHouse = buildNeighborTownhouse(H, {
  x: 9.9,
  z: -3.75,
  w: 4.8,
  d: 4.2,
  h: 5.0,
  seed: 29,
});
H.popup(null, null, {
  node: rightHouse,
  x: 9.9,
  z: -3.75,
  yaw: -0.08,
  height: 6.75,
  level: true,
});

// Far upper soft-focus town/hill sails so the top 12% of 9:16 is calm and soft-focused
buildTownBackdropSails(H, -9.5, -26.5, { seed: 163, scale: 1.08 });
buildTownBackdropSails(H, 3.5, -28.5, { seed: 181, scale: 1.15 });
buildTownBackdropSails(H, 13.5, -25.5, { seed: 197, scale: 1.0 });

// Overhead street fairy-light garland spanning between the left corner post and the shop corner
const fairySpan = makeStreetFairySpan(37, 4.3);
const fairySpanH = H.popup(fairySpan.pts, fairySpan.paint, {
  x: -6.25,
  z: -5.2,
  yaw: 0.34,
  sway: 0.25,
});
H.glowing(fairySpanH.group);

// Potted boutique topiary trees flanking the showcase window and shop door
const potLeft = makePottedBoutiqueTree(41);
const [plX, plZ] = shopWorld(-4.35, 0.95);
H.popup(potLeft.pts, potLeft.paint, {
  x: plX,
  z: plZ,
  cross: true,
  scale: 0.92,
  sway: 0.3,
});
LIFE.flowerAnchors.push([plX, 2.2, plZ]);

const potMid = makePottedBoutiqueTree(47);
const [pmX, pmZ] = shopWorld(1.28, 0.92);
H.popup(potMid.pts, potMid.paint, {
  x: pmX,
  z: pmZ,
  cross: true,
  scale: 0.88,
  sway: 0.3,
});
LIFE.flowerAnchors.push([pmX, 2.1, pmZ]);

// Stepped flower-pot display rack on the left sidewalk under the hanging moon/star sign
const potRack = makeFlowerPotStand(61);
const [prX, prZ] = shopWorld(-4.65, 2.55);
H.popup(potRack.pts, potRack.paint, {
  x: prX,
  z: prZ,
  yaw: SHOP_YAW + 0.28,
  scale: 0.96,
});
LIFE.flowerAnchors.push([prX, 1.3, prZ]);

// Closed gift-parcel display table on the right sidewalk beside the arched door
const giftTable = makeGiftParcelTable(53);
const [gtX, gtZ] = shopWorld(4.85, 1.85);
H.popup(giftTable.pts, giftTable.paint, {
  x: gtX,
  z: gtZ,
  yaw: SHOP_YAW - 0.22,
  scale: 0.94,
});

// Corner wrought-sage streetlamps (`crossCard` + `H.glowing` + modest `H.lamp` < showcase lamp)
for (const [lx, lz, sc, sd] of [
  [-5.6, -1.5, 1.0, 31],
  [6.3, -1.9, 0.98, 35],
  [-7.2, -13.5, 0.9, 39],
]) {
  const lampPiece = makeCornerStreetLamp(sd);
  const lh = H.popup(lampPiece.pts, lampPiece.paint, {
    x: lx,
    z: lz,
    cross: true,
    scale: sc,
    sway: 0.1,
  });
  H.glowing(lh.group);
  H.lamp(lx, 3.3 * sc, lz, 0.48, 8.5);
  LIFE.lampAnchors.push([lx, 3.2 * sc, lz]);
}

// Boutique sidewalk bench + sleeping cream-and-blush cat
const benchX = -3.35;
const benchZ = -0.95;
const benchNode = buildBoutiqueBench(H, { x: benchX, z: benchZ, seed: 71 });
H.popup(null, null, {
  node: benchNode,
  x: benchX,
  z: benchZ,
  yaw: 0.22,
  height: 1.45,
});

const catPiece = makeBoutiqueCat(149);
const catHandle = H.popup(catPiece.pts, catPiece.paint, {
  x: -1.45,
  z: -1.35,
  yaw: -0.18,
  scale: 0.88,
});
LIFE.perchers.push(catHandle);

// Sidewalk stone bollards along the curved curb
for (const [bx, bz, byaw, bseed] of [
  [-0.1, -0.35, 0.12, 121],
  [3.45, -0.55, -0.18, 125],
]) {
  const bol = makeSidewalkBollards(bseed);
  H.popup(bol.pts, bol.paint, { x: bx, z: bz, yaw: byaw, scale: 0.9 });
}

// Courtyard picket fences & blossoming corner street trees framing the plaza sides
for (const [fx, fz, fyaw, fseed] of [
  [-7.9, -4.4, 0.35, 109],
  [6.9, -3.5, -0.18, 113],
]) {
  const fence = makeCourtyardFence(fseed, 3.1);
  H.popup(fence.pts, fence.paint, { x: fx, z: fz, yaw: fyaw });
}

for (const [tx, tz, tsc, tseed] of [
  [-7.6, -2.6, 1.04, 83],
  [7.4, -8.8, 1.0, 89],
  [-11.2, -14.8, 1.12, 93],
  [11.4, -15.4, 1.08, 99],
  [-3.2, -17.2, 1.02, 103],
  [4.6, -17.6, 1.0, 107],
]) {
  const tree = makeBlossomStreetTree(tseed);
  H.popup(tree.pts, tree.paint, {
    x: tx,
    z: tz,
    cross: true,
    scale: tsc,
    sway: 0.45,
  });
  LIFE.flowerAnchors.push([tx, 3.6 * tsc, tz]);
}

// Clustered sage-and-blush rose hedges and low flower tufts around courtyard corners
const hedgeSpots = [
  [-6.4, -3.5, 1.0, 201],
  [6.8, -4.8, 0.96, 207],
  [-9.4, -7.6, 1.05, 213],
  [9.8, -1.9, 1.02, 219],
  [-5.2, -14.2, 0.95, 223],
  [5.4, -14.6, 0.95, 229],
];
for (const [hx, hz, hsc, hseed] of hedgeSpots) {
  const slots = clusterLayout(hx, hz, { n: 3, size: 2.1, seed: hseed, spread: 0.45 });
  slots.forEach((sl, idx) => {
    if (idx === 0) {
      const hedge = buildRoseHedge(H, {
        x: sl.x,
        z: sl.z,
        w: 2.8 * hsc,
        h: 1.28 * hsc,
        seed: hseed + 1,
      });
      H.popup(null, null, {
        node: hedge,
        x: sl.x,
        z: sl.z,
        yaw: sl.yaw,
        height: 1.3 * hsc,
        sway: 0.25,
      });
    } else {
      const tuft = makeBlushFlowerTuft(hseed + idx * 11);
      H.popup(tuft.pts, tuft.paint, {
        x: sl.x,
        z: sl.z,
        yaw: sl.yaw,
        scale: sl.scale * 0.95,
        sway: 0.3,
      });
    }
  });
}

// Soft heavily-blurred foreground framing hedges near the lower corners (leaving bottom 30% calm for subtitles)
for (const [fgx, fgz, fgw, fgh, fgseed] of [
  [-5.4, 7.6, 3.6, 1.45, 301],
  [6.4, 8.4, 3.8, 1.5, 307],
  [-3.8, 13.5, 4.2, 1.6, 313],
]) {
  const fgHedge = buildRoseHedge(H, {
    x: fgx,
    z: fgz,
    w: fgw,
    h: fgh,
    seed: fgseed,
  });
  H.popup(null, null, {
    node: fgHedge,
    x: fgx,
    z: fgz,
    yaw: 0.08,
    height: fgh,
    res: 0.65,
  });
}

// Gentle pendulum breeze on the hanging moon/star boutique sign
if (LIFE.signPivot) {
  H.onStep((t) => {
    LIFE.signPivot.rotation.z = Math.sin(t * 1.35) * 0.035;
  });
}

// ---- 3. Ambient paper life (`paper-life.js`): drifting blossom petals, butterflies by day, warm motes at dusk/night, perched cat
if (!flags.TEST) {
  const life = createLife({
    scene: H.scene,
    camera: H.camera,
    heroHeight: H.heroHeight,
    seed: 55,
    wind: [0.65, 0.28],
  });

  life.fallers({
    count: 42,
    cut: 'petal',
    colors: [PALETTE.blushPale, PALETTE.silverLight, PALETTE.creamWall],
    size: [0.12, 0.19],
    fall: [0.52, 0.88],
    sway: 0.58,
    land: 4.5,
    day: 1.0,
    night: 0.65,
  });

  life.flyers({
    count: 6,
    colors: [PALETTE.creamWall, PALETTE.blushPale],
    size: 0.19,
    roam: 1.4,
    height: [0.45, 1.35],
    anchors: LIFE.flowerAnchors.slice(0, 6),
    day: 1.0,
    night: 0.25,
  });

  life.flyers({
    count: 18,
    colors: [PALETTE.amberLight, PALETTE.amberWarm],
    size: 0.082,
    roam: 0.95,
    height: [0.4, 1.45],
    anchors: LIFE.lampAnchors,
    glow: 1.25,
    day: 0.0,
    night: 1.0,
  });

  for (const cat of LIFE.perchers) {
    life.critter(cat.group, { behaviour: 'perch' });
  }

  life.setNight({ night: 1.0, dusk: 0.6, golden: 0.15 }[flags.MOOD] ?? 0.0);
  life.reset(H.target);
  H.onStep((_t, dt) => life.update(dt, H.target));
  H.onRestart(() => life.reset(H.target));
}

// ---- 4. `glide` camera controller (?cam=glide&dur=8):
// Slow lateral truck parallel to the boutique facade + ~12.6% push-in, ease-in-out over `dur` seconds from FROM = 3.2 s.
// Keeps both the arched showcase window and the hanging moon/star sign inside the 9:16 middle band, no cuts.
if (IS_GLIDE && !flags.TEST) {
  const baseTarget = [H.target.x, H.target.y, H.target.z];
  const baseDist = H.view.dist;

  const evalGlide = (filmT) => {
    const u = smootherstep(0, GLIDE_DUR, filmT);
    const tgt = [
      baseTarget[0] - 2.1 + 4.1 * u,
      baseTarget[1] + 0.12 * u,
      baseTarget[2] + 0.35 - 0.85 * u,
    ];
    const azim = -0.065 + 0.13 * u;
    const pitchDeg = 44.8 - 1.5 * u;
    const dist = baseDist * (1.03 - 0.13 * u);
    const pos = polarCameraPos({
      target: tgt,
      azim,
      pitchDeg,
      dist,
      time: GLIDE_FROM + filmT,
      drift: 0.045,
    });
    return { tgt, azim, pitchDeg, dist, pos };
  };

  const continuity = checkContinuity(evalGlide, {
    duration: GLIDE_DUR,
    fps: 30,
  });
  if (!continuity.ok) {
    console.warn('gift_shop glide continuity warning:', continuity.issues);
  }

  H.setCameraController((time, _dt, ctx) => {
    const filmT = Math.max(0, Math.min(GLIDE_DUR, time - GLIDE_FROM));
    const u = smootherstep(0, GLIDE_DUR, filmT);
    const c = evalGlide(filmT);
    ctx.target.set(c.tgt[0], c.tgt[1], c.tgt[2]);
    ctx.camera.position.set(c.pos[0], c.pos[1], c.pos[2]);
    ctx.camera.lookAt(ctx.target);
    ctx.setFocus(
      SHOP_POS[0] - 1.1 + 0.9 * u,
      2.45,
      SHOP_POS[1] + 1.0
    );
    if (ctx.target.distanceTo(ctx.shadowAt) > 1.0) {
      ctx.shadowAt.copy(ctx.target);
      ctx.fitShadow(ctx.lights, ctx.shadowAt);
    }
  });
}

H.start();
