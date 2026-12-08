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
  buildSilverMoonStandee,
  buildVineArchGateway,
  makeSilverBlossomTree,
  makeNightCypress,
  buildRoundLeafBushStack,
  makeWhitePaperFlowers,
  makeLilacBlossoms,
  makeStoneLantern,
  buildStoneBench,
  buildGardenBasinPlinth,
  makeGardenFence,
  buildFernFan,
  makeWatersideIris,
  makeSilverBoulder,
  buildSlateOutcrop,
  buildNightHillSails,
  makeSleepingWhiteCat,
  makeFloatingLotus,
} from './pieces.js';

const Q = new URLSearchParams(location.search);
const IS_GLIDE = Q.get('cam') === 'glide';
const GLIDE_DUR = Math.max(1, Number(Q.get('dur')) || 8);
const GLIDE_FROM = 3.2;

// World-specific moods for a moonlit night garden:
// 'day' is the base bright-moonlight setting ('Trăng sáng');
// 'dusk' is twilight lavender-indigo ('Chạng vạng');
// 'night' is deep midnight indigo with glowing lanterns & fireflies ('Đêm khuya, đom đóm').
const GARDEN_MOODS = {
  dusk: {
    key: '#ffd0c4',
    ki: 3.35,
    dir: [-0.84, 0.48, 0.52],
    fill: '#8e84c9',
    fi: 1.48,
    sky: '#c6b6eb',
    skyG: '#4b4275',
    si: 1.08,
    leak: '#5d4c91',
    glow: 0.95,
    lamp: 4.0,
    post: {
      exposure: 1.08,
      tint: [1.03, 0.985, 1.01],
      saturation: 0.94,
      haze: '#544a80',
      hazeStart: 28,
      hazeEnd: 86,
      hazeAmount: 0.44,
      vignette: 0.1,
      vignetteColor: '#17132e',
      shadowTint: '#221e4a',
      shadowLift: 0.04,
    },
  },
  night: {
    key: '#dfe6fa',
    ki: 1.68,
    dir: [-0.78, 0.9, 0.56],
    fill: '#667cc2',
    fi: 0.76,
    sky: '#3b55ad',
    skyG: '#1b223d',
    si: 0.8,
    leak: '#233680',
    wrap: 0.4,
    glow: 1.45,
    lamp: 5.6,
    post: {
      exposure: 0.95,
      tint: [1.02, 0.995, 0.99],
      saturation: 0.94,
      haze: '#101b42',
      hazeStart: 16,
      hazeEnd: 60,
      hazeAmount: 0.78,
      vignette: 0.13,
      vignetteColor: '#080c20',
      shadowTint: '#121c45',
      shadowLift: 0.036,
    },
  },
};

// Curving S-shaped stepping-stone path running from lower-right through the vine arch toward the upper garden
const pathX = (z) =>
  0.8 +
  z * 0.28 +
  Math.sin((z + 5.5) * 0.19) * 2.6 +
  Math.sin(z * 0.33 + 1.1) * 1.15;

// Center of the composition: the vine-draped stone arch & moon-reflecting pond sit in the middle band of 9:16
const ARCH_POS = [pathX(-5.6), -5.6];
const MOON_POS = [ARCH_POS[0] - 1.5, -13.2];
const POND = { x: ARCH_POS[0] - 4.2, z: -0.9, rx: 4.5, rz: 2.85 };

const H = createHarness({
  stock: PALETTE.stock,
  ground: PALETTE.ground,
  bounds: { x0: -58, x1: 58, z0: -60, z1: 36 },
  view: {
    yaw: 0,
    pitch: 45,
    dist: 60,
    fov: 26,
    closer: 1.28,
    subjectY: 0.16,
    target: [0.2, 2.2, -5.4],
  },
  subject: [ARCH_POS[0] - 0.5, 2.4, ARCH_POS[1]],
  focus: [ARCH_POS[0] - 0.5, 2.4, ARCH_POS[1] + 1.0],
  roam: IS_GLIDE,
  crossTurn: IS_GLIDE ? 34 : 24,
  camBox: { x0: -4.5, x1: 4.5, z0: -8.5, z1: -2.5 },
  moods: GARDEN_MOODS,
  light: {
    keyDir: [-0.78, 0.92, 0.56],
    key: '#fff3e8',
    keyIntensity: 2.95,
    fill: '#b4c0df',
    fillIntensity: 0.9,
    sky: '#d2dcf5',
    ground: '#2d3b60',
    skyIntensity: 0.52,
    leak: '#2c4378',
    distance: 115,
    shadowExtent: 52,
  },
  lens: {
    haze: '#22335c',
    hazeStart: 30,
    hazeEnd: 88,
    hazeAmount: 0.46,
    exposure: 0.88,
    contrast: 1.18,
    tint: [1.05, 1.0, 0.96],
    saturation: 0.95,
    greenDesat: 0.08,
    aoTint: '#17244a',
    edgeLineColor: '#7d8db0',
    shadowTint: '#142044',
    shadowLift: 0.022,
    vignette: 0.25,
    vignetteColor: '#090f24',
  },
});

const { flags } = H;

const inPond = (x, z, k = 1) =>
  ((x - POND.x) / (POND.rx * k)) ** 2 + ((z - POND.z) / (POND.rz * k)) ** 2 < 1;

const pondOutline = (k = 1, n = 42) =>
  Array.from({ length: n }, (_, i) => {
    const a = (i / n) * Math.PI * 2;
    const w = 1 + 0.07 * Math.sin(a * 3 + 0.8) + 0.045 * Math.sin(a * 5 + 2.1);
    return [
      POND.x + Math.cos(a) * POND.rx * k * w,
      POND.z + Math.sin(a) * POND.rz * k * w,
    ];
  });

// ---- 1. Printed ground: moonlit indigo moss washes, mint flowerbed patches, stepping-stone path & moon-reflecting pond
H.printGround(({ g, ppu, X, Z, rnd, washes, torn, band, ribbon, drifts, water }) => {
  washes([
    PALETTE.washMid,
    PALETTE.washMid,
    PALETTE.washCool,
    PALETTE.washDeep,
    PALETTE.washLilac,
  ]);

  // Soft torn-paper garden moss & flowerbed islands around the arch and pond
  for (const [bx, bz, rx, rz, ang] of [
    [ARCH_POS[0] + 5.6, -6.4, 5.4, 3.6, 0.25],
    [ARCH_POS[0] - 6.8, -8.2, 5.0, 3.3, -0.3],
    [ARCH_POS[0] + 4.8, 1.8, 4.6, 3.0, -0.18],
  ]) {
    const bedPts = Array.from({ length: 24 }, (_, i) => {
      const a = (i / 24) * Math.PI * 2;
      const ux = Math.cos(a) * rx;
      const uz = Math.sin(a) * rz;
      return [
        bx + ux * Math.cos(ang) - uz * Math.sin(ang),
        bz + ux * Math.sin(ang) + uz * Math.cos(ang),
      ];
    });
    torn(bedPts, P2.rgba(PALETTE.bedMoss, 0.72), 'rgba(205,220,245,0.28)');
  }

  // Winding gravel & silver stepping-stone path ("lối đá nhỏ")
  torn(
    band(pathX, (z) => 1.2 + Math.sin(z * 0.45) * 0.14),
    PALETTE.pathBed,
    'rgba(220,230,248,0.42)'
  );
  ribbon(pathX, 0.62, P2.rgba(PALETTE.pathLight, 0.32), undefined, undefined, 0.16);

  // Individual hand-cut rounded silver stepping stones laid along the path
  for (let z = H.bounds.z0 + 3; z <= H.bounds.z1 - 3; z += 1.35) {
    const sx = pathX(z) + (rnd() - 0.5) * 0.52;
    const sz = z + (rnd() - 0.5) * 0.22;
    if (inPond(sx, sz, 1.12)) continue;
    const rx = (0.46 + rnd() * 0.2) * ppu;
    const rz = (0.31 + rnd() * 0.13) * ppu;
    const rot = (rnd() - 0.5) * 0.7;
    g.fillStyle = P2.rgba(PALETTE.ink, 0.34);
    g.beginPath();
    g.ellipse(X(sx) + 1.6, Z(sz) + 1.8, rx, rz, rot, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = rnd() < 0.5 ? PALETTE.stoneLight : PALETTE.pathLight;
    g.beginPath();
    g.ellipse(X(sx), Z(sz), rx, rz, rot, 0, Math.PI * 2);
    g.fill();
    g.strokeStyle = P2.rgba(PALETTE.moonSilver, 0.65);
    g.lineWidth = 0.05 * ppu;
    g.stroke();
  }

  // The garden pond reflecting the silver moon ("hồ nước in bóng trăng")
  water(pondOutline(1.0), {
    colors: [PALETTE.pondWater, PALETTE.pondDeep],
    rim: PALETTE.pondRim,
    edge: 'torn',
    markColor: P2.rgba(PALETTE.pondRipple, 0.72),
    flow: 0.15,
    density: 0.9,
  });

  // Printed paper reflection of the large silver moon shimmering in the pond center
  const mx = POND.x - 0.35;
  const mz = POND.z - 0.15;
  g.fillStyle = P2.rgba(PALETTE.moonGlow, 0.34);
  g.beginPath();
  g.ellipse(X(mx), Z(mz), 1.32 * ppu, 0.88 * ppu, -0.08, 0, Math.PI * 2);
  g.fill();
  g.fillStyle = P2.rgba(PALETTE.moonSilver, 0.84);
  g.beginPath();
  g.ellipse(X(mx), Z(mz), 0.92 * ppu, 0.62 * ppu, -0.08, 0, Math.PI * 2);
  g.fill();
  // Dark water ripple cuts across the lower edge of the moon reflection so it reads as water paper print
  g.fillStyle = PALETTE.pondDeep;
  for (const [dy, hw] of [
    [0.24, 0.86],
    [0.44, 0.68],
    [-0.32, 0.58],
  ]) {
    g.beginPath();
    g.ellipse(
      X(mx + dy * 0.3),
      Z(mz + dy),
      hw * ppu,
      0.075 * ppu,
      0,
      0,
      Math.PI * 2
    );
    g.fill();
  }

  // Printed mint lily pads around the pond edge
  for (let k = 0; k < 8; k++) {
    const a = 0.4 + (k / 8) * Math.PI * 1.85;
    const rad = 0.58 + (k % 3) * 0.11;
    const lx = POND.x + Math.cos(a) * POND.rx * rad;
    const lz = POND.z + Math.sin(a) * POND.rz * rad;
    const rr = (0.3 + rnd() * 0.15) * ppu;
    g.fillStyle = PALETTE.mintMid;
    g.beginPath();
    g.moveTo(X(lx), Z(lz));
    g.arc(X(lx), Z(lz), rr, a, a + 5.55);
    g.closePath();
    g.fill();
    if (k % 3 === 0) {
      g.fillStyle = PALETTE.petalWhite;
      g.beginPath();
      g.arc(X(lx) + rr * 0.25, Z(lz) - rr * 0.18, rr * 0.28, 0, Math.PI * 2);
      g.fill();
    }
  }

  // Clustered drifts of tiny fallen white petals and silver-mint grass ticks across the garden moss
  drifts(
    (px, py) => {
      if (rnd() < 0.68) {
        g.strokeStyle = P2.rgba(
          rnd() < 0.5 ? PALETTE.mintMid : PALETTE.mintLight,
          0.62
        );
        g.lineWidth = 1.4;
        g.beginPath();
        g.moveTo(px, py);
        g.lineTo(px + (rnd() - 0.5) * 3, py - 4 - rnd() * 4);
        g.stroke();
      } else {
        g.fillStyle =
          rnd() < 0.65
            ? P2.rgba(PALETTE.petalWhite, 0.82)
            : P2.rgba(PALETTE.lilacPale, 0.78);
        g.beginPath();
        g.ellipse(px, py, 2.3, 1.5, rnd() * 3, 0, Math.PI * 2);
        g.fill();
      }
    },
    { n: 7500, inside: 0.48, outside: 0.006, threshold: 0.67 }
  );
});

const LIFE = {
  flowerAnchors: [],
  waterAnchors: [
    [POND.x, POND.z],
    [POND.x - 1.8, POND.z + 0.7],
    [POND.x + 1.7, POND.z - 0.6],
  ],
  floaters: [],
  perchers: [],
};

// ---- 2. Build test card (?test) or full Silver Night Garden world
if (flags.TEST) {
  const rnd = P2.rng(17);
  buildVineArchGateway(H, { x: 2.5, z: -6.5, yaw: -0.15 });
  buildRoundLeafBushStack(H, rnd, -2.5, -4.5, {});
  H.popup(...makeWhitePaperFlowers(rnd), { x: 6.2, z: -4.2 });
  const lan = H.popup(...makeStoneLantern(rnd), {
    x: -0.4,
    z: -2.8,
    cross: 'half',
    scale: 1.15,
  });
  H.glowing(lan.group);
  H.lamp(-0.4, 2.4, -2.5, 0.8, 10);
} else {
  buildSilverNightGarden();
}

function buildSilverNightGarden() {
  const rnd = P2.rng(307);
  const keepOut = [];
  const mark = (x, z, r) => keepOut.push([x, z, r]);
  const pathDist = (x, z) => {
    let best = 1e9;
    for (let s = -4.5; s <= 4.5; s += 0.3) {
      best = Math.min(best, Math.hypot(x - pathX(z + s), s));
    }
    return best;
  };
  const free = (x, z, m = 0) =>
    !inPond(x, z, 1.12 + m * 0.18) &&
    pathDist(x, z) > 1.55 + m &&
    keepOut.every(([kx, kz, kr]) => Math.hypot(x - kx, z - kz) > kr + m);

  // A. Central landmarks in the 9:16 middle band:
  // 1) Large pop-up silver moon rising behind the arch
  buildSilverMoonStandee(H, { x: MOON_POS[0], z: MOON_POS[1], scale: 1.06 });
  mark(MOON_POS[0], MOON_POS[1], 4.6);
  H.spots.moon = [MOON_POS[0], MOON_POS[1]];

  // 2) Vine-draped stone arch straddling the stepping-stone path
  const pathSlope = pathX(ARCH_POS[1] + 0.5) - pathX(ARCH_POS[1] - 0.5);
  const archYaw = Math.atan2(pathSlope, 1) * 0.55;
  buildVineArchGateway(H, { x: ARCH_POS[0], z: ARCH_POS[1], yaw: archYaw });
  mark(ARCH_POS[0], ARCH_POS[1], 4.2);
  H.spots.arch = [ARCH_POS[0], ARCH_POS[1]];

  // 3) Pond dressing: slate outcrop on the far bank, waterside moon-irises, and floating lotus blossoms
  mark(POND.x, POND.z, Math.max(POND.rx, POND.rz) * 1.06);
  buildSlateOutcrop(H, rnd, POND.x - POND.rx - 1.3, POND.z - 1.4, {
    n: 3,
    scale: 1.0,
  });
  mark(POND.x - POND.rx - 1.3, POND.z - 1.4, 2.5);

  for (const [ang, rad] of [
    [2.15, 1.03],
    [2.78, 1.05],
    [3.65, 1.02],
    [5.15, 1.04],
    [0.72, 1.05],
  ]) {
    const ix = POND.x + Math.cos(ang) * POND.rx * rad;
    const iz = POND.z + Math.sin(ang) * POND.rz * rad;
    if (
      pathDist(ix, iz) > 1.55 &&
      Math.hypot(ix - ARCH_POS[0], iz - ARCH_POS[1]) > 4.3
    ) {
      H.popup(...makeWatersideIris(rnd), { x: ix, z: iz, sway: 0.65 });
      LIFE.flowerAnchors.push([ix, iz]);
    }
  }
  for (const [dx, dz, sc] of [
    [-1.4, 0.55, 1.0],
    [1.35, -0.45, 0.88],
  ]) {
    const lotus = H.popup(...makeFloatingLotus(), {
      x: POND.x + dx,
      z: POND.z + dz,
      scale: sc,
    });
    LIFE.floaters.push([lotus, 0.32]);
  }

  // 4) Carved stone bench, octagonal water basin plinth, stone lanterns & peaceful white garden cat
  const benchX = pathX(-2.2) + 4.3;
  const benchZ = -2.2;
  buildStoneBench(H, benchX, benchZ, { yaw: -0.32, seed: 613 });
  mark(benchX, benchZ, 2.4);

  const cat = H.popup(...makeSleepingWhiteCat(), {
    x: benchX - 1.55,
    z: benchZ + 1.15,
    scale: 1.12,
  });
  LIFE.perchers.push(cat);
  mark(benchX - 1.55, benchZ + 1.15, 1.1);

  const basinX = ARCH_POS[0] + 5.7;
  const basinZ = -7.6;
  buildGardenBasinPlinth(H, basinX, basinZ, { seed: 647 });
  mark(basinX, basinZ, 1.9);

  // Low stone lanterns along the path & pond bank (warm practical pools at dusk & night)
  for (const [lx, lz, sc] of [
    [ARCH_POS[0] + 3.9, ARCH_POS[1] + 0.9, 1.08],
    [POND.x + POND.rx * 0.86, POND.z + 1.75, 1.02],
    [pathX(-10.2) - 2.3, -10.2, 0.98],
    [pathX(2.6) + 2.5, 2.6, 1.04],
  ]) {
    const lan = H.popup(...makeStoneLantern(rnd), {
      x: lx,
      z: lz,
      cross: 'half',
      scale: sc,
    });
    H.glowing(lan.group);
    H.lamp(lx, 2.3 * sc, lz + 0.25, 0.72, 10);
    mark(lx, lz, 1.25);
  }

  // Ornamental garden fences framing the garden wings on either side of the arch
  for (const [fx, fz, fyaw] of [
    [ARCH_POS[0] - 6.3, ARCH_POS[1] - 0.5, 0.24],
    [ARCH_POS[0] + 6.5, ARCH_POS[1] - 0.9, -0.28],
    [pathX(3.8) - 4.8, 3.8, 0.35],
    [pathX(-13.5) + 5.8, -13.5, -0.22],
  ]) {
    if (free(fx, fz, 0.5)) {
      H.popup(...makeGardenFence(rnd), { x: fx, z: fz, yaw: fyaw });
      mark(fx, fz, 2.1);
    }
  }

  // 5) Far & mid-ground nested night-hill / hedge sails (keeping a clear sight corridor to the silver moon!)
  for (const [hx, hz, hw, hh, hn] of [
    [-13.5, -24.5, 13.0, 7.2, 3],
    [13.0, -23.5, 13.0, 7.0, 3],
    [-19.5, -13.5, 10.2, 5.4, 3],
    [18.5, -12.5, 10.2, 5.4, 3],
    [0.5, -31.0, 15.0, 6.6, 3],
  ]) {
    buildNightHillSails(H, rnd, hx, hz, { w: hw, h: hh, n: hn, res: 0.75 });
    mark(hx, hz, hw * 0.36);
  }

  // Hand-composed botanical clusters around the arch, pond and bench ("hoa giấy trắng", "bụi lá tròn")
  const handClusters = [
    [ARCH_POS[0] + 4.4, ARCH_POS[1] - 2.3, ['bush', 'whiteFlowers', 'lilac', 'fern']],
    [ARCH_POS[0] - 5.4, ARCH_POS[1] - 3.4, ['bush', 'whiteFlowers', 'boulder', 'fern']],
    [POND.x - 3.4, POND.z + 2.9, ['bush', 'whiteFlowers', 'lilac']],
    [benchX + 1.9, benchZ - 1.5, ['whiteFlowers', 'lilac', 'fern']],
    [basinX + 1.6, basinZ + 1.4, ['whiteFlowers', 'bush', 'boulder']],
  ];

  // Shared stamped prints for fast build & low Chrome texture memory (< 2.5 GB on 8 GB Iris Xe)
  const treeVariants = Array.from({ length: 5 }, (_, i) => {
    const vr = P2.rng(701 + i * 17);
    const [pts, paint] = makeSilverBlossomTree(vr);
    return { pts, mat: H.printed(pts, paint, { res: 0.85, cross: true }) };
  });
  const cypressVariants = Array.from({ length: 4 }, (_, i) => {
    const vr = P2.rng(801 + i * 19);
    const [pts, paint] = makeNightCypress(vr);
    return { pts, mat: H.printed(pts, paint, { res: 0.85, cross: true }) };
  });
  const whiteFlowerVariants = Array.from({ length: 5 }, (_, i) => {
    const vr = P2.rng(901 + i * 23);
    const [pts, paint] = makeWhitePaperFlowers(vr);
    return { pts, mat: H.printed(pts, paint, { res: 0.9 }) };
  });
  const lilacVariants = Array.from({ length: 4 }, (_, i) => {
    const vr = P2.rng(961 + i * 29);
    const [pts, paint] = makeLilacBlossoms(vr);
    return { pts, mat: H.printed(pts, paint, { res: 0.9 }) };
  });
  const boulderVariants = Array.from({ length: 4 }, (_, i) => {
    const vr = P2.rng(1021 + i * 31);
    const [pts, paint] = makeSilverBoulder(vr);
    return { pts, mat: H.printed(pts, paint, { res: 0.85, cross: true }) };
  });

  const placeKind = (kind, cx, cz, sc, cyaw, res = 0.9) => {
    if (kind === 'bush') {
      buildRoundLeafBushStack(H, rnd, cx, cz, {
        yaw: cyaw,
        scale: sc,
        sway: 0.55,
        res,
      });
      return;
    }
    if (kind === 'fern') {
      buildFernFan(H, rnd, cx, cz, { scale: sc, sway: 0.65, res });
      return;
    }
    if (kind === 'whiteFlowers') {
      const v = whiteFlowerVariants[Math.floor(rnd() * whiteFlowerVariants.length)];
      H.popup(v.pts, null, {
        materials: v.mat,
        x: cx,
        z: cz,
        yaw: cyaw,
        scale: sc,
        sway: 0.55,
      });
      LIFE.flowerAnchors.push([cx, cz]);
      return;
    }
    if (kind === 'lilac') {
      const v = lilacVariants[Math.floor(rnd() * lilacVariants.length)];
      H.popup(v.pts, null, {
        materials: v.mat,
        x: cx,
        z: cz,
        yaw: cyaw,
        scale: sc,
        sway: 0.5,
      });
      LIFE.flowerAnchors.push([cx, cz]);
      return;
    }
    if (kind === 'boulder') {
      const v = boulderVariants[Math.floor(rnd() * boulderVariants.length)];
      H.popup(v.pts, null, {
        materials: v.mat,
        x: cx,
        z: cz,
        cross: 'half',
        scale: sc,
        solid: 1.3,
      });
    }
  };

  // Hand-placed flanking silver-blossom trees framing the arch & moon on both sides of the 9:16 middle band
  for (const [tx, tz, sc, isCyp, vIdx] of [
    [ARCH_POS[0] - 8.2, ARCH_POS[1] - 3.6, 0.96, false, 0],
    [ARCH_POS[0] + 8.4, ARCH_POS[1] - 3.2, 0.94, false, 1],
    [ARCH_POS[0] - 9.4, ARCH_POS[1] - 9.8, 1.02, true, 0],
    [ARCH_POS[0] + 9.2, ARCH_POS[1] - 9.4, 1.0, true, 1],
  ]) {
    if (free(tx, tz, 0.8)) {
      if (isCyp) {
        const v = cypressVariants[vIdx % cypressVariants.length];
        H.popup(v.pts, null, {
          materials: v.mat,
          x: tx,
          z: tz,
          cross: true,
          scale: sc,
          sway: 0.45,
          solid: 1.1,
        });
      } else {
        const v = treeVariants[vIdx % treeVariants.length];
        H.popup(v.pts, null, {
          materials: v.mat,
          x: tx,
          z: tz,
          cross: true,
          scale: sc,
          sway: 0.65,
          solid: 1.3,
        });
      }
      mark(tx, tz, 2.6);
    }
  }

  for (const [gx, gz, kinds] of handClusters) {
    clusterLayout(gx, gz, {
      n: kinds.length,
      size: 4.8,
      seed: Math.abs(Math.round(gx * 17 + gz * 11)) + 1,
    }).forEach((c, idx) => {
      if (!free(c.x, c.z, 0.15)) return;
      placeKind(kinds[idx], c.x, c.z, c.scale, c.yaw, 1);
    });
    mark(gx, gz, 2.3);
  }

  // Keep a clear sightline corridor so tall trees never block the silver moon, the arch portal or the lower 30% subtitle area
  const moonSightCorridor = (x, z) =>
    (z > -16.5 && z < 4.5 && Math.abs(x - ARCH_POS[0]) < 5.6) ||
    (z >= 4.5 && Math.abs(x - pathX(z)) < 7.5);

  // 6) Seeded per-cell botanical fill across the visible 9:16 + glide reach
  const cellSeed = (gx, gz, salt) =>
    (Math.imul(Math.round(gx * 10), 73856093) ^
      Math.imul(Math.round(gz * 10), 19349663) ^
      Math.imul(salt, 83492791)) >>>
    0;

  const lush = (x, z) =>
    0.52 +
    0.24 * Math.sin(x * 0.14 + 0.9) * Math.sin(z * 0.15 + 2.1) +
    0.16 * Math.sin(x * 0.22 + z * 0.17 + 4.0);

  const placed = [];
  const nearAny = (x, z, d) =>
    placed.some(([px, pz]) => Math.hypot(x - px, z - pz) < d);

  const DRESS_POOL = [
    'bush',
    'bush',
    'whiteFlowers',
    'whiteFlowers',
    'lilac',
    'fern',
    'fern',
    'boulder',
  ];

  // Fill lush flower/bush clusters in the mid-ground and flanks; keep foreground (z > 6.5) calm for tiktok_karaoke subtitles
  for (let gz = -30; gz <= 9; gz += 5.2) {
    for (let gx = -26; gx <= 26; gx += 5.2) {
      const cr = P2.rng(cellSeed(gx, gz, 11));
      const x = gx + (cr() - 0.5) * 2.4;
      const z = gz + (cr() - 0.5) * 2.4;
      if (!H.inReach(x, z, 0.2)) continue;
      if (!free(x, z, 0.8) || nearAny(x, z, 4.0)) continue;
      if (z > 6.2 && Math.abs(x - pathX(z)) < 6.8) continue; // keep bottom 30% subtitle zone calm
      const L = lush(x, z);
      if (L < 0.36) continue;
      const count = z > 5.0 ? 2 : 3 + Math.floor(cr() * 2);
      const chosen = [];
      for (let k = 0; k < 12 && chosen.length < count; k++) {
        const pick = DRESS_POOL[Math.floor(cr() * DRESS_POOL.length)];
        if (z > 4.5 && pick === 'whiteFlowers') continue; // avoid bright white pops in bottom subtitle margin
        if (!chosen.includes(pick) || pick === 'bush') chosen.push(pick);
      }
      const res = H.inFrame(x, z, 0.15) ? 0.9 : 0.72;
      clusterLayout(x, z, {
        n: chosen.length,
        size: 4.5,
        seed: cellSeed(gx, gz, 19) & 1023,
      }).forEach((c, idx) => {
        if (!free(c.x, c.z, 0.15)) return;
        placeKind(chosen[idx], c.x, c.z, c.scale * 0.94, c.yaw, res);
      });
      placed.push([x, z]);
    }
  }

  // Framing groves of silver-blossom trees & slender night cypresses on the flanks and far garden behind the arch
  for (let gz = -32; gz <= 3; gz += 4.6) {
    for (let gx = -26; gx <= 26; gx += 4.6) {
      const cr = P2.rng(cellSeed(gx, gz, 37));
      const x = gx + (cr() - 0.5) * 2.2;
      const z = gz + (cr() - 0.5) * 2.2;
      if (!H.inReach(x, z, 0.2, 4)) continue;
      if (moonSightCorridor(x, z)) continue;
      if (!free(x, z, 1.35) || nearAny(x, z, 3.8)) continue;
      if (lush(x, z) < 0.44) continue;

      const isCypress = cr() < 0.42;
      const sc = 0.86 + cr() * 0.28;
      if (isCypress) {
        const v = cypressVariants[Math.floor(cr() * cypressVariants.length)];
        H.popup(v.pts, null, {
          materials: v.mat,
          x,
          z,
          cross: true,
          scale: sc,
          sway: 0.45,
          solid: 1.1,
        });
      } else {
        const v = treeVariants[Math.floor(cr() * treeVariants.length)];
        H.popup(v.pts, null, {
          materials: v.mat,
          x,
          z,
          cross: true,
          scale: sc,
          sway: 0.65,
          solid: 1.3,
        });
      }
      placed.push([x, z]);
    }
  }

  // Soft out-of-focus foreground framing leaves at the bottom corners (sells miniature tilt-shift scale while keeping center subtitle band calm)
  for (const sx of [-0.78, 0.78]) {
    const p = H.groundAt(sx, -0.92);
    if (p && free(p.x, p.z, 0.6)) {
      buildRoundLeafBushStack(H, rnd, p.x, p.z, {
        scale: 1.18,
        sway: 0.4,
        res: 0.65,
      });
    }
  }
}

// ---- 3. Living nocturnal world (paper-life.js): fireflies, falling white/lilac petals, pale moths & floating pond lotus
if (!flags.TEST) {
  const life = createLife({
    scene: H.scene,
    camera: H.camera,
    heroHeight: H.heroHeight,
    seed: 53,
    wind: [0.88, 0.42],
  });

  // Gently drifting white & pale-lilac paper petals
  life.fallers({
    count: 64,
    cut: 'petal',
    colors: [PALETTE.petalWhite, PALETTE.petalCream, PALETTE.lilacPale],
    size: [0.13, 0.2],
    fall: [0.55, 0.92],
    sway: 0.62,
    land: 4.6,
    day: 1.0,
    night: 0.85,
  });

  // Warm golden-amber pinpoint fireflies over the moonlit pond & flower clusters ("điểm vàng ấm rất nhỏ")
  const fireflyAnchors = [
    ...LIFE.waterAnchors,
    ...LIFE.flowerAnchors.slice(0, 9),
  ];
  life.flyers({
    count: 34,
    colors: [PALETTE.amberGlow, PALETTE.amberSoft, '#ffc95c'],
    size: 0.088,
    roam: 1.1,
    height: [0.35, 1.4],
    anchors: fireflyAnchors,
    glow: 1.3,
    day: 0.24,
    night: 1.0,
  });

  // Pale silver moths fluttering around the white paper blossoms
  life.flyers({
    count: 7,
    colors: [PALETTE.petalWhite, PALETTE.lilacPale],
    size: 0.19,
    roam: 1.35,
    height: [0.45, 1.2],
    anchors: LIFE.flowerAnchors.slice(0, 7),
    day: 1.0,
    night: 0.55,
  });

  for (const [lotus, roam] of LIFE.floaters) {
    life.critter(lotus.group, { behaviour: 'float', roam, speed: 0.22 });
  }
  for (const cat of LIFE.perchers) {
    life.critter(cat.group, { behaviour: 'perch' });
  }

  life.setNight({ night: 1.0, dusk: 0.65 }[flags.MOOD] ?? 0.25);
  life.reset(H.target);
  H.onStep((t, dt) => life.update(dt, H.target));
  H.onRestart(() => life.reset(H.target));
}

// ---- 4. `glide` camera controller (?cam=glide&dur=8):
// Slow lateral truck + ~12.5% push-in, ease-in-out over `dur` seconds starting at FROM = 3.2 s.
// Keeps both the silver moon and the vine-draped arch centered in the 9:16 middle band, no cuts.
if (IS_GLIDE && !flags.TEST) {
  const baseTarget = [H.target.x, H.target.y, H.target.z];
  const baseDist = H.view.dist;

  const evalGlide = (filmT) => {
    const u = smootherstep(0, GLIDE_DUR, filmT);
    const tgt = [
      baseTarget[0] - 2.3 + 4.4 * u,
      baseTarget[1] + 0.15 * u,
      baseTarget[2] + 0.4 - 0.9 * u,
    ];
    const azim = -0.075 + 0.15 * u;
    const pitchDeg = 45.4 - 1.6 * u;
    const dist = baseDist * (1.03 - 0.13 * u); // 12.6% smooth push-in (1.03 -> 0.90 of baseDist)
    const pos = polarCameraPos({
      target: tgt,
      azim,
      pitchDeg,
      dist,
      time: GLIDE_FROM + filmT,
      drift: 0.05,
    });
    return { tgt, azim, pitchDeg, dist, pos };
  };

  const continuity = checkContinuity(evalGlide, {
    duration: GLIDE_DUR,
    fps: 30,
  });
  if (!continuity.ok) {
    console.warn('silver_night_garden glide continuity warning:', continuity.issues);
  }

  H.setCameraController((time, _dt, ctx) => {
    const filmT = Math.max(0, Math.min(GLIDE_DUR, time - GLIDE_FROM));
    const c = evalGlide(filmT);
    ctx.target.set(c.tgt[0], c.tgt[1], c.tgt[2]);
    ctx.camera.position.set(c.pos[0], c.pos[1], c.pos[2]);
    ctx.camera.lookAt(ctx.target);
    ctx.setFocus(
      ARCH_POS[0] - 0.4 + 0.6 * smootherstep(0, GLIDE_DUR, filmT),
      2.4,
      ARCH_POS[1] + 1.0
    );
    if (ctx.target.distanceTo(ctx.shadowAt) > 1.0) {
      ctx.shadowAt.copy(ctx.target);
      ctx.fitShadow(ctx.lights, ctx.shadowAt);
    }
  });
}

H.start();
