// Written for Video Creator V2 using the papercraft library (MIT, commit 30e9aaf).
import * as THREE from 'three';
import * as P2 from 'papercraft/lib/paperkit-2d.js';
import {
  makeCard,
  layeredCard,
  fanCard,
  boxFold,
  platform,
} from 'papercraft/lib/paperkit-3d.js';

const D = P2.draw2;
const PI = Math.PI;

// Palette for "Phố đèn lồng" (Lantern Street):
// - Ground & stone quay authored paler & greyer (`palettes.md` Rule 9 & C5) so warm key + ACES
//   reads as pale limestone rather than orange.
// - Yellow-ochre walls authored pale lemon-straw (`#eee09f` / `#e1ce85`) so warm key + grade
//   renders as authentic yellow-ochre (`tường vàng đất`), never orange.
// - River water authored one step bluer (`#4e8f9f` / `#3a788a`, paired with `greenDesat: 0.08`)
//   so on screen it reads as calm printed paper teal (`xanh cổ vịt`), never mossy green.
export const PALETTE = {
  stock: '#faf5ec',
  ground: '#e5e1d8',
  stoneLight: '#f1eee7',
  stoneMid: '#dfdbd1',
  stoneQuay: '#d2cdc2',
  stoneDark: '#b7b1a5',
  mortar: '#8b847a',
  ochrePale: '#f5eab7',
  ochreLight: '#eee09f',
  ochreWarm: '#e8d790',
  ochreMid: '#decb82',
  ochreShade: '#c6af68',
  tileLight: '#c97b58',
  tileMid: '#ad5e3f',
  tileDeep: '#88432b',
  tileRidge: '#6d3625',
  tealLight: '#5a9ca8',
  tealMid: '#3c7e8b',
  tealDeep: '#285c67',
  tealDark: '#1b4149',
  woodLight: '#966b4c',
  woodWarm: '#754e35',
  woodDark: '#4c3020',
  bougPale: '#f6bad0',
  bougPink: '#e66c96',
  bougDeep: '#c1416e',
  leafLight: '#8ea86c',
  leafMid: '#68834b',
  leafDeep: '#455b30',
  lanternRed: '#d43328',
  lanternRedDeep: '#8f1913',
  lanternOrange: '#e86f24',
  lanternOrangeDeep: '#ad4710',
  lanternGold: '#f2c344',
  lanternGoldDeep: '#bf8b1d',
  tasselGold: '#e5b244',
  tasselRed: '#c83b31',
  amberCore: '#fff4c8',
  amberPane: '#f6d07e',
  amberDim: '#d7af67',
  waterShallow: '#5396a6',
  waterMid: '#3e7f91',
  waterDeep: '#2e6576',
  waterFoam: '#e0eeee',
  ceramicBlue: '#4f7f91',
  ceramicCream: '#efe8da',
  ink: '#3d281c',
};

function arcPts(cx, cy, rx, ry, a0, a1, n = 16) {
  const out = [];
  for (let i = 0; i <= n; i++) {
    const a = a0 + ((a1 - a0) * i) / n;
    out.push([cx + Math.cos(a) * rx, cy + Math.sin(a) * ry]);
  }
  return out;
}

function rrectPts(x, y, w, h, rad = 0.1) {
  const k = Math.min(rad, w * 0.45, h * 0.45);
  return [
    ...arcPts(x + w - k, y + k, k, k, -PI / 2, 0, 5),
    ...arcPts(x + w - k, y + h - k, k, k, 0, PI / 2, 5),
    ...arcPts(x + k, y + h - k, k, k, PI / 2, PI, 5),
    ...arcPts(x + k, y + k, k, k, PI, 1.5 * PI, 5),
  ];
}

function snapFoot(pts, eps = 0.03) {
  return pts.map(([x, y]) => [x, y < eps ? 0 : y]);
}

// 5-petal blossom cluster for bougainvillea bracts & lantern rosettes (pure floral geometry, NO symbols)
function drawBlossom(g, cx, cy, rad, colA, colB) {
  g.fillStyle = colA;
  for (let k = 0; k < 5; k++) {
    const a = (k / 5) * PI * 2 + 0.18;
    D.ell(
      g,
      cx + Math.cos(a) * rad * 0.54,
      cy + Math.sin(a) * rad * 0.54,
      rad * 0.46,
      rad * 0.36,
      a
    );
  }
  if (colB) {
    g.fillStyle = colB;
    D.ell(g, cx, cy, rad * 0.24, rad * 0.24);
  }
}

// Draw one round / melon / lotus paper lantern with geometric ribs, scalloped bands, or 5-petal rosette
// (C3: ZERO characters, ZERO letters, ZERO numbers, ZERO symbols!).
function drawPaperLanternBody(g, ink, cx, cy, rx, ry, styleIdx) {
  const palettes = [
    [PALETTE.lanternRed, PALETTE.lanternRedDeep, PALETTE.tasselGold],
    [PALETTE.lanternGold, PALETTE.lanternGoldDeep, PALETTE.tasselRed],
    [PALETTE.lanternOrange, PALETTE.lanternOrangeDeep, PALETTE.tasselGold],
  ];
  const [baseCol, ribCol, accCol] = palettes[styleIdx % palettes.length];
  const shapeKind = styleIdx % 3; // 0: classic round, 1: plump melon-oval, 2: soft diamond-lotus

  // Hanging silk tassel below bottom collar cap
  const botY = cy - ry;
  g.fillStyle = ink(accCol);
  D.poly(g, [
    [cx - rx * 0.18, botY - 0.04],
    [cx + rx * 0.18, botY - 0.04],
    [cx + rx * 0.26, botY - ry * 0.62],
    [cx - rx * 0.26, botY - ry * 0.62],
  ]);
  g.fillStyle = ink(ribCol);
  D.rect(g, cx - rx * 0.04, botY - ry * 0.62, rx * 0.08, ry * 0.44, 0.01);

  // Main paper shade body
  g.fillStyle = ink(baseCol);
  if (shapeKind === 2) {
    // Soft rounded diamond-lotus silhouette
    const pts = [];
    for (let i = 0; i < 24; i++) {
      const a = (i / 24) * PI * 2;
      const pinch = 1 + 0.14 * Math.cos(2 * a);
      pts.push([cx + Math.cos(a) * rx * pinch, cy + Math.sin(a) * ry * 0.96]);
    }
    D.poly(g, pts);
  } else {
    D.ell(g, cx, cy, rx, ry);
  }

  // Warm inner core illumination gradient look (kept colour-true for crimson & orange lanterns!)
  const coreMix = styleIdx % 3 === 0 ? 0.24 : styleIdx % 3 === 2 ? 0.34 : 0.46;
  g.fillStyle = ink(P2.mix(baseCol, PALETTE.amberCore, coreMix));
  D.ell(g, cx, cy, rx * 0.64, ry * 0.68);

  // Curved vertical bamboo meridian ribs (`múi nan cong`, never straight bars)
  g.strokeStyle = ink(ribCol);
  g.lineWidth = Math.max(0.032, rx * 0.085);
  for (const frac of [-0.64, -0.31, 0.31, 0.64]) {
    g.beginPath();
    for (let s = 0; s <= 12; s++) {
      const v = -1 + (2 * s) / 12;
      const bow = Math.sqrt(Math.max(0, 1 - v * v));
      const px = cx + frac * rx * bow;
      const py = cy + v * ry * 0.92;
      if (s === 0) g.moveTo(px, py);
      else g.lineTo(px, py);
    }
    g.stroke();
  }

  // Pure floral or scalloped equator ornament (5-petal blossom or dotted scallop ring)
  if (styleIdx % 2 === 0) {
    drawBlossom(g, cx, cy, rx * 0.34, ink(PALETTE.amberCore), ink(accCol));
  } else {
    for (let d = -2; d <= 2; d++) {
      g.fillStyle = ink(PALETTE.amberCore);
      D.ell(g, cx + d * rx * 0.27, cy + (Math.abs(d) % 2) * ry * 0.08, rx * 0.09, ry * 0.09);
    }
  }

  // Dark-wood top and bottom collar caps (`nắp gỗ đèn lồng`)
  g.fillStyle = ink(PALETTE.woodDark);
  D.rect(g, cx - rx * 0.42, cy + ry - 0.08, rx * 0.84, 0.14, 0.04);
  D.rect(g, cx - rx * 0.38, cy - ry - 0.06, rx * 0.76, 0.13, 0.04);
}

// Modulated glow mask for one lantern so its warm core shines brightly at dusk/night while
// keeping crimson-red, tangerine-orange, and golden-yellow ribs, rosettes, caps, and tassels crisp and unclipped!
function drawPaperLanternGlow(g, cx, cy, rx, ry, styleIdx = 1) {
  const kind = styleIdx % 3; // 0: red, 1: gold, 2: orange
  const outerA = kind === 0 ? 0.34 : kind === 2 ? 0.44 : 0.54;
  const innerA = kind === 0 ? 0.66 : kind === 2 ? 0.76 : 0.86;
  g.fillStyle = `rgba(255, 224, 168, ${outerA})`;
  D.ell(g, cx, cy, rx * 0.88, ry * 0.84);
  g.fillStyle = `rgba(255, 246, 212, ${innerA})`;
  D.ell(g, cx, cy, rx * 0.48, ry * 0.52);
}

// ---- Yin-yang terracotta tiled roof printer (`mái ngói âm dương`)
function paintYinYangRoof(P, { seedOffset = 0, warmShift = 0 } = {}) {
  const { box, r } = P;
  const cLight = warmShift > 0 ? P2.mix(PALETTE.tileLight, '#d88e64', warmShift) : PALETTE.tileLight;
  const cMid = warmShift > 0 ? P2.mix(PALETTE.tileMid, '#bd6e49', warmShift) : PALETTE.tileMid;
  P.gradient(cLight, PALETTE.tileDeep, 0.48);
  P.felt(0.75);

  const cols = Math.max(7, Math.round(box.w / 0.68));
  const colW = box.w / cols;
  const rows = Math.max(5, Math.round(box.h / 0.56));
  const rowH = box.h / rows;

  // Concave pan-tile channels (dark terracotta troughs)
  P.layer(
    (g) => {
      for (let c = 0; c < cols; c++) {
        const cx = box.x0 + (c + 0.5) * colW;
        D.rect(g, cx - colW * 0.38, box.y0 + 0.06, colW * 0.44, box.h - 0.14, 0.04);
      }
    },
    PALETTE.tileDeep,
    { lip: 0.35, shadow: 0.55, depth: 0.65 }
  );

  // Overlapping horizontal tile courses + convex cover-tile barrel ridges (`ngói dương`)
  for (let rw = rows - 1; rw >= 0; rw--) {
    const y0 = box.y0 + rw * rowH;
    const shadeCol = rw % 2 === 0 ? cMid : cLight;
    P.layer(
      (g) => {
        for (let c = 0; c < cols; c++) {
          const x0 = box.x0 + c * colW;
          const jitter = ((c * 7 + rw * 3 + seedOffset) % 3 - 1) * 0.02;
          // Curved eave scallop of concave tile
          D.ell(g, x0 + colW * 0.34, y0 + 0.14 + jitter, colW * 0.31, 0.14);
          // Raised convex ridge barrel between pans
          D.rect(g, x0 + colW * 0.64, y0 + 0.06, colW * 0.3, rowH * 0.94, 0.07);
        }
      },
      shadeCol,
      { lip: 0.78, shadow: 0.72, depth: 0.75 }
    );
  }

  // Pale lime-mortar drip dots along the bottom eave edge (classic yin-yang roof detail)
  P.layer(
    (g) => {
      for (let c = 0; c < cols; c++) {
        const x0 = box.x0 + c * colW;
        D.ell(g, x0 + colW * 0.79, box.y0 + 0.12 + (r() - 0.5) * 0.02, 0.09, 0.07);
      }
    },
    PALETTE.stoneLight,
    { lip: 0.6, shadow: 0.5, depth: 0.6 }
  );

  // Stepped ridge tiles along top crest
  P.layer(rrectPts(box.x0 - 0.04, box.y1 - 0.26, box.w + 0.08, 0.26, 0.05), PALETTE.tileRidge, {
    lip: 0.85,
    shadow: 0.9,
    depth: 0.95,
  });
  P.innerShade(PALETTE.woodDark, { alpha: 0.22, blurPx: 10 });
}

// ---- Teal wooden louver window helper (`cửa chớp gỗ xanh cổ vịt`) + warm glowing lattice panes
function paintTealShutteredWindow(P, cx, y0, w, h, { glowAlpha = 0.54, flowerBox = false } = {}) {
  const shutW = Math.max(0.32, w * 0.28);

  // Dark-timber lintel and stone sill
  P.layer(rrectPts(cx - w / 2 - shutW - 0.1, y0 + h, w + shutW * 2 + 0.2, 0.18, 0.04), PALETTE.woodWarm, {
    lip: 0.8,
    shadow: 0.85,
    depth: 0.9,
  });
  P.layer(rrectPts(cx - w / 2 - shutW - 0.08, y0 - 0.16, w + shutW * 2 + 0.16, 0.17, 0.04), PALETTE.woodDark, {
    lip: 0.75,
    shadow: 0.85,
    depth: 0.9,
  });

  // Outer window casing in dark timber
  P.layer(rrectPts(cx - w / 2 - 0.08, y0 - 0.04, w + 0.16, h + 0.08, 0.05), PALETTE.woodDark, {
    lip: 0.7,
    shadow: 0.8,
    depth: 0.85,
  });

  // Warm amber paper window panes (2x3 wooden lattice mullions, lit warmly at dusk/night via P.glow)
  const cols = 2;
  const rows = 3;
  const pad = 0.08;
  const cellW = (w - pad * 3) / cols;
  const cellH = (h - pad * 4) / rows;
  const panes = [];
  for (let ix = 0; ix < cols; ix++) {
    for (let iy = 0; iy < rows; iy++) {
      panes.push([
        cx - w / 2 + pad + ix * (cellW + pad),
        y0 + pad + iy * (cellH + pad),
        cellW,
        cellH,
      ]);
    }
  }
  P.layer(
    (g) => {
      for (const [px, py, pw, ph] of panes) D.rect(g, px, py, pw, ph, 0.025);
    },
    PALETTE.amberDim,
    { lip: 0.2, shadow: 0.4, depth: 0.5 }
  );
  P.glow((g) => {
    g.fillStyle = `rgba(255, 232, 178, ${glowAlpha})`;
    for (const [px, py, pw, ph] of panes) D.rect(g, px, py, pw, ph, 0.025);
  });

  // Flanking teal wooden louver shutters (`cửa chớp gỗ xanh cổ vịt`, 6 louver slats per leaf)
  const lx = cx - w / 2 - shutW - 0.05;
  const rx = cx + w / 2 + 0.05;
  P.layer(
    (g) => {
      D.rect(g, lx, y0, shutW, h, 0.04);
      D.rect(g, rx, y0, shutW, h, 0.04);
    },
    PALETTE.tealMid,
    { lip: 0.85, shadow: 0.9, depth: 0.95 }
  );
  // Recessed louver frame & 6 angled louver slats
  P.layer(
    (g) => {
      const slats = 6;
      const sh = (h - 0.2) / slats;
      for (let s = 0; s < slats; s++) {
        const sy = y0 + 0.1 + s * sh;
        D.rect(g, lx + 0.05, sy, shutW - 0.1, sh * 0.56, 0.015);
        D.rect(g, rx + 0.05, sy, shutW - 0.1, sh * 0.56, 0.015);
      }
    },
    PALETTE.tealDark,
    { lip: 0.55, shadow: 0.4, depth: 0.55 }
  );
  P.layer(
    (g) => {
      const slats = 6;
      const sh = (h - 0.2) / slats;
      for (let s = 0; s < slats; s++) {
        const sy = y0 + 0.1 + s * sh + sh * 0.32;
        D.rect(g, lx + 0.05, sy, shutW - 0.1, sh * 0.32, 0.01);
        D.rect(g, rx + 0.05, sy, shutW - 0.1, sh * 0.32, 0.01);
      }
    },
    PALETTE.tealLight,
    { lip: 0.4, shadow: 0, depth: 0.4 }
  );

  if (flowerBox) {
    const bw = w + shutW * 1.4;
    P.layer(rrectPts(cx - bw / 2, y0 - 0.38, bw, 0.24, 0.05), PALETTE.woodWarm, {
      lip: 0.8,
      shadow: 0.9,
      depth: 0.95,
    });
    P.layer(
      (g) => {
        for (let fx = cx - bw * 0.42; fx <= cx + bw * 0.42; fx += 0.34) {
          D.ell(g, fx, y0 - 0.11, 0.22, 0.15);
        }
      },
      PALETTE.leafMid,
      { lip: 0.65, depth: 0.75 }
    );
    P.layer(
      (g) => {
        for (let fx = cx - bw * 0.38; fx <= cx + bw * 0.38; fx += 0.32) {
          drawBlossom(g, fx, y0 - 0.08, 0.19, PALETTE.bougPink, PALETTE.bougPale);
        }
      },
      PALETTE.bougPink,
      { lip: 0.75, shadow: 0.6, depth: 0.85 }
    );
  }
}

// ---- 1. Generic Hoi-An-inspired Yellow-Ochre Shophouse (`boxFold`, 4 distinct variants, NO real monuments, NO signs/text!)
export function buildLanternShophouse(
  H,
  {
    x = 0,
    z = -6.0,
    w = 6.6,
    d = 5.4,
    wallH = 6.8,
    roofH = 2.1,
    variant = 'grand', // 'grand' | 'tea' | 'west' | 'east'
    seed = 11,
  } = {}
) {
  const print = H.cardOpts(x, z, 1, null, 1.05);
  const wallBase =
    variant === 'grand'
      ? PALETTE.ochreLight
      : variant === 'tea'
        ? PALETTE.ochrePale
        : variant === 'west'
          ? PALETTE.ochreWarm
          : PALETTE.ochreLight;
  const wallLow =
    variant === 'tea' ? PALETTE.ochreLight : PALETTE.ochreMid;

  // Real cut doorway opening on the ground floor of the two main 2-storey houses for depth & warm interior glow
  const hasCutDoor = variant === 'grand' || variant === 'tea';
  const doorCx = variant === 'grand' ? 0.0 : -1.15;
  const doorW = variant === 'grand' ? 1.92 : 1.56;
  const doorH = variant === 'grand' ? 2.68 : 2.52;
  const holes = hasCutDoor
    ? {
        front: [rrectPts(doorCx - doorW / 2, 0.06, doorW, doorH, 0.08)],
      }
    : {};

  const paintWallBase = (P, width) => {
    const { r } = P;
    P.gradient(wallBase, wallLow, 0.52);
    P.felt(0.75);

    // Subtle weathered lime-plaster mottling patches (authentic Hoi An yellow-ochre plaster texture)
    P.layer(
      (g) => {
        for (let i = 0; i < 11; i++) {
          const px = (r() - 0.5) * (width - 1.1);
          const py = 0.9 + r() * (wallH - 1.7);
          D.ell(g, px, py, 0.35 + r() * 0.42, 0.22 + r() * 0.25, (r() - 0.5) * 0.6);
        }
      },
      PALETTE.ochreShade,
      { lip: 0, shadow: 0, depth: 0.25 }
    );

    // Cut-stone lower plinth base
    P.layer(rrectPts(-width / 2 - 0.05, 0, width + 0.1, 0.62, 0.03), PALETTE.stoneQuay, {
      lip: 0.7,
      shadow: 0.8,
      depth: 0.85,
    });
    P.layer(
      (g) => {
        for (let sx = -width / 2 + 0.15; sx < width / 2 - 0.5; sx += 0.92) {
          D.rect(g, sx, 0.08, 0.8, 0.44, 0.04);
        }
      },
      PALETTE.stoneDark,
      { lip: 0.55, shadow: 0.45, depth: 0.55 }
    );

    // Vertical dark-timber corner posts & inter-storey tie beam (`khung cột kèo gỗ nâu sẫm`)
    P.layer(
      (g) => {
        D.rect(g, -width / 2, 0.56, 0.28, wallH - 0.56, 0.02);
        D.rect(g, width / 2 - 0.28, 0.56, 0.28, wallH - 0.56, 0.02);
        D.rect(g, -width / 2, wallH - 0.32, width, 0.32, 0.02);
      },
      PALETTE.woodDark,
      { lip: 0.75, shadow: 0.85, depth: 0.9 }
    );
  };

  const paintFront = (P) => {
    paintWallBase(P, w);

    // Horizontal timber mid-storey beam (NO signboard, NO plaque, NO couplets!)
    const midY = wallH > 5.8 ? 3.28 : 2.96;
    P.layer(rrectPts(-w / 2 + 0.08, midY, w - 0.16, 0.24, 0.03), PALETTE.woodWarm, {
      lip: 0.8,
      shadow: 0.85,
      depth: 0.9,
    });

    if (variant === 'grand') {
      // Dark-timber doorway frame around cut central double door (NO nameplate above door!)
      P.layer(
        rrectPts(doorCx - doorW / 2 - 0.22, 0.04, doorW + 0.44, doorH + 0.24, 0.06),
        PALETTE.woodDark,
        { lip: 0.85, shadow: 0.9, depth: 0.95 }
      );
      // Flanking ground-floor teal shuttered windows
      paintTealShutteredWindow(P, -2.18, 0.98, 1.04, 1.48, { glowAlpha: 0.62 });
      paintTealShutteredWindow(P, 2.18, 0.98, 1.04, 1.48, { glowAlpha: 0.62 });
      // Upper-floor twin teal shuttered balcony doors/windows
      paintTealShutteredWindow(P, -1.68, 4.18, 1.08, 1.62, { glowAlpha: 0.56 });
      paintTealShutteredWindow(P, 1.68, 4.18, 1.08, 1.62, { glowAlpha: 0.56 });
    } else if (variant === 'tea') {
      // Doorway frame on left, wide wooden lattice tea-room window with teal shutters on right
      P.layer(
        rrectPts(doorCx - doorW / 2 - 0.2, 0.04, doorW + 0.4, doorH + 0.22, 0.06),
        PALETTE.woodDark,
        { lip: 0.85, shadow: 0.9, depth: 0.95 }
      );
      paintTealShutteredWindow(P, 1.25, 0.96, 1.42, 1.54, { glowAlpha: 0.68, flowerBox: true });
      // Upper floor teal shuttered windows
      paintTealShutteredWindow(P, -1.25, 4.02, 0.98, 1.44, { glowAlpha: 0.52 });
      paintTealShutteredWindow(P, 1.25, 4.02, 0.98, 1.44, { glowAlpha: 0.52 });
    } else {
      // 1.5-storey flanking shophouses ('west' and 'east'): wooden panel door + teal shuttered window + upper attic shutter
      const dCx = variant === 'west' ? 1.05 : -1.05;
      const wCx = -dCx * 0.95;
      // Printed recessed timber double door with glowing upper lattice transom
      P.layer(rrectPts(dCx - 0.82, 0.06, 1.64, 2.48, 0.06), PALETTE.woodDark, {
        lip: 0.8,
        shadow: 0.85,
        depth: 0.9,
      });
      P.layer(rrectPts(dCx - 0.66, 0.14, 0.61, 1.42, 0.04), PALETTE.woodWarm, {
        lip: 0.7,
        depth: 0.75,
      });
      P.layer(rrectPts(dCx + 0.05, 0.14, 0.61, 1.42, 0.04), PALETTE.woodWarm, {
        lip: 0.7,
        depth: 0.75,
      });
      P.layer(rrectPts(dCx - 0.64, 1.68, 1.28, 0.68, 0.04), PALETTE.amberDim, {
        lip: 0.3,
        depth: 0.5,
      });
      P.glow((g) => {
        g.fillStyle = 'rgba(255, 232, 180, 0.58)';
        D.rect(g, dCx - 0.62, 1.7, 1.24, 0.64, 0.03);
      });
      paintTealShutteredWindow(P, wCx, 0.92, 1.02, 1.42, {
        glowAlpha: 0.58,
        flowerBox: variant === 'east',
      });
      // Upper low-storey shuttered window
      paintTealShutteredWindow(P, 0, 3.44, 1.08, 1.18, {
        glowAlpha: 0.48,
        flowerBox: variant === 'west',
      });
    }

    P.innerShade(PALETTE.woodDark, { alpha: 0.18, blurPx: 9 });
  };

  const paintSide = (P) => {
    paintWallBase(P, d);
    // Simple gable-side high teal shuttered vent window
    paintTealShutteredWindow(P, 0, wallH * 0.52, 0.88, 1.16, { glowAlpha: 0.38 });
    P.innerShade(PALETTE.woodDark, { alpha: 0.22, blurPx: 10 });
  };

  const paintBack = (P) => {
    paintWallBase(P, w);
    P.innerShade(PALETTE.woodDark, { alpha: 0.24, blurPx: 10 });
  };

  const house = boxFold({
    w,
    d,
    wallH,
    roofH,
    paper: H.paper,
    seed,
    holes,
    paints: {
      front: paintFront,
      back: paintBack,
      left: paintSide,
      right: paintSide,
      roof: (P) =>
        paintYinYangRoof(P, {
          seedOffset: seed,
          warmShift: variant === 'tea' ? 0.22 : variant === 'west' ? 0.12 : 0,
        }),
    },
    print,
  });

  const frontPart = house.userData.parts.front;

  // Recessed warm glowing interior behind the cut doorway (`grand` & `tea`) — pure wooden screen & warm lantern light, ZERO people/jewelry!
  if (hasCutDoor) {
    const inW = doorW + 0.42;
    const inH = doorH + 0.32;
    const interiorBack = makeCard(rrectPts(-inW / 2, 0, inW, inH, 0.08), {
      ...print,
      seed: seed + 29,
      pxPerUnit: 48,
      paint: (P) => {
        P.gradient(PALETTE.amberCore, PALETTE.amberPane, 0.35);
        P.felt(0.55);
        // Open half-leaf wooden lattice doors folded inward at the sides
        P.layer(
          (g) => {
            D.rect(g, -inW / 2, 0, 0.44, inH, 0.03);
            D.rect(g, inW / 2 - 0.44, 0, 0.44, inH, 0.03);
            // Low wooden tea chest / screen sill inside (no portrait shapes, no figures)
            D.rect(g, -inW * 0.32, 0.12, inW * 0.64, 0.68, 0.05);
          },
          PALETTE.woodWarm,
          { lip: 0.7, shadow: 0.6, depth: 0.7 }
        );
        // Warm interior glow at dusk/night
        P.glow((g) => {
          g.fillStyle = 'rgba(255, 238, 192, 0.85)';
          D.rect(g, -inW / 2 + 0.38, 0.76, inW - 0.76, inH - 0.9, 0.06);
        });
      },
    });
    interiorBack.position.set(doorCx, 0.02, -0.44);
    frontPart.add(interiorBack);
  }

  // ---- Projecting Wooden Balcony with Cascading Pink Paper Bougainvillea (`ban công hoa giấy hồng`)
  //      Mounted on the upper storey of `grand` and `tea` (and a charming flower canopy on `east`)!
  let balconyPivot = null;
  let bougFrontCard = null;
  if (variant === 'grand' || variant === 'tea') {
    const balW = variant === 'grand' ? w - 1.15 : w - 1.05;
    const balH = 1.02;
    const balY = variant === 'grand' ? 3.42 : 3.32;

    // Carved dark-timber balustrade & cascading magenta/pink paper bougainvillea clusters standing just in front of upper wall
    const [balPts, balPaint] = P2.drawnPiece(
      (g, ink) => {
        // Horizontal wooden balcony floor beam & top rail
        g.fillStyle = ink(PALETTE.woodDark);
        D.rect(g, -balW / 2, 0.18, balW, 0.22, 0.04);
        D.rect(g, -balW / 2, 0.94, balW, 0.15, 0.04);
        // Fat vertical wooden balustrade posts (chunky width >= gap per `procedural-art.md`)
        const nPosts = Math.max(6, Math.round(balW / 0.56));
        for (let i = 0; i <= nPosts; i++) {
          const px = -balW / 2 + 0.08 + (i / nPosts) * (balW - 0.32);
          g.fillStyle = ink(i % 2 === 0 ? PALETTE.woodWarm : PALETTE.woodDark);
          D.rect(g, px, 0.34, 0.17, 0.64, 0.03);
        }
        // Supporting timber corbel brackets underneath balcony beam
        for (const kx of [-balW * 0.38, 0, balW * 0.38]) {
          g.fillStyle = ink(PALETTE.woodDark);
          D.poly(g, [
            [kx - 0.16, 0.2],
            [kx + 0.16, 0.2],
            [kx + 0.08, 0.0],
            [kx - 0.08, 0.0],
          ]);
        }

        // Lush cascading bougainvillea foliage & magenta-pink paper blossom masses draping over the balcony rail!
        const r = P2.rng(seed + 83);
        const clumps = variant === 'grand' ? [-1.75, -0.85, 0.45, 1.55] : [-1.15, 0.15, 1.15];
        for (const cx of clumps) {
          // Deep & mid olive-green leafy base mounds
          g.fillStyle = ink(PALETTE.leafDeep);
          D.ell(g, cx, 0.88, 0.68, 0.42);
          D.ell(g, cx + 0.22, 0.56, 0.46, 0.38);
          g.fillStyle = ink(PALETTE.leafMid);
          D.ell(g, cx - 0.14, 0.95, 0.54, 0.34);

          // Abundant pink, deep-magenta, and blush bougainvillea bract clusters
          for (let b = 0; b < 9; b++) {
            const bx = cx + (r() - 0.5) * 1.05;
            const by = 0.42 + r() * 0.82;
            const bCol =
              b % 3 === 0
                ? PALETTE.bougPink
                : b % 3 === 1
                  ? PALETTE.bougDeep
                  : PALETTE.bougPale;
            drawBlossom(
              g,
              bx,
              by,
              0.17 + r() * 0.09,
              ink(bCol),
              ink(PALETTE.amberCore)
            );
          }
        }
      },
      { w: balW + 0.7, h: balH + 0.55 }
    );

    bougFrontCard = makeCard(balPts, {
      ...print,
      seed: seed + 47,
      pxPerUnit: 52,
      paint: balPaint,
    });
    bougFrontCard.position.set(0, balY, 0.44);
    frontPart.add(bougFrontCard);

    // Small lean-out tiled veranda eave canopy above the ground floor / under the balcony
    const eaveW = w - 0.36;
    const eaveSlope = 0.76;
    balconyPivot = new THREE.Group();
    balconyPivot.position.set(0, balY + 0.16, 0.08);
    const eavePts = [
      [-eaveW / 2, 0],
      [eaveW / 2, 0],
      [eaveW / 2 + 0.14, -eaveSlope],
      [-eaveW / 2 - 0.14, -eaveSlope],
    ];
    const eaveCard = makeCard(eavePts, {
      ...print,
      seed: seed + 53,
      pxPerUnit: 48,
      folds: ['top'],
      paint: (P) => paintYinYangRoof(P, { seedOffset: seed + 9 }),
    });
    balconyPivot.add(eaveCard);
    frontPart.add(balconyPivot);
  }

  // ---- Pair of Under-Eave Hanging Paper Lanterns on each shophouse front (`H.glowing`)
  const eaveLanternY = wallH > 5.8 ? 3.12 : 2.86;
  const lanternXs =
    variant === 'grand'
      ? [-2.55, -0.98, 0.98, 2.55]
      : variant === 'tea'
        ? [-1.95, 0.1, 2.05]
        : [-1.55, 1.55];

  const [eaveLanternPts, eaveLanternBase] = P2.drawnPiece(
    (g, ink) => {
      // Continuous slim dark-timber eave batten along top so all hanging eave lanterns form ONE connected cut
      g.fillStyle = ink(PALETTE.woodDark);
      D.rect(g, -w * 0.46, 1.24, w * 0.92, 0.13, 0.03);
      lanternXs.forEach((lx, idx) => {
        g.fillStyle = ink(PALETTE.woodDark);
        D.rect(g, lx - 0.045, 0.96, 0.09, 0.32, 0.02);
        drawPaperLanternBody(g, ink, lx, 0.68, 0.28, 0.27, seed + idx);
      });
    },
    { w: w + 0.2, h: 1.48 }
  );

  const eaveLanternCard = makeCard(eaveLanternPts, {
    ...print,
    seed: seed + 61,
    pxPerUnit: 58,
    folds: ['top'],
    paint: (P) => {
      eaveLanternBase(P);
      P.glow((g) => {
        lanternXs.forEach((lx, idx) => {
          drawPaperLanternGlow(g, lx, 0.68, 0.28, 0.27, seed + idx);
        });
      });
    },
  });
  eaveLanternCard.position.set(0, eaveLanternY - 1.32, 0.52);
  frontPart.add(eaveLanternCard);

  // Chain veranda lean-out eave onto `boxFold`'s fold progress `p`
  const origFollow = house.userData.follow;
  const sm = (a, b, v) => {
    const t = Math.min(1, Math.max(0, (v - a) / (b - a)));
    return t * t * (3 - 2 * t);
  };
  house.userData.follow = (p) => {
    if (origFollow) origFollow(p);
    if (balconyPivot) {
      const ka = sm(0.45, 0.96, p);
      // Negative rotation around +X folds -Y outward toward +Z over the doorway
      balconyPivot.rotation.x = -0.96 * ka;
    }
  };
  house.userData.follow(1);

  H.glowing(house);
  return house;
}

// ---- 2. Overhead String of Round Paper Lanterns Hung Across the Street (`hàng đèn lồng tròn giăng ngang phố`)
//         Supported by carved dark-timber street posts so it folds & rises cleanly from y = 0 as one pop-up mechanism,
//         hanging at y ~ 3.6..5.0 across the middle 9:16 band with crisp red, orange, and golden-yellow patterned lanterns!
export function makeOverheadLanternSpan({
  spanW = 7.4,
  postH = 4.95,
  sag = 0.68,
  count = 6,
  doubleTier = false,
  seed = 101,
} = {}) {
  const lanterns = [];
  const margin = 0.72;
  const usableW = spanW - margin * 2;
  for (let i = 0; i < count; i++) {
    const t = count === 1 ? 0.5 : i / (count - 1);
    const lx = -spanW / 2 + margin + t * usableW;
    const cordT = (lx + spanW / 2) / spanW;
    const cordY = postH - 0.22 - Math.sin(cordT * PI) * sag;
    const rx = i % 2 === 0 ? 0.36 : 0.33;
    const ry = i % 3 === 1 ? 0.38 : 0.34;
    lanterns.push({
      lx,
      cordY,
      ly: cordY - ry - 0.1,
      rx,
      ry,
      style: seed + i,
    });
  }

  // Optional higher secondary festoon cord for rich depth ("giăng ngang phố")
  const upperLanterns = [];
  if (doubleTier) {
    const uCount = Math.max(3, count - 2);
    for (let j = 0; j < uCount; j++) {
      const t = (j + 0.5) / uCount;
      const lx = -spanW / 2 + 0.55 + t * (spanW - 1.1);
      const cordT = (lx + spanW / 2) / spanW;
      const cordY = postH + 0.34 - Math.sin(cordT * PI) * (sag * 0.62);
      upperLanterns.push({
        lx,
        cordY,
        ly: cordY - 0.28 - 0.08,
        rx: 0.27,
        ry: 0.26,
        style: seed + j + 2,
      });
    }
  }

  const totalH = postH + (doubleTier ? 0.62 : 0.22);

  const [pts, paintBase] = P2.drawnPiece(
    (g, ink) => {
      // Left and right carved dark-timber street posts anchored cleanly on y = 0
      for (const side of [-1, 1]) {
        const px = side * (spanW / 2);
        // Stone plinth foot
        g.fillStyle = ink(PALETTE.stoneDark);
        D.rect(g, px - 0.34, 0, 0.68, 0.36, 0.06);
        // Timber post shaft
        g.fillStyle = ink(PALETTE.woodDark);
        D.rect(g, px - 0.17, 0.32, 0.34, totalH - 0.44, 0.05);
        // Decorative wooden collar & finial cap
        g.fillStyle = ink(PALETTE.woodWarm);
        D.rect(g, px - 0.28, postH - 0.34, 0.56, 0.18, 0.04);
        D.ell(g, px, totalH - 0.06, 0.21, 0.16);
      }

      // Main catenary rope cord (drawn as overlapping fat beads/segments so `fromDrawing` keeps one robust connected cut!)
      const steps = 48;
      for (let s = 0; s <= steps; s++) {
        const t = s / steps;
        const cx = -spanW / 2 + t * spanW;
        const cy = postH - 0.22 - Math.sin(t * PI) * sag;
        g.fillStyle = ink(PALETTE.woodDark);
        D.ell(g, cx, cy, 0.14, 0.085);
      }

      if (doubleTier) {
        for (let s = 0; s <= steps; s++) {
          const t = s / steps;
          const cx = -spanW / 2 + t * spanW;
          const cy = postH + 0.34 - Math.sin(t * PI) * (sag * 0.62);
          g.fillStyle = ink(PALETTE.woodDark);
          D.ell(g, cx, cy, 0.12, 0.075);
        }
      }

      // Hanger stems + upper tier lanterns
      for (const L of upperLanterns) {
        g.fillStyle = ink(PALETTE.woodDark);
        D.rect(g, L.lx - 0.055, L.ly + L.ry - 0.04, 0.11, L.cordY - (L.ly + L.ry) + 0.1, 0.02);
        drawPaperLanternBody(g, ink, L.lx, L.ly, L.rx, L.ry, L.style);
      }

      // Hanger stems + main tier large round/oval/lotus paper lanterns
      for (const L of lanterns) {
        g.fillStyle = ink(PALETTE.woodDark);
        D.rect(g, L.lx - 0.06, L.ly + L.ry - 0.04, 0.12, L.cordY - (L.ly + L.ry) + 0.1, 0.02);
        drawPaperLanternBody(g, ink, L.lx, L.ly, L.rx, L.ry, L.style);
      }
    },
    { w: spanW + 1.0, h: totalH + 0.2 }
  );

  const paint = (P) => {
    paintBase(P);
    P.glow((g) => {
      for (const L of upperLanterns) {
        drawPaperLanternGlow(g, L.lx, L.ly, L.rx, L.ry, L.style);
      }
      for (const L of lanterns) {
        drawPaperLanternGlow(g, L.lx, L.ly, L.rx, L.ry, L.style);
      }
    });
  };

  return { pts: snapFoot(pts), paint, height: totalH };
}

// ---- 3. Carved Riverfront Wooden Lantern Post (`crossCard` + `H.glowing`, 3D roundness from any angle!)
export function makeRiverfrontLanternPost(seed = 131) {
  const [pts, paintBase] = P2.drawnPiece(
    (g, ink) => {
      // Stepped cut-stone pedestal
      g.fillStyle = ink(PALETTE.stoneDark);
      D.rect(g, -0.46, 0, 0.92, 0.34, 0.06);
      g.fillStyle = ink(PALETTE.stoneQuay);
      D.rect(g, -0.32, 0.3, 0.64, 0.32, 0.05);
      // Dark-timber vertical column
      g.fillStyle = ink(PALETTE.woodDark);
      D.rect(g, -0.15, 0.58, 0.3, 3.62, 0.05);
      // Crossbar arm near top carrying two round hanging paper lanterns
      g.fillStyle = ink(PALETTE.woodWarm);
      D.rect(g, -0.96, 3.84, 1.92, 0.18, 0.05);
      D.poly(g, [
        [-0.42, 3.52],
        [0.42, 3.52],
        [0.64, 3.86],
        [-0.64, 3.86],
      ]);
      // Finial roof cap on post top
      g.fillStyle = ink(PALETTE.tileMid);
      D.poly(g, [
        [-0.42, 4.16],
        [0.42, 4.16],
        [0.14, 4.46],
        [-0.14, 4.46],
      ]);
      // Left & right hanging lanterns on the crossbar
      g.fillStyle = ink(PALETTE.woodDark);
      D.rect(g, -0.74, 3.54, 0.1, 0.34, 0.02);
      D.rect(g, 0.64, 3.54, 0.1, 0.34, 0.02);
      drawPaperLanternBody(g, ink, -0.69, 3.24, 0.31, 0.3, seed);
      drawPaperLanternBody(g, ink, 0.69, 3.24, 0.31, 0.3, seed + 1);
    },
    { w: 2.3, h: 4.6 }
  );

  const paint = (P) => {
    paintBase(P);
    P.glow((g) => {
      drawPaperLanternGlow(g, -0.69, 3.24, 0.31, 0.3, seed);
      drawPaperLanternGlow(g, 0.69, 3.24, 0.31, 0.3, seed + 1);
    });
  };

  return { pts: snapFoot(pts), paint };
}

// ---- 4. Small Empty Moored Wooden Sampan Boat (`thuyền gỗ nhỏ neo không người`, C2 & C3:
//         NO people, NO boat numbers/text, empty plank thwarts visible, gentle bobbing on the river edge!)
export function buildMooredWoodenSampan(H, { x = 2.5, z = 2.75, seed = 151 } = {}) {
  const print = H.cardOpts(x, z, 1, null, 1.05);
  const boatLen = 4.65;

  // Near hull side, inner empty wooden thwarts/planks layer, and far hull side (`layeredCard` for real 3D hull depth!)
  const [nearPts, nearPaint] = P2.drawnPiece(
    (g, ink) => {
      // Classic curved wooden sampan hull crescent resting on flat water base y = 0
      g.fillStyle = ink(PALETTE.woodDark);
      D.poly(g, [
        [-1.62, 0.0],
        [1.62, 0.0],
        [2.26, 0.78],
        [2.05, 0.96],
        [1.36, 0.56],
        [-1.36, 0.56],
        [-2.08, 0.94],
        [-2.28, 0.76],
      ]);
      // Warm timber gunwale strake & plank seams (NO numbers, NO letters!)
      g.fillStyle = ink(PALETTE.woodWarm);
      D.poly(g, [
        [-2.14, 0.72],
        [-1.34, 0.44],
        [1.34, 0.44],
        [2.12, 0.74],
        [2.02, 0.88],
        [1.32, 0.56],
        [-1.32, 0.56],
        [-2.04, 0.86],
      ]);
      // Small bow timber post carrying one tiny unlettered round paper lantern (`H.glowing`)
      g.fillStyle = ink(PALETTE.woodDark);
      D.rect(g, -1.86, 0.62, 0.14, 0.86, 0.03);
      D.rect(g, -1.86, 1.38, 0.48, 0.11, 0.03);
      D.rect(g, -1.54, 1.2, 0.12, 0.24, 0.02);
      drawPaperLanternBody(g, ink, -1.48, 1.06, 0.21, 0.2, seed + 1);
    },
    { w: boatLen + 0.5, h: 1.75 }
  );

  const [midPts, midPaint] = P2.drawnPiece(
    (g, ink) => {
      // Interior hull floor & 3 empty wooden cross-thwart seats (clearly showing an EMPTY boat!)
      g.fillStyle = ink(PALETTE.woodLight);
      D.poly(g, [
        [-1.55, 0.0],
        [1.55, 0.0],
        [1.98, 0.66],
        [-1.98, 0.66],
      ]);
      g.fillStyle = ink(PALETTE.woodDark);
      for (const sx of [-0.92, 0.0, 0.92]) {
        D.rect(g, sx - 0.18, 0.24, 0.36, 0.46, 0.04);
      }
      // Resting wooden oar laid flat along the empty thwarts
      g.fillStyle = ink(PALETTE.ochreShade);
      D.rect(g, -0.65, 0.54, 1.85, 0.11, 0.03);
      D.ell(g, 1.24, 0.59, 0.28, 0.1);
    },
    { w: boatLen, h: 1.1 }
  );

  const [farPts, farPaint] = P2.drawnPiece(
    (g, ink) => {
      // Far gunwale wall behind the empty interior seats
      g.fillStyle = ink(PALETTE.woodWarm);
      D.poly(g, [
        [-1.58, 0.0],
        [1.58, 0.0],
        [2.22, 0.84],
        [1.35, 0.64],
        [-1.35, 0.64],
        [-2.22, 0.82],
      ]);
    },
    { w: boatLen + 0.2, h: 1.1 }
  );

  const boat = layeredCard(
    [
      { pts: snapFoot(farPts), paint: farPaint, z: -0.34 },
      { pts: snapFoot(midPts), paint: midPaint, z: -0.17 },
      {
        pts: snapFoot(nearPts),
        paint: (P) => {
          nearPaint(P);
          P.glow((g) => {
            drawPaperLanternGlow(g, -1.48, 1.06, 0.21, 0.2, seed + 1);
          });
        },
        z: 0.0,
      },
    ],
    { ...print, seed, pxPerUnit: 52 }
  );

  H.glowing(boat);
  return boat;
}

// ---- 5. Potted Bougainvillea Tub (`crossCard`)
export function makeBougainvilleaPlanter(seed = 171) {
  const r = P2.rng(seed);
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      // Glazed blue-and-cream ceramic tub on flat base
      g.fillStyle = ink(PALETTE.ceramicBlue);
      D.poly(g, [
        [-0.56, 0],
        [0.56, 0],
        [0.72, 0.88],
        [-0.72, 0.88],
      ]);
      g.fillStyle = ink(PALETTE.ceramicCream);
      D.rect(g, -0.66, 0.38, 1.32, 0.22, 0.04);
      g.fillStyle = ink(PALETTE.tealDeep);
      D.rect(g, -0.78, 0.82, 1.56, 0.2, 0.06);

      // Woody branching stems
      g.fillStyle = ink(PALETTE.woodWarm);
      D.rect(g, -0.14, 0.96, 0.28, 0.78, 0.05);

      // Lush leafy crown bursting with pink & magenta paper bougainvillea blossoms
      g.fillStyle = ink(PALETTE.leafDeep);
      D.ell(g, 0, 2.15, 1.12, 0.86);
      D.ell(g, -0.62, 1.92, 0.64, 0.54);
      D.ell(g, 0.64, 1.96, 0.64, 0.52);
      g.fillStyle = ink(PALETTE.leafMid);
      D.ell(g, -0.16, 2.28, 0.82, 0.62);

      for (let i = 0; i < 11; i++) {
        const a = (i / 11) * PI * 2 + r() * 0.35;
        const rad = 0.2 + r() * 0.68;
        const bx = Math.cos(a) * rad * 1.1;
        const by = 2.12 + Math.sin(a) * rad * 0.72;
        const col =
          i % 3 === 0
            ? PALETTE.bougPink
            : i % 3 === 1
              ? PALETTE.bougDeep
              : PALETTE.bougPale;
        drawBlossom(g, bx, by, 0.2 + r() * 0.08, ink(col), ink(PALETTE.amberCore));
      }
    },
    { w: 2.65, h: 3.25 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 6. Potted Kumquat / Ornamental Citrus Shrub (`crossCard`)
export function makePottedKumquatTree(seed = 181) {
  const r = P2.rng(seed);
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      // Terracotta pot
      g.fillStyle = ink(PALETTE.tileMid);
      D.poly(g, [
        [-0.48, 0],
        [0.48, 0],
        [0.62, 0.82],
        [-0.62, 0.82],
      ]);
      g.fillStyle = ink(PALETTE.tileLight);
      D.rect(g, -0.68, 0.76, 1.36, 0.18, 0.05);
      // Trunk
      g.fillStyle = ink(PALETTE.woodDark);
      D.rect(g, -0.13, 0.9, 0.26, 0.74, 0.04);
      // Rounded olive-green canopy with warm golden-orange citrus fruit dots
      g.fillStyle = ink(PALETTE.leafDeep);
      D.ell(g, 0, 2.18, 0.96, 0.88);
      D.ell(g, -0.48, 1.98, 0.56, 0.5);
      D.ell(g, 0.5, 2.0, 0.56, 0.5);
      g.fillStyle = ink(PALETTE.leafLight);
      D.ell(g, -0.18, 2.34, 0.66, 0.56);
      for (let i = 0; i < 10; i++) {
        const a = (i / 10) * PI * 2 + r() * 0.4;
        const rad = 0.22 + r() * 0.55;
        g.fillStyle = ink(i % 2 === 0 ? PALETTE.lanternOrange : PALETTE.lanternGold);
        D.ell(
          g,
          Math.cos(a) * rad,
          2.16 + Math.sin(a) * rad * 0.76,
          0.11,
          0.11
        );
      }
    },
    { w: 2.3, h: 3.25 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 7. Cut-Stone Riverbank Quay Bollard (`trụ đá bờ kè`)
export function makeQuayStoneBollard(seed = 191) {
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.stoneDark);
      D.rect(g, -0.42, 0, 0.84, 0.24, 0.05);
      g.fillStyle = ink(PALETTE.stoneQuay);
      D.rect(g, -0.3, 0.2, 0.6, 0.68, 0.06);
      g.fillStyle = ink(PALETTE.stoneLight);
      D.rect(g, -0.36, 0.82, 0.72, 0.18, 0.05);
      D.ell(g, 0, 1.04, 0.24, 0.14);
      // Coiled mooring rope ring around stone bollard waist
      g.fillStyle = ink(PALETTE.woodWarm);
      D.rect(g, -0.33, 0.48, 0.66, 0.14, 0.04);
    },
    { w: 1.05, h: 1.25 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 8. Low Empty Dark-Timber Tea Bench outside Shophouse (`platform`, NO people!)
export function buildWoodenTeaBench(H, { x = 0, z = -4.2, seed = 201 } = {}) {
  const print = H.cardOpts(x, z, 1, null, 0.95);
  const w = 1.95;
  const d = 0.68;
  const h = 0.64;
  // Open-legged timber bench face (`mechanisms.md` section 14: cut gap between legs!)
  const facePts = [
    [-w / 2, 0],
    [-w / 2 + 0.24, 0],
    [-w / 2 + 0.28, h - 0.18],
    [w / 2 - 0.28, h - 0.18],
    [w / 2 - 0.24, 0],
    [w / 2, 0],
    [w / 2, h],
    [-w / 2, h],
  ];
  const paintWood = (P) => {
    P.gradient(PALETTE.woodLight, PALETTE.woodDark, 0.5);
    P.felt(0.7);
    P.marks('plank', { color: PALETTE.woodDark, alpha: 0.35, size: 0.18 });
  };
  return platform({
    w,
    d,
    h,
    facePts,
    support: false,
    paper: H.paper,
    seed,
    paints: { face: paintWood, deck: paintWood },
    print,
  });
}

// ---- 9. Curled Sleeping Calico Street Cat on the Warm Stone Quay (C3: cats allowed, NO humans!)
export function makeSleepingQuayCat(seed = 211) {
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      // Warm stone cushion slab base
      g.fillStyle = ink(PALETTE.stoneQuay);
      D.rect(g, -0.52, 0, 1.04, 0.16, 0.06);
      // Curled cream-and-ginger cat body + tail + pointed ears
      g.fillStyle = ink('#f2eadb');
      D.ell(g, 0.04, 0.34, 0.42, 0.26);
      g.fillStyle = ink(PALETTE.lanternOrange);
      D.ell(g, 0.14, 0.4, 0.22, 0.16, 0.25);
      // Cat head with two pointed triangular ears (distinctly feline!)
      g.fillStyle = ink('#f2eadb');
      D.ell(g, -0.26, 0.42, 0.21, 0.19);
      g.fillStyle = ink(PALETTE.woodDark);
      D.poly(g, [
        [-0.4, 0.52],
        [-0.3, 0.54],
        [-0.37, 0.68],
      ]);
      g.fillStyle = ink(PALETTE.lanternOrange);
      D.poly(g, [
        [-0.23, 0.54],
        [-0.12, 0.51],
        [-0.16, 0.68],
      ]);
      // Curled tail wrapping forward
      g.fillStyle = ink(PALETTE.woodDark);
      D.ell(g, 0.36, 0.24, 0.18, 0.1, -0.2);
    },
    { w: 1.2, h: 0.82 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 10. Low Riverbank Reed & Blossom Tuft (`fanCard`, subtle framing at far corners of embankment)
export function makeRiverbankFloraTuft(seed = 221) {
  const r = P2.rng(seed);
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.leafDeep);
      D.ell(g, 0, 0.46, 0.68, 0.38);
      D.rect(g, -0.66, 0.04, 1.32, 0.24, 0.06);
      // Fat tapered reed/leaf blades (width >= 1/5 length per `procedural-art.md`)
      for (const [bx, ang, bh, col] of [
        [-0.36, -0.28, 0.86, PALETTE.leafMid],
        [-0.08, -0.08, 1.02, PALETTE.leafLight],
        [0.2, 0.14, 0.94, PALETTE.leafMid],
        [0.44, 0.32, 0.78, PALETTE.leafDeep],
      ]) {
        g.fillStyle = ink(col);
        D.ell(g, bx, bh * 0.52, 0.16, bh * 0.48, ang);
      }
      for (let i = 0; i < 3; i++) {
        drawBlossom(
          g,
          -0.28 + i * 0.28 + (r() - 0.5) * 0.08,
          0.48 + r() * 0.26,
          0.14,
          ink(PALETTE.bougPale),
          ink(PALETTE.amberCore)
        );
      }
    },
    { w: 2.05, h: 1.55 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 11. Distant Old-Town Rooftop & Garden Sails (`H.stack`, blurred upper-12% background depth)
export function buildOldTownBackdropSails(H) {
  const mkRoofSail = (w, h, wallCol, roofCol, seed) => {
    const r = P2.rng(seed);
    const pts = [[-w / 2, 0], [w / 2, 0]];
    const roofs = 4;
    const segW = w / roofs;
    for (let i = roofs; i >= 0; i--) {
      const rx = -w / 2 + i * segW;
      const eaveY = h * (0.58 + 0.08 * ((i + seed) % 2));
      pts.push([rx, eaveY]);
      if (i > 0) {
        const midX = rx - segW * 0.5;
        const peakY = eaveY + h * (0.28 + r() * 0.12);
        pts.push([midX, peakY]);
      }
    }
    const paint = (P) => {
      P.gradient(wallCol, roofCol, 0.55);
      P.felt(0.6);
      P.layer(rrectPts(-w / 2, h * 0.52, w, h * 0.48, 0.08), roofCol, {
        lip: 0.4,
        depth: 0.5,
      });
    };
    return { pts: snapFoot(pts), paint };
  };

  const backA = mkRoofSail(24, 5.4, '#dfd3a4', '#b47458', 301);
  const backB = mkRoofSail(20, 4.2, '#e8dca8', '#c07e60', 307);
  H.stack(
    0,
    -20.5,
    [
      { pts: backA.pts, paint: backA.paint, d: 0 },
      { pts: backB.pts, paint: backB.paint, d: 2.4, dx: 1.1 },
    ],
    { yaw: 0, res: 0.6 }
  );
}
