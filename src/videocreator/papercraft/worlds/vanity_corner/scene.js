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
  buildWindowRoomWall,
  buildVanityBackWall,
  buildVanityDressingTable,
  buildSideDrawerChest,
  buildCornerBookcase,
  buildVanityStool,
  buildBoudoirBench,
  makePottedRoomPlant,
  makeStackedHatBoxes,
  makeWindowSideTable,
  makeWovenThrowBasket,
  buildSmallPottedFern,
  buildFloorPouf,
  makeSleepingRoomCat,
} from './pieces.js';

const Q = new URLSearchParams(location.search);
const IS_GLIDE = Q.get('cam') === 'glide';
const GLIDE_DUR = Math.max(1, Number(Q.get('dur')) || 8);
const GLIDE_FROM = 3.2;

// Moods for "Góc bàn trang điểm" (D2 & D3):
// - `day`: "Nắng sớm qua cửa sổ" — real directional morning sun streaming through the 4 cut window holes
//   onto the floor & rug; table lamp is nearly off (setGlow(0.06)).
// - `golden`: "Nắng chiều" — lower, warmer golden-hour sun (`dir` y = 0.38) casting a longer warm sunbeam
//   stretching across the woven rug and parquet floor; table lamp stays gentle (`glow: 0.26`).
// - `night`: "Đèn bàn buổi tối" — cool soft evening ambient from above (`ki: 0.44`), ZERO sunbeam on the floor,
//   and the vanity table lamp (`H.glowing` + `H.lamp`) lights up brightly as the cozy focal pool!
const VANITY_MOODS = {
  golden: {
    key: '#ffbe7d',
    ki: 3.4,
    dir: [-0.94, 0.38, -0.26],
    fill: '#b8bbd6',
    fi: 0.5,
    sky: '#ffe2c0',
    skyG: '#7d6959',
    si: 0.3,
    leak: '#8c4b2d',
    glow: 0.26,
    lamp: 0.42,
    post: {
      exposure: 0.8,
      tint: [1.025, 0.99, 0.978],
      saturation: 0.86,
      haze: '#bc9369',
      hazeStart: 28,
      hazeEnd: 84,
      hazeAmount: 0.26,
      vignette: 0.22,
      vignetteColor: '#2a160b',
      shadowTint: '#3b2010',
    },
  },
  night: {
    key: '#b6c7f7',
    ki: 0.72,
    dir: [-0.22, 0.98, 0.46],
    fill: '#5c72b5',
    fi: 0.39,
    sky: '#324a9e',
    skyG: '#191e32',
    si: 0.46,
    leak: '#1d2c75',
    wrap: 0.42,
    glow: 1.5,
    lamp: 4.4,
    post: {
      exposure: 0.81,
      tint: [1.0, 0.985, 1.02],
      saturation: 1.06,
      haze: '#111c48',
      hazeStart: 16,
      hazeEnd: 58,
      hazeAmount: 0.82,
      vignette: 0.18,
      vignetteColor: '#070b1d',
      shadowTint: '#11193f',
      shadowLift: 0.022,
    },
  },
};

// Exact 90-degree open-ceiling room corner ("phòng không có trần", D5):
// Printed hardwood floor runs past every edge of the 9:16 frame, including behind both walls.
const CORNER = [-0.42, -9.85];
const WALL_W = 11.8;
const WALL_H = 7.9;
const YAW_LEFT = 0.82; // +47.0 deg
const YAW_RIGHT = YAW_LEFT - Math.PI / 2; // -43.0 deg (exact 90 deg corner!)

const leftWallPos = [
  CORNER[0] - (WALL_W / 2) * Math.cos(YAW_LEFT),
  CORNER[1] + (WALL_W / 2) * Math.sin(YAW_LEFT),
];
const rightWallPos = [
  CORNER[0] + (WALL_W / 2 + 0.06) * Math.cos(YAW_RIGHT),
  CORNER[1] - (WALL_W / 2 + 0.06) * Math.sin(YAW_RIGHT),
];

// Right wall local->world helper (`u` along wall from corner 0..WALL_W, `d` inward into room along +Z_R)
const rxAxis = [Math.cos(YAW_RIGHT), -Math.sin(YAW_RIGHT)];
const rnAxis = [Math.sin(YAW_RIGHT), Math.cos(YAW_RIGHT)];
const fromCornerRight = (u, d) => [
  CORNER[0] + u * rxAxis[0] + d * rnAxis[0],
  CORNER[1] + u * rxAxis[1] + d * rnAxis[1],
];

// Left wall local->world helper (`u` along wall from corner 0..WALL_W, `d` inward into room along +Z_L)
const lxAxis = [-Math.cos(YAW_LEFT), Math.sin(YAW_LEFT)];
const lnAxis = [Math.sin(YAW_LEFT), Math.cos(YAW_LEFT)];
const fromCornerLeft = (u, d) => [
  CORNER[0] + u * lxAxis[0] + d * lnAxis[0],
  CORNER[1] + u * lxAxis[1] + d * lnAxis[1],
];

const DESK_POS = fromCornerRight(5.75, 2.45);

const H = createHarness({
  stock: PALETTE.stock,
  ground: PALETTE.ground,
  bounds: { x0: -56, x1: 56, z0: -58, z1: 36 },
  view: {
    yaw: 0,
    pitch: 43.2,
    dist: 43.5,
    fov: 26,
    closer: 1.3,
    subjectY: 0.12,
    target: [-0.08, 2.38, -4.65],
  },
  subject: [DESK_POS[0] - 1.15, 2.55, DESK_POS[1] - 0.25],
  focus: [DESK_POS[0] - 0.85, 2.45, DESK_POS[1] + 0.45],
  roam: IS_GLIDE,
  crossTurn: IS_GLIDE ? 34 : 24,
  camBox: { x0: -4.6, x1: 4.6, z0: -8.6, z1: -1.6 },
  moods: VANITY_MOODS,
  light: {
    // Crisp morning sun behind the Left Wall (`keyDir.y = 0.66`) so 4 sharp sunlit window-pane patches
    // project directly across the open rug & parquet floor while lighting the Right Wall and vanity desk!
    keyDir: [-0.88, 0.66, -0.26],
    key: '#ffe0ba',
    keyIntensity: 3.15,
    fill: '#edd5bc',
    fillIntensity: 0.48,
    fillDir: [0.35, 0.55, 1.0],
    sky: '#fff0dc',
    ground: '#967b60',
    skyIntensity: 0.3,
    leak: '#8c4e24',
    softness: 0.09,
    maxPenumbra: 0.45,
    distance: 105,
    shadowExtent: 34,
  },
  lens: {
    haze: '#ba9f82',
    hazeStart: 30,
    hazeEnd: 86,
    hazeAmount: 0.26,
    exposure: 0.78,
    contrast: 1.2,
    tint: [1.025, 0.99, 0.982],
    saturation: 0.94,
    greenDesat: 0.14,
    aoTint: '#4d2811',
    shadowTint: '#33190a',
    vignette: 0.21,
    vignetteColor: '#2c180c',
  },
});

const { flags } = H;

// ---- 1. Printed floor: continuous toasted-oak & walnut parquet floorboards running past EVERY frame edge
//         (including behind both corner walls!) + richly patterned geometric woven corner rug + curved cream runner
H.printGround(({ g, W, H: GH, ppu, X, Z, rnd, washes, torn, band, drifts }) => {
  washes([
    PALETTE.ground,
    PALETTE.woodFloorMid,
    PALETTE.woodFloorDark,
    '#d5bfa6',
  ]);

  // Soft radial perimeter walnut shading around the outer sheet so the sunlit room centre
  // stays brighter than the far blurred corners (`cornerCentre` ~ 0.95..1.10) while planks stay continuous!
  const roomCx = X(0.0);
  const roomCz = Z(-2.5);
  const radGrad = g.createRadialGradient(
    roomCx,
    roomCz,
    5.5 * ppu,
    roomCx,
    roomCz,
    28.0 * ppu
  );
  radGrad.addColorStop(0, 'rgba(255, 246, 232, 0.26)');
  radGrad.addColorStop(0.45, 'rgba(210, 182, 152, 0.0)');
  radGrad.addColorStop(1, 'rgba(92, 58, 35, 0.42)');
  g.fillStyle = radGrad;
  g.fillRect(0, 0, W, GH);

  // Subtle brighter warm-oak interior zone inside the open room so the subject sits in warm light
  // while the continuous floorboards behind & around the room stay richly toned!
  const innerFloorWash = [
    fromCornerRight(-0.4, -0.4),
    fromCornerRight(11.6, -0.4),
    fromCornerRight(11.6, 11.2),
    fromCornerRight(-0.4, 11.2),
  ];
  torn(innerFloorWash, '#ead8c2', 'rgba(248, 238, 224, 0.55)');

  // Diagonal hardwood floorboards aligned with the room's 90-degree corner geometry,
  // drawn across the ENTIRE ground sheet so planks run seamlessly behind both walls and to every edge!
  g.save();
  g.translate(W * 0.5, GH * 0.5);
  g.rotate(-YAW_RIGHT);
  const diagSpan = Math.hypot(W, GH) * 0.75;
  const plankW = 0.88 * ppu;
  const plankLen = 5.8 * ppu;
  let rowIdx = 0;
  for (let py = -diagSpan; py < diagSpan; py += plankW, rowIdx++) {
    g.fillStyle =
      rowIdx % 3 === 0
        ? P2.rgba('#f3e4d0', 0.22)
        : rowIdx % 3 === 1
          ? P2.rgba(PALETTE.oakDark, 0.14)
          : P2.rgba(PALETTE.terracottaMid, 0.09);
    g.fillRect(-diagSpan, py, diagSpan * 2, plankW * 0.92);

    // Rich walnut plank seam line
    g.strokeStyle = P2.rgba(PALETTE.oakDark, 0.34);
    g.lineWidth = 0.048 * ppu;
    g.beginPath();
    g.moveTo(-diagSpan, py);
    g.lineTo(diagSpan, py);
    g.stroke();

    // Staggered cross-joints along each floorboard course
    const stag = ((rowIdx * 2.15) % 5.8) * ppu;
    for (let px = -diagSpan + stag; px < diagSpan; px += plankLen) {
      g.beginPath();
      g.moveTo(px, py);
      g.lineTo(px, py + plankW);
      g.stroke();
    }
  }
  g.restore();

  // Gentle curved woven cotton runner leading from lower-right foreground into the room's center rug
  const runnerX = (z) =>
    1.15 +
    z * 0.15 +
    Math.sin((z + 3.0) * 0.19) * 2.0 +
    Math.sin(z * 0.34 + 0.7) * 0.75;
  torn(
    band(runnerX, () => 1.75, -2.5, 34),
    PALETTE.rugBeige,
    'rgba(250, 243, 233, 0.78)'
  );
  torn(
    band(runnerX, () => 1.05, -2.1, 34),
    PALETTE.rugCream,
    'rgba(255, 250, 243, 0.72)'
  );

  // Main woven geometric area rug aligned in the open room corner in front of the vanity table
  // (Pure geometric borders, arches & medallions — ZERO sunbeam painted on the floor!)
  const rugRect = (u0, u1, d0, d1) => [
    fromCornerRight(u0, d0),
    fromCornerRight(u1, d0),
    fromCornerRight(u1, d1),
    fromCornerRight(u0, d1),
  ];
  torn(rugRect(1.15, 10.1, 1.35, 9.05), PALETTE.rugTerracotta, 'rgba(248, 238, 226, 0.88)');
  torn(rugRect(1.48, 9.76, 1.68, 8.72), PALETTE.rugCream, 'rgba(255, 250, 242, 0.86)');
  torn(rugRect(2.05, 9.2, 2.25, 8.15), PALETTE.rosePale, 'rgba(250, 240, 234, 0.8)');
  torn(rugRect(2.55, 8.7, 2.75, 7.65), PALETTE.rugCream, 'rgba(255, 249, 241, 0.78)');

  // Concentric woven geometric oval medallion in the rug center
  const makeRugOval = (ru, rd) => {
    const pts = [];
    for (let i = 0; i < 32; i++) {
      const a = (i / 32) * Math.PI * 2;
      pts.push(fromCornerRight(5.62 + Math.cos(a) * ru, 5.2 + Math.sin(a) * rd));
    }
    return pts;
  };
  torn(makeRugOval(2.05, 1.55), PALETTE.rugRose, 'rgba(252, 242, 236, 0.8)');
  torn(makeRugOval(1.25, 0.92), PALETTE.rugCream, 'rgba(255, 249, 242, 0.82)');
  torn(makeRugOval(0.55, 0.42), PALETTE.rugTerracotta, 'rgba(246, 232, 220, 0.78)');

  // Tactile wood-grain & woven-fibre stipple drifts across the sheet for genuine paper tooth
  drifts(
    (px, py) => {
      const len = (0.28 + rnd() * 0.44) * ppu;
      g.strokeStyle =
        rnd() < 0.55
          ? P2.rgba(PALETTE.oakDark, 0.24)
          : P2.rgba('#fff6ea', 0.22);
      g.lineWidth = 0.045 * ppu;
      g.beginPath();
      g.moveTo(px - len * 0.5, py - len * 0.28);
      g.lineTo(px + len * 0.5, py + len * 0.28);
      g.stroke();
    },
    { n: 4600, inside: 0.55, outside: 0.14, threshold: 0.56 }
  );
});

// ---- 2. Two Corner Walls + Interior Furniture & Props
const LIFE = {
  sunAnchors: [],
  lampAnchors: [],
  perchers: [],
};

// Left Wall (with 4 cut window holes + sheer paper curtains)
const leftWallNode = buildWindowRoomWall(H, {
  x: leftWallPos[0],
  z: leftWallPos[1],
  w: WALL_W,
  h: WALL_H,
  seed: 11,
});
H.popup(null, null, {
  node: leftWallNode,
  x: leftWallPos[0],
  z: leftWallPos[1],
  yaw: YAW_LEFT,
  height: WALL_H,
  level: true,
  order: 0.4,
});

// Exterior window flower box standing JUST outside the Left Wall below the cut window sill (`y <= 1.55 < winY0 = 2.15`)
for (const uOff of [3.7, 5.35, 7.0]) {
  const [outX, outZ] = fromCornerLeft(uOff, -0.82);
  const extFern = buildSmallPottedFern(H, {
    x: outX,
    z: outZ,
    scale: 1.0,
    seed: 210 + Math.round(uOff * 7),
  });
  H.popup(null, null, {
    node: extFern,
    x: outX,
    z: outZ,
    yaw: YAW_LEFT,
    height: 1.3,
  });
}

// Right Wall (with 3 abstract geometric framed art prints + floating walnut shelf)
const rightWallNode = buildVanityBackWall(H, {
  x: rightWallPos[0],
  z: rightWallPos[1],
  w: WALL_W,
  h: WALL_H,
  seed: 31,
});
H.popup(null, null, {
  node: rightWallNode,
  x: rightWallPos[0],
  z: rightWallPos[1],
  yaw: YAW_RIGHT,
  height: WALL_H,
  level: true,
  order: 0.45,
});

// Tall Flat-Topped Walnut Bookcase positioned on the front-left of the Left Wall (past the window & curtains!)
const bookcasePos = fromCornerLeft(9.55, 1.35);
const bookcaseNode = buildCornerBookcase(H, {
  x: bookcasePos[0],
  z: bookcasePos[1],
  seed: 61,
});
H.popup(null, null, {
  node: bookcaseNode,
  x: bookcasePos[0],
  z: bookcasePos[1],
  yaw: YAW_LEFT,
  height: 4.35,
  level: true,
  order: 1.8,
});

// Main Vanity Dressing Table against the Right Wall (`platform` carrying round mirror, EMPTY jewelry tray, flower vase & table lamp)
const vanityNode = buildVanityDressingTable(H, {
  x: DESK_POS[0],
  z: DESK_POS[1],
  seed: 41,
});
const deskYaw = YAW_RIGHT + 0.12;
H.popup(null, null, {
  node: vanityNode,
  x: DESK_POS[0],
  z: DESK_POS[1],
  yaw: deskYaw,
  height: 5.4,
  level: true,
  order: 1.5,
});

// Matching Flat-Topped 3-Drawer Side Chest to the right of the Vanity Table (`platform` parallel fold)
const chestPos = fromCornerRight(9.75, 1.65);
const chestNode = buildSideDrawerChest(H, {
  x: chestPos[0],
  z: chestPos[1],
  seed: 53,
});
H.popup(null, null, {
  node: chestNode,
  x: chestPos[0],
  z: chestPos[1],
  yaw: YAW_RIGHT,
  height: 2.42,
  level: true,
  order: 1.65,
});

// Practical `H.lamp` positioned right at the pleated table lampshade on the right end of the vanity desk!
const lampWorldX =
  DESK_POS[0] + 1.68 * Math.cos(deskYaw) + (-1.12) * Math.sin(deskYaw);
const lampWorldZ =
  DESK_POS[1] - 1.68 * Math.sin(deskYaw) + (-1.12) * Math.cos(deskYaw);
H.lamp(lampWorldX, 3.85, lampWorldZ, 1.4, 14.0);
H.lamp(DESK_POS[0], 3.2, DESK_POS[1] + 0.65, 0.55, 11.0);
LIFE.lampAnchors.push(
  [lampWorldX, 3.4, lampWorldZ],
  [DESK_POS[0], 2.9, DESK_POS[1]]
);

// Tufted Dusty-Rose & Walnut Vanity Stool tucked in front of the vanity table (leaving the rug sunbeam zone open!)
const stoolPos = fromCornerRight(6.05, 4.45);
const stoolNode = buildVanityStool(H, {
  x: stoolPos[0],
  z: stoolPos[1],
  seed: 67,
});
H.popup(null, null, {
  node: stoolNode,
  x: stoolPos[0],
  z: stoolPos[1],
  yaw: deskYaw - 0.16,
  height: 1.28,
  level: true,
  order: 2.8,
});

// Upholstered Terracotta Lounge Bench angled cozily on the left side of the room beside the bookcase
const benchPos = fromCornerLeft(8.55, 3.45);
const benchNode = buildBoudoirBench(H, {
  x: benchPos[0],
  z: benchPos[1],
  seed: 73,
});
H.popup(null, null, {
  node: benchNode,
  x: benchPos[0],
  z: benchPos[1],
  yaw: YAW_LEFT - 0.22,
  height: 1.22,
  level: true,
  order: 2.2,
});

// Large Potted Indoor Fiddle-Leaf Plants (`chậu cây`) framing the corner & outer wall ends
for (const [pu, pd, side, psc, psd] of [
  [1.75, 1.75, 'right', 1.0, 79],
  [11.05, 2.25, 'left', 0.94, 85],
  [11.15, 2.55, 'right', 0.92, 89],
]) {
  const [px, pz] =
    side === 'left' ? fromCornerLeft(pu, pd) : fromCornerRight(pu, pd);
  const plant = makePottedRoomPlant(psd);
  H.popup(plant.pts, plant.paint, {
    x: px,
    z: pz,
    cross: true,
    scale: psc,
    sway: 0.18,
  });
}

// Small Round Tea & Blank-Book Side Table tucked in the cozy corner beside the window & corner plant
const teaTablePos = fromCornerLeft(2.35, 2.85);
const teaTable = makeWindowSideTable(103);
H.popup(teaTable.pts, teaTable.paint, {
  x: teaTablePos[0],
  z: teaTablePos[1],
  yaw: YAW_LEFT - 0.35,
  scale: 0.96,
});

// Sunbeam dust-mote anchors hovered directly in the path of the 4 window sunbeams!
const sunPatchA = fromCornerLeft(4.8, 3.2);
const sunPatchB = fromCornerLeft(6.1, 4.6);
LIFE.sunAnchors.push(
  [sunPatchA[0], 1.65, sunPatchA[1]],
  [sunPatchB[0], 1.35, sunPatchB[1]]
);

// Stack of Closed Ribbon-Tied Hat/Gift Boxes & Woven Throw Basket grouped naturally near the furniture (leaving front rug clean!)
const hatBoxesPos = fromCornerRight(8.65, 2.75);
const hatBoxes = makeStackedHatBoxes(91);
H.popup(hatBoxes.pts, hatBoxes.paint, {
  x: hatBoxesPos[0],
  z: hatBoxesPos[1],
  yaw: YAW_RIGHT + 0.35,
  scale: 0.98,
});

const hatBoxesLeftPos = fromCornerLeft(7.45, 1.65);
const hatBoxesLeft = makeStackedHatBoxes(97);
H.popup(hatBoxesLeft.pts, hatBoxesLeft.paint, {
  x: hatBoxesLeftPos[0],
  z: hatBoxesLeftPos[1],
  yaw: YAW_LEFT - 0.25,
  scale: 0.88,
});

const basketPos = fromCornerRight(9.85, 4.15);
const basket = makeWovenThrowBasket(117);
H.popup(basket.pts, basket.paint, {
  x: basketPos[0],
  z: basketPos[1],
  yaw: -0.22,
  scale: 1.0,
});

// Cozy Terracotta Woven Floor Pouf & Small Potted Ferns clustered naturally by the left lounge & right chest corners
const poufPos = fromCornerLeft(7.65, 4.85);
const poufNode = buildFloorPouf(H, { x: poufPos[0], z: poufPos[1], seed: 143 });
H.popup(null, null, {
  node: poufNode,
  x: poufPos[0],
  z: poufPos[1],
  yaw: 0.24,
  height: 0.82,
});

for (const [fu, fd, side, fsc, fsd] of [
  [3.15, 1.55, 'left', 0.92, 131],
  [9.85, 3.95, 'left', 0.94, 137],
  [8.95, 5.05, 'right', 0.96, 149],
]) {
  const [fx, fz] =
    side === 'left' ? fromCornerLeft(fu, fd) : fromCornerRight(fu, fd);
  const fernNode = buildSmallPottedFern(H, {
    x: fx,
    z: fz,
    scale: fsc,
    seed: fsd,
  });
  H.popup(null, null, {
    node: fernNode,
    x: fx,
    z: fz,
    yaw: side === 'left' ? 0.25 : -0.25,
    height: 1.35 * fsc,
    sway: 0.2,
  });
}

// Sleeping Cream-and-Terracotta Cat curled peacefully right on the warm edge of the rug sunbeam!
const catPos = fromCornerRight(4.45, 6.25);
const catPiece = makeSleepingRoomCat(157);
const catHandle = H.popup(catPiece.pts, catPiece.paint, {
  x: catPos[0],
  z: catPos[1],
  yaw: 0.2,
  scale: 1.0,
});
LIFE.perchers.push(catHandle);

// Soft heavily-blurred foreground botanical accents near lower corners (keeping bottom 30% calm for subtitles)
for (const [fgx, fgz, fgyaw, fgseed] of [
  [-4.6, 5.9, 0.2, 301],
  [4.9, 6.5, -0.22, 307],
]) {
  const fgFern = buildSmallPottedFern(H, {
    x: fgx,
    z: fgz,
    scale: 1.2,
    seed: fgseed,
  });
  H.popup(null, null, {
    node: fgFern,
    x: fgx,
    z: fgz,
    yaw: fgyaw,
    height: 1.55,
    res: 0.65,
  });
}

// ---- 3. Ambient paper life (`paper-life.js`): floating sunlit dust motes by day/golden, warm lamp motes at night, sleeping cat
if (!flags.TEST) {
  const life = createLife({
    scene: H.scene,
    camera: H.camera,
    heroHeight: H.heroHeight,
    seed: 63,
    wind: [0.22, 0.1],
  });

  life.flyers({
    count: 16,
    colors: [PALETTE.stock, PALETTE.lampCream],
    size: 0.066,
    roam: 1.2,
    height: [0.55, 2.3],
    anchors: LIFE.sunAnchors,
    glow: 0.55,
    day: 1.0,
    night: 0.0,
  });

  life.flyers({
    count: 10,
    colors: [PALETTE.lampCream, PALETTE.lampWarm],
    size: 0.07,
    roam: 0.85,
    height: [0.7, 1.9],
    anchors: LIFE.lampAnchors,
    glow: 1.15,
    day: 0.0,
    night: 1.0,
  });

  for (const cat of LIFE.perchers) {
    life.critter(cat.group, { behaviour: 'perch' });
  }

  life.setNight({ night: 1.0, golden: 0.1 }[flags.MOOD] ?? 0.0);
  life.reset(H.target);
  H.onStep((_t, dt) => life.update(dt, H.target));
  H.onRestart(() => life.reset(H.target));
}

// ---- 4. `glide` camera controller (?cam=glide&dur=8, D4):
// Stays strictly on the open side of the room (never crossing or going behind either wall),
// gently trucking & pushing ~12.5% closer toward the vanity table while keeping BOTH the round mirror
// and the curtained window inside the 9:16 frame, no cuts.
if (IS_GLIDE && !flags.TEST) {
  const baseTarget = [H.target.x, H.target.y, H.target.z];
  const baseDist = H.view.dist;

  const evalGlide = (filmT) => {
    const u = smootherstep(0, GLIDE_DUR, filmT);
    const tgt = [
      baseTarget[0] - 0.52 + 0.78 * u,
      baseTarget[1] + 0.14 * u,
      baseTarget[2] + 0.3 - 0.62 * u,
    ];
    const azim = -0.048 + 0.088 * u;
    const pitchDeg = 43.5 - 1.5 * u;
    const dist = baseDist * (1.025 - 0.122 * u); // ~11.9% smooth push-in toward the vanity table, keeping full window + mirror in frame!
    const pos = polarCameraPos({
      target: tgt,
      azim,
      pitchDeg,
      dist,
      time: GLIDE_FROM + filmT,
      drift: 0.035,
    });
    return { tgt, azim, pitchDeg, dist, pos };
  };

  const continuity = checkContinuity(evalGlide, {
    duration: GLIDE_DUR,
    fps: 30,
  });
  if (!continuity.ok) {
    console.warn('vanity_corner glide continuity warning:', continuity.issues);
  }

  H.setCameraController((time, _dt, ctx) => {
    const filmT = Math.max(0, Math.min(GLIDE_DUR, time - GLIDE_FROM));
    const u = smootherstep(0, GLIDE_DUR, filmT);
    const c = evalGlide(filmT);
    ctx.target.set(c.tgt[0], c.tgt[1], c.tgt[2]);
    ctx.camera.position.set(c.pos[0], c.pos[1], c.pos[2]);
    ctx.camera.lookAt(ctx.target);
    ctx.setFocus(
      DESK_POS[0] - 1.1 + 0.75 * u,
      2.48,
      DESK_POS[1] + 0.35
    );
    if (ctx.target.distanceTo(ctx.shadowAt) > 1.0) {
      ctx.shadowAt.copy(ctx.target);
      ctx.fitShadow(ctx.lights, ctx.shadowAt);
    }
  });
}

H.start();

// Dim the pleated table lamp almost completely in morning daylight (`day`), per D3
const applyDayLampOff = () => {
  if (flags.MOOD === 'day' && vanityNode.userData.lampGroup) {
    vanityNode.userData.lampGroup.traverse((o) => o.userData.setGlow?.(0.06));
  }
};
applyDayLampOff();
H.onRestart(applyDayLampOff);
