// Written for Video Creator V2 using the papercraft library (MIT, commit 30e9aaf).
import * as THREE from 'three';
import * as P2 from 'papercraft/lib/paperkit-2d.js';
import {
  makeCard,
  layeredCard,
  fanCard,
  boxFold,
  prismFold,
} from 'papercraft/lib/paperkit-3d.js';

const D = P2.draw2;
const PI = Math.PI;

// Palette for "Tiệm quà giấy" (Gift Shop):
// warm cream cardstock, blush pink, sage green, soft silver-pearl accents, warm amber showcase & fairy lights.
export const PALETTE = {
  stock: '#faf4ec',
  ground: '#ddd3c5',
  cobbleLight: '#ebe2d4',
  cobbleMid: '#cfc3b3',
  cobbleShade: '#b5a695',
  plazaCream: '#efe7da',
  plazaTrim: '#d7cab9',
  apronBlush: '#dfc0c2',
  creamWall: '#f4ece0',
  creamShade: '#dfd3c2',
  creamStone: '#cfc1ae',
  blushPale: '#f1d4d8',
  blushMid: '#e1adb6',
  blushDeep: '#c48390',
  roseVelvet: '#a96574',
  sagePale: '#bfd2c5',
  sageMid: '#82a390',
  sageDeep: '#4b6e5d',
  sageDark: '#2f493d',
  silverLight: '#eef1f7',
  silverMid: '#c9d0de',
  silverDeep: '#959fb4',
  roofSlate: '#7b8e86',
  roofDeep: '#566962',
  roofRose: '#b9858d',
  woodWarm: '#8b6552',
  woodDark: '#593d30',
  terracotta: '#c7856c',
  amberLight: '#fff2c6',
  amberWarm: '#ffd27d',
  amberDim: '#dfb16a',
  ink: '#43302a',
};

function arcPts(cx, cy, rx, ry, a0, a1, n = 18) {
  const out = [];
  for (let i = 0; i <= n; i++) {
    const a = a0 + ((a1 - a0) * i) / n;
    out.push([cx + Math.cos(a) * rx, cy + Math.sin(a) * ry]);
  }
  return out;
}

function archOutline(cx, y0, w, hRect, archR, n = 22) {
  const hw = w / 2;
  return [
    [cx - hw, y0],
    [cx + hw, y0],
    [cx + hw, y0 + hRect],
    ...arcPts(cx, y0 + hRect, hw, archR, 0, PI, n).slice(1, -1),
    [cx - hw, y0 + hRect],
  ];
}

function rrectPts(x, y, w, h, rad = 0.12) {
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

function drawBlossomCluster(g, cx, cy, rad, petalCol, centerCol) {
  g.fillStyle = petalCol;
  for (let k = 0; k < 5; k++) {
    const a = (k / 5) * PI * 2 + 0.2;
    D.ell(
      g,
      cx + Math.cos(a) * rad * 0.56,
      cy + Math.sin(a) * rad * 0.56,
      rad * 0.44,
      rad * 0.36,
      a
    );
  }
  if (centerCol) {
    g.fillStyle = centerCol;
    D.ell(g, cx, cy, rad * 0.25, rad * 0.25);
  }
}

function drawRibbonGiftBox(g, cx, y0, w, h, boxCol, lidCol, ribbonCol) {
  const lidH = h * 0.24;
  g.fillStyle = boxCol;
  D.rect(g, cx - w / 2, y0, w, h - lidH * 0.5, 0.05);
  g.fillStyle = ribbonCol;
  D.rect(g, cx - w * 0.09, y0, w * 0.18, h, 0.02);
  g.fillStyle = lidCol;
  D.rect(g, cx - w * 0.54, y0 + h - lidH, w * 1.08, lidH, 0.05);
  g.fillStyle = ribbonCol;
  D.rect(g, cx - w * 0.1, y0 + h - lidH, w * 0.2, lidH, 0.02);
  // Two rounded ribbon loops on top of closed lid (no tags, no text)
  D.ell(g, cx - w * 0.17, y0 + h + lidH * 0.28, w * 0.17, lidH * 0.42, -0.38);
  D.ell(g, cx + w * 0.17, y0 + h + lidH * 0.28, w * 0.17, lidH * 0.42, 0.38);
  D.ell(g, cx, y0 + h + lidH * 0.16, w * 0.08, lidH * 0.24);
}

function starPoly(cx, cy, rOuter, rInner, points = 5, rot = PI / 2) {
  const pts = [];
  for (let i = 0; i < points * 2; i++) {
    const r = i % 2 === 0 ? rOuter : rInner;
    const a = rot + (i * PI) / points;
    pts.push([cx + Math.cos(a) * r, cy + Math.sin(a) * r]);
  }
  return pts;
}

// ---- 1. Main Corner Gift Shop (`boxFold` with cut arched showcase & door, recessed display box,
//         EMPTY velvet stands + closed ribbon-tied gift boxes, lean-out striped awning,
//         hanging moon/star sign, and overhead fairy-light garland).
export function buildGiftShopBoutique(H, { x = 0, z = -5.5, seed = 11 } = {}) {
  const W = 10.6;
  const Dp = 6.4;
  const wallH = 7.15;
  const roofH = 2.4;
  const print = H.cardOpts(x, z, 1, null, 1.05);

  // Real cut openings in the front wall:
  // Left-center: large arched showcase window; Right: arched boutique entrance door
  const winCx = -1.55;
  const winY0 = 0.72;
  const winW = 4.45;
  const winRectH = 1.92;
  const winArchR = 1.24;
  const showcaseHole = archOutline(winCx, winY0, winW, winRectH, winArchR, 24);

  const doorCx = 3.05;
  const doorY0 = 0.06;
  const doorW = 1.95;
  const doorRectH = 2.58;
  const doorArchR = 0.84;
  const doorHole = archOutline(doorCx, doorY0, doorW, doorRectH, doorArchR, 18);

  const paintFront = (P) => {
    const { r } = P;
    P.gradient(PALETTE.creamWall, PALETTE.creamShade, 0.45);
    P.felt(0.75);

    // Sage-green wainscoted lower plinth & corner quoins
    P.layer(rrectPts(-W / 2 - 0.05, 0, W + 0.1, 0.88, 0.04), PALETTE.sageMid, {
      rim: 0.5,
      depth: 0.9,
    });
    P.layer(
      (g) => {
        for (const qy of [1.05, 2.05, 3.05, 4.05, 5.05]) {
          const qw = qy % 2 > 0.5 ? 0.62 : 0.44;
          D.rect(g, -W / 2, qy, qw, 0.72, 0.06);
          D.rect(g, W / 2 - qw, qy, qw, 0.72, 0.06);
        }
      },
      PALETTE.creamStone,
      { lip: 0.75, shadow: 0.7, depth: 0.8 }
    );

    // Moulded sage & blush arch surrounds around the cut showcase window and door
    const winOuter = archOutline(winCx, winY0 - 0.18, winW + 0.64, winRectH + 0.18, winArchR + 0.32, 26);
    P.layer(winOuter, PALETTE.sageDeep, { lip: 0.9, shadow: 0.9, depth: 1.05 });
    const winMid = archOutline(winCx, winY0 - 0.08, winW + 0.3, winRectH + 0.08, winArchR + 0.15, 24);
    P.layer(winMid, PALETTE.silverLight, { lip: 0.8, shadow: 0.5, depth: 0.75 });
    // Sill ledge under showcase
    P.layer(rrectPts(winCx - winW / 2 - 0.42, winY0 - 0.34, winW + 0.84, 0.28, 0.08), PALETTE.blushMid, {
      lip: 0.9,
      shadow: 1.0,
      depth: 1.1,
    });

    const doorOuter = archOutline(doorCx, 0, doorW + 0.54, doorRectH, doorArchR + 0.26, 20);
    P.layer(doorOuter, PALETTE.sageDeep, { lip: 0.85, shadow: 0.85, depth: 1.0 });

    // Decorative blank cornice frieze band with scalloped blush & silver medallions (NO text, NO letters, NO symbols)
    P.layer(rrectPts(-W / 2 + 0.45, 6.38, W - 0.9, 0.56, 0.1), PALETTE.blushPale, {
      rim: 0.6,
      shadow: 0.85,
      depth: 0.9,
    });
    P.layer(
      (g) => {
        for (let mx = -4.1; mx <= 4.15; mx += 1.03) {
          D.ell(g, mx, 6.66, 0.21, 0.16);
        }
      },
      PALETTE.silverMid,
      { lip: 0.8, shadow: 0.6, depth: 0.65 }
    );

    // Three upper boutique windows above the awning line (softer warm glow than the main showcase below)
    for (const ux of [-2.85, 0.35, 3.1]) {
      const uw = 1.24;
      const uh = 1.04;
      const uy = 5.14;
      // Shutters
      P.layer(
        (g) => {
          D.rect(g, ux - uw / 2 - 0.36, uy, 0.32, uh, 0.05);
          D.rect(g, ux + uw / 2 + 0.04, uy, 0.32, uh, 0.05);
        },
        PALETTE.sageMid,
        { lip: 0.75, shadow: 0.8, depth: 0.8 }
      );
      // Window frame
      P.layer(rrectPts(ux - uw / 2 - 0.07, uy - 0.06, uw + 0.14, uh + 0.12, 0.08), PALETTE.creamWall, {
        lip: 0.85,
        shadow: 0.85,
        depth: 0.9,
      });
      // Warm lit window panes (softer upstairs glow so ground-floor showcase is brightest at night)
      const panePts = [
        [ux - uw * 0.42, uy + 0.06, uw * 0.38, uh * 0.41],
        [ux + uw * 0.04, uy + 0.06, uw * 0.38, uh * 0.41],
        [ux - uw * 0.42, uy + uh * 0.53, uw * 0.38, uh * 0.39],
        [ux + uw * 0.04, uy + uh * 0.53, uw * 0.38, uh * 0.39],
      ];
      P.layer(
        (g) => {
          for (const [px0, py0, pw, ph] of panePts) D.rect(g, px0, py0, pw, ph, 0.03);
        },
        PALETTE.amberDim,
        { lip: 0, shadow: 0.4, depth: 0.5 }
      );
      P.glow((g) => {
        g.fillStyle = 'rgba(255, 232, 185, 0.48)';
        for (const [px0, py0, pw, ph] of panePts) D.rect(g, px0, py0, pw, ph, 0.03);
      });
      // Mini window flower box
      P.layer(rrectPts(ux - uw * 0.56, uy - 0.24, uw * 1.12, 0.24, 0.06), PALETTE.terracotta, {
        lip: 0.8,
        shadow: 0.9,
        depth: 0.9,
      });
      P.layer(
        (g) => {
          for (let fx = ux - uw * 0.42; fx <= ux + uw * 0.44; fx += 0.34) {
            drawBlossomCluster(
              g,
              fx,
              uy - 0.01 + (r() - 0.5) * 0.05,
              0.16,
              r() < 0.5 ? PALETTE.blushPale : PALETTE.silverLight,
              PALETTE.amberLight
            );
          }
        },
        PALETTE.blushPale,
        { lip: 0.6, shadow: 0.5, depth: 0.6 }
      );
    }

    // Climbing sage ivy vine up the left facade pillar with blush blossoms
    P.layer(
      (g) => {
        for (let vy = 0.9; vy <= 5.1; vy += 0.42) {
          const vx = -4.55 + Math.sin(vy * 1.2) * 0.24;
          P2.fillLeaf(g, vx, vy, 0.44, 0.5 + Math.sin(vy) * 0.4);
          P2.fillLeaf(g, vx + 0.24, vy + 0.18, 0.38, -0.4);
        }
      },
      PALETTE.sageDeep,
      { lip: 0.75, shadow: 0.75, depth: 0.8 }
    );
    P.innerShade(PALETTE.woodDark, { alpha: 0.22, blurPx: 12 });
  };

  const paintGable = (P) => {
    const { box } = P;
    const gx0 = box.x0;
    const gw = box.w;
    const midX = gx0 + gw * 0.5;
    P.gradient(PALETTE.creamWall, PALETTE.creamStone, 0.6);
    P.felt(0.75);

    P.layer(rrectPts(gx0 - 0.05, 0, gw + 0.1, 0.88, 0.04), PALETTE.sageMid, {
      rim: 0.4,
      depth: 0.85,
    });

    // Cozy side boutique round attic oculus + arched display window (glowing warm panes)
    for (const wy of [1.65, 4.15]) {
      const ww = 1.45;
      const wh = 1.4;
      P.layer(rrectPts(midX - ww / 2 - 0.28, wy, 0.24, wh, 0.04), PALETTE.sageMid, { depth: 0.75 });
      P.layer(rrectPts(midX + ww / 2 + 0.04, wy, 0.24, wh, 0.04), PALETTE.sageMid, { depth: 0.75 });
      P.layer(rrectPts(midX - ww / 2 - 0.07, wy - 0.07, ww + 0.14, wh + 0.14, 0.08), PALETTE.creamWall, {
        depth: 0.85,
      });
      const panes = [
        [midX - ww * 0.42, wy + 0.07, ww * 0.38, wh * 0.4],
        [midX + ww * 0.04, wy + 0.07, ww * 0.38, wh * 0.4],
        [midX - ww * 0.42, wy + wh * 0.54, ww * 0.38, wh * 0.38],
        [midX + ww * 0.04, wy + wh * 0.54, ww * 0.38, wh * 0.38],
      ];
      P.layer(
        (g) => {
          for (const [px0, py0, pw, ph] of panes) D.rect(g, px0, py0, pw, ph, 0.03);
        },
        PALETTE.amberWarm,
        { lip: 0, shadow: 0.4, depth: 0.5 }
      );
      P.glow((g) => {
        g.fillStyle = '#ffffff';
        for (const [px0, py0, pw, ph] of panes) D.rect(g, px0, py0, pw, ph, 0.03);
      });
    }
    // Gable round attic bullseye window
    P.layer(
      (g) => {
        D.ell(g, midX, wallH + roofH * 0.44, 0.58, 0.58);
      },
      PALETTE.sageDeep,
      { depth: 0.8 }
    );
    P.layer(
      (g) => {
        D.ell(g, midX, wallH + roofH * 0.44, 0.42, 0.42);
      },
      PALETTE.amberWarm,
      { lip: 0, depth: 0.5 }
    );
    P.glow((g) => {
      g.fillStyle = '#ffffff';
      D.ell(g, midX, wallH + roofH * 0.44, 0.4, 0.4);
    });
    P.innerShade(PALETTE.woodDark, { alpha: 0.26, blurPx: 12 });
  };

  const paintRoof = (P) => {
    P.gradient(PALETTE.roofSlate, PALETTE.roofDeep, 0.5);
    P.felt(0.7);
    P2.scallopTiles(P, P.box, {
      color: PALETTE.roofSlate,
      rows: 7,
      tones: [PALETTE.roofSlate, PALETTE.sageMid, PALETTE.roofDeep, PALETTE.silverMid],
    });
    P.innerShade(PALETTE.ink, { alpha: 0.24, blurPx: 10 });
  };

  const shop = boxFold({
    w: W,
    d: Dp,
    wallH,
    roofH,
    overhang: 0.38,
    paper: H.paper,
    seed,
    paints: { front: paintFront, gable: paintGable, roof: paintRoof },
    holes: { front: [showcaseHole, doorHole] },
    print,
  });

  const frontPart = shop.userData.parts.front;

  // ---- Shallow recessed display box behind the arched showcase opening (`z < 0` on `frontPart`):
  // 1) Illuminated warm interior backdrop card (`z = -0.62`, full `P.glow`) so at night the showcase
  //    is the brightest region of the entire frame!
  const backW = winW + 0.55;
  const backH = winRectH + winArchR + 0.55;
  const showcaseBackPts = rrectPts(-backW / 2, 0, backW, backH, 0.14);
  const showcaseBack = makeCard(showcaseBackPts, {
    ...print,
    seed: seed + 31,
    pxPerUnit: 48,
    paint: (P) => {
      P.gradient(PALETTE.amberLight, PALETTE.amberWarm, 0.25);
      P.felt(0.5);
      // Soft pleated cream-blush curtain drapes on far left/right edges of showcase interior
      P.layer(
        (g) => {
          D.rect(g, -backW / 2, 0, 0.52, backH, 0.04);
          D.rect(g, backW / 2 - 0.52, 0, 0.52, backH, 0.04);
        },
        PALETTE.blushMid,
        { lip: 0.7, shadow: 0.6, depth: 0.7 }
      );
      // Warm interior shelf floor line
      P.layer(rrectPts(-backW / 2, 0, backW, 0.38, 0.03), PALETTE.creamWall, {
        lip: 0.7,
        depth: 0.6,
      });
      // Emissive glow over the whole warm interior backdrop so showcase shines brightest at night
      P.glow((g) => {
        g.fillStyle = '#ffffff';
        D.rect(g, -backW / 2 + 0.35, 0.25, backW - 0.7, backH - 0.35, 0.08);
      });
    },
  });
  showcaseBack.position.set(winCx, winY0 - 0.16, -0.62);
  frontPart.add(showcaseBack);

  // 2) Showcase display contents card (`z = -0.32`, between cut arch and glowing backdrop):
  //    EMPTY velvet necklace/bust display stands (rose-blush & sage velvet forms, 100% bare,
  //    zero rings/chains/beads/hooks!) + stack of closed gift boxes tied with bows!
  const displayW = winW - 0.18;
  const displayH = 2.65;
  const [displayPts, displayPaint] = P2.drawnPiece(
    (g, ink) => {
      // Continuous wooden velvet-topped shelf plinth spanning bottom so all items form ONE connected cut
      g.fillStyle = ink(PALETTE.woodWarm);
      D.rect(g, -displayW / 2, 0, displayW, 0.34, 0.05);
      g.fillStyle = ink(PALETTE.creamWall);
      D.rect(g, -displayW / 2 + 0.08, 0.22, displayW - 0.16, 0.16, 0.04);

      // Left-center: Tall EMPTY rose-velvet bust stand (clean bare bust silhouette on wooden pedestal, NO jewelry)
      const bx = -1.18;
      g.fillStyle = ink(PALETTE.woodDark);
      D.rect(g, bx - 0.32, 0.3, 0.64, 0.2, 0.04);
      D.rect(g, bx - 0.13, 0.46, 0.26, 0.28, 0.04);
      g.fillStyle = ink(PALETTE.roseVelvet);
      // Bare velvet shoulder block & smooth bare neck form (no lines, no loops, no round dots)
      D.poly(g, [
        [bx - 0.56, 0.92],
        [bx - 0.28, 0.68],
        [bx + 0.28, 0.68],
        [bx + 0.56, 0.92],
        [bx + 0.42, 1.48],
        [bx + 0.2, 1.62],
        [bx + 0.18, 1.98],
        [bx - 0.18, 1.98],
        [bx - 0.2, 1.62],
        [bx - 0.42, 1.48],
      ]);

      // Center: Low EMPTY sage-velvet cushion pad on tilted riser (completely bare smooth pad)
      const cx = -0.15;
      g.fillStyle = ink(PALETTE.woodDark);
      D.rect(g, cx - 0.42, 0.3, 0.84, 0.18, 0.04);
      g.fillStyle = ink(PALETTE.sageDeep);
      D.rect(g, cx - 0.38, 0.44, 0.76, 0.44, 0.14);

      // Right: Stack of 3 closed gift boxes tied with silver & blush ribbon bows (closed lids, no tags)
      drawRibbonGiftBox(
        g,
        1.02,
        0.32,
        1.26,
        0.72,
        ink(PALETTE.blushMid),
        ink(PALETTE.blushPale),
        ink(PALETTE.silverLight)
      );
      drawRibbonGiftBox(
        g,
        0.98,
        1.02,
        0.94,
        0.58,
        ink(PALETTE.creamWall),
        ink(PALETTE.silverLight),
        ink(PALETTE.blushDeep)
      );
      drawRibbonGiftBox(
        g,
        1.02,
        1.58,
        0.66,
        0.46,
        ink(PALETTE.sagePale),
        ink(PALETTE.creamWall),
        ink(PALETTE.silverLight)
      );
    },
    { w: displayW + 0.3, h: displayH }
  );
  const showcaseItems = makeCard(displayPts, {
    ...print,
    seed: seed + 37,
    pxPerUnit: 52,
    paint: (P) => {
      displayPaint(P);
      // Gentle self-illumination on the showcase display pieces so they read warmly under night glass too
      P.glow((g) => {
        g.fillStyle = 'rgba(255, 236, 195, 0.42)';
        D.rect(g, -displayW / 2, 0, displayW, displayH);
      });
    },
  });
  showcaseItems.position.set(winCx, winY0 - 0.02, -0.31);
  frontPart.add(showcaseItems);

  // ---- Recessed boutique door card behind `doorHole` (`z = -0.24`): sage wood panels + glowing arched fanlight
  const doorCardW = doorW + 0.36;
  const doorCardH = doorRectH + doorArchR + 0.25;
  const doorInner = makeCard(rrectPts(-doorCardW / 2, 0, doorCardW, doorCardH, 0.08), {
    ...print,
    seed: seed + 43,
    pxPerUnit: 46,
    paint: (P) => {
      P.gradient(PALETTE.sageMid, PALETTE.sageDeep, 0.4);
      P.felt(0.7);
      // Lower wooden panels
      P.layer(rrectPts(-0.68, 0.22, 0.58, 1.05, 0.05), PALETTE.sageDark, { lip: 0.7, depth: 0.75 });
      P.layer(rrectPts(0.1, 0.22, 0.58, 1.05, 0.05), PALETTE.sageDark, { lip: 0.7, depth: 0.75 });
      // Upper glazed door panes + arched fanlight (warm glowing glass, NO "OPEN" sign!)
      const glassArch = archOutline(0, 1.48, 1.42, 0.95, 0.64, 18);
      P.layer(glassArch, PALETTE.amberWarm, { lip: 0.4, shadow: 0.5, depth: 0.6 });
      P.glow((g) => {
        g.fillStyle = 'rgba(255, 228, 178, 0.58)';
        g.beginPath();
        glassArch.forEach(([gx, gy], idx) => (idx ? g.lineTo(gx, gy) : g.moveTo(gx, gy)));
        g.closePath();
        g.fill();
      });
      // Mullion bars over door glass
      P.layer(
        (g) => {
          D.rect(g, -0.05, 1.46, 0.1, 1.62, 0.02);
          D.rect(g, -0.74, 2.02, 1.48, 0.1, 0.02);
        },
        PALETTE.creamWall,
        { lip: 0.7, depth: 0.6 }
      );
    },
  });
  doorInner.position.set(doorCx, 0, -0.24);
  frontPart.add(doorInner);

  // ---- Striped lean-out awning (`mechanisms.md` section 10: folds flat against facade at p = 0,
  //      leans out over the showcase & door toward +Z while keeping the showcase arch unobstructed from 44.5 deg!)
  const awningW = W - 0.7;
  const awningSlopeL = 0.96;
  const awningPivot = new THREE.Group();
  awningPivot.position.set(0, 4.86, 0.14);

  // Scalloped front edge at y = -awningSlopeL, straight top fold on y = 0
  const scallops = 11;
  const sw = awningW / scallops;
  const awningPts = [[-awningW / 2, 0], [awningW / 2, 0]];
  for (let i = scallops; i >= 0; i--) {
    const sx = -awningW / 2 + i * sw;
    if (i < scallops) {
      for (let s = 1; s <= 5; s++) {
        const t = s / 6;
        const cx = sx + sw * (1 - t);
        const dip = Math.sin(t * PI) * 0.22;
        awningPts.push([cx, -awningSlopeL - dip]);
      }
    }
    awningPts.push([sx, -awningSlopeL]);
  }

  const awningCard = makeCard(awningPts, {
    ...print,
    seed: seed + 51,
    pxPerUnit: 48,
    folds: ['top'],
    paint: (P) => {
      P.fill(PALETTE.creamWall);
      P.felt(0.65);
      // Alternating blush-pink & warm-cream stripes
      P.layer(
        (g) => {
          for (let i = 0; i < scallops; i += 2) {
            D.rect(g, -awningW / 2 + i * sw, -awningSlopeL - 0.3, sw * 0.98, awningSlopeL + 0.35, 0.02);
          }
        },
        PALETTE.blushMid,
        { lip: 0.55, shadow: 0.45, depth: 0.65 }
      );
      // Sage trim band just above the scalloped valence
      P.layer(rrectPts(-awningW / 2 - 0.05, -awningSlopeL + 0.06, awningW + 0.1, 0.16, 0.03), PALETTE.sageDeep, {
        lip: 0.6,
        depth: 0.6,
      });
      P.innerShade(PALETTE.woodDark, { alpha: 0.2, blurPx: 8 });
    },
  });
  awningPivot.add(awningCard);
  frontPart.add(awningPivot);

  // ---- Overhead string of fairy lights (`dây đèn căng theo mái hiên`, `H.glowing` bulbs on visible dark cord)
  const stringW = awningW + 0.3;
  const [fairyPts, fairyPaint] = P2.drawnPiece(
    (g, ink) => {
      // Top mounting strip along the awning eave so all swags & bulbs form ONE connected cut (all y >= 0.06)
      g.fillStyle = ink(PALETTE.sageDark);
      D.rect(g, -stringW / 2, 0.78, stringW, 0.14, 0.04);
      const bays = 3;
      const bayW = stringW / bays;
      for (let b = 0; b < bays; b++) {
        const x0 = -stringW / 2 + b * bayW;
        for (let k = 0; k <= 24; k++) {
          const t = k / 24;
          const bx = x0 + t * bayW;
          const sag = Math.sin(t * PI) * 0.32;
          const by = 0.78 - sag;
          g.fillStyle = ink(PALETTE.woodDark);
          D.ell(g, bx, by, 0.1, 0.065);
          if (k > 1 && k < 23 && k % 4 === 2) {
            g.fillStyle = ink(PALETTE.sageDark);
            D.rect(g, bx - 0.055, by - 0.11, 0.11, 0.12, 0.02);
            g.fillStyle = ink(PALETTE.amberLight);
            D.ell(g, bx, by - 0.2, 0.13, 0.16);
          }
        }
      }
    },
    { w: stringW + 0.4, h: 1.0 }
  );
  const fairyCard = makeCard(fairyPts, {
    ...print,
    seed: seed + 59,
    pxPerUnit: 50,
    folds: ['top'],
    paint: (P) => {
      fairyPaint(P);
      P.glow((g) => {
        g.fillStyle = '#ffffff';
        const bays = 3;
        const bayW = stringW / bays;
        for (let b = 0; b < bays; b++) {
          const x0 = -stringW / 2 + b * bayW;
          for (let k = 2; k < 23; k += 4) {
            const t = k / 24;
            const bx = x0 + t * bayW;
            const by = 0.78 - Math.sin(t * PI) * 0.32;
            D.ell(g, bx, by - 0.2, 0.14, 0.17);
          }
        }
      });
    },
  });
  // Hang fairy-light garland along the front edge of the awning (`y = -awningSlopeL`)
  const fairyHolder = new THREE.Group();
  fairyHolder.position.set(0, -awningSlopeL + 0.08, 0.09);
  fairyCard.position.set(0, -0.9, 0);
  fairyHolder.add(fairyCard);
  awningPivot.add(fairyHolder);

  // ---- Hanging crescent-moon & star boutique sign (`biển treo hình trăng/sao, không chữ`)
  //      Mounted on a wrought-sage bracket arm on the left corner pillar so it stays prominent in 9:16!
  const signPivot = new THREE.Group();
  signPivot.position.set(-W / 2 + 0.18, 4.78, 0.32);
  const [signPts, signPaint] = P2.drawnPiece(
    (g, ink) => {
      // Bracket bar & scrolled brace attached at x = 0..1.55 (shifted in drawing space)
      g.fillStyle = ink(PALETTE.sageDark);
      D.rect(g, -0.78, 1.38, 1.62, 0.16, 0.05);
      D.poly(g, [
        [0.52, 1.42],
        [0.82, 1.42],
        [0.82, 0.92],
      ]);
      // Two short fat hanger straps holding the round plaque
      D.rect(g, -0.46, 1.04, 0.14, 0.4, 0.03);
      D.rect(g, 0.22, 1.04, 0.14, 0.4, 0.03);

      // Scalloped blush-and-sage medallion plaque (pure decorative shapes: crescent moon + star, ZERO text!)
      const scx = -0.12;
      const scy = 0.64;
      g.fillStyle = ink(PALETTE.sageDeep);
      D.ell(g, scx, scy, 0.64, 0.62);
      g.fillStyle = ink(PALETTE.blushPale);
      D.ell(g, scx, scy, 0.53, 0.51);
      g.fillStyle = ink(PALETTE.sageDark);
      D.ell(g, scx, scy, 0.43, 0.41);

      // Silver-cream crescent moon inside plaque (large circle minus darker inner offset circle)
      g.fillStyle = ink(PALETTE.silverLight);
      D.ell(g, scx - 0.05, scy + 0.01, 0.28, 0.28);
      g.fillStyle = ink(PALETTE.sageDark);
      D.ell(g, scx + 0.07, scy + 0.05, 0.22, 0.22);

      // Warm 5-point paper star beside the crescent moon
      g.fillStyle = ink(PALETTE.amberLight);
      D.poly(g, starPoly(scx + 0.15, scy + 0.07, 0.14, 0.068, 5, PI / 2));
    },
    { w: 1.9, h: 1.7 }
  );
  const signCard = makeCard(signPts, {
    ...print,
    seed: seed + 67,
    pxPerUnit: 54,
    back: 'mirror',
    paint: (P) => {
      signPaint(P);
      // Soft emblem glow on the moon & star at dusk/night
      P.glow((g) => {
        g.fillStyle = 'rgba(255, 240, 200, 0.65)';
        D.ell(g, -0.17, 0.65, 0.26, 0.26);
      });
    },
  });
  signCard.position.set(-0.78, -1.42, 0);
  signPivot.add(signCard);
  frontPart.add(signPivot);

  // Rooftop brick-and-cream chimney riding `shop.userData.ridge`
  const chimPts = rrectPts(-0.48, 0, 0.96, 1.35, 0.08);
  const chim = makeCard(chimPts, {
    ...print,
    seed: seed + 73,
    paint: (P) => {
      P.gradient(PALETTE.creamWall, PALETTE.creamStone, 0.4);
      P.felt(0.7);
      P.marks('brick', { color: PALETTE.woodWarm, alpha: 0.35, size: 0.18 });
      P.layer(rrectPts(-0.54, 1.08, 1.08, 0.24, 0.05), PALETTE.blushDeep, { lip: 0.8, depth: 0.8 });
    },
  });
  chim.position.set(2.4, -0.25, 0);
  shop.userData.ridge.add(chim);

  // Chain our lean-out awning & sign fold animation onto `boxFold`'s `userData.follow(p)`
  const origFollow = shop.userData.follow;
  const sm = (a, b, v) => {
    const t = Math.min(1, Math.max(0, (v - a) / (b - a)));
    return t * t * (3 - 2 * t);
  };
  shop.userData.follow = (p) => {
    if (origFollow) origFollow(p);
    const ka = sm(0.42, 0.96, p);
    // Right-hand rotation around +X: negative angle swings -Y forward toward +Z (over the sidewalk!)
    awningPivot.rotation.x = -0.84 * ka;
    fairyHolder.rotation.x = 0.84 * ka; // hangs plumb vertically under the front edge of the awning!
    signPivot.rotation.y = -0.32 * ka; // swings gently forward off the corner pillar
  };
  shop.userData.follow(1);
  shop.userData.signPivot = signPivot;

  H.glowing(shop);
  return shop;
}

// ---- 2. Quiet neighboring pastel side building (`prismFold` stepping back beside the gift shop)
export function buildNeighborTownhouse(H, { x = -8.5, z = -9.5, w = 5.4, d = 4.6, h = 5.6, seed = 21 } = {}) {
  const print = H.cardOpts(x, z, 1, null, 0.9);
  const fp = [
    [-w / 2, 0],
    [w / 2, 0],
    [w / 2, -d],
    [-w / 2, -d],
  ];
  const paintWall = (P) => {
    const { box } = P;
    P.gradient(PALETTE.blushPale, PALETTE.creamShade, 0.5);
    P.felt(0.7);
    P.layer(rrectPts(box.x0 - 0.05, 0, box.w + 0.1, 0.78, 0.03), PALETTE.sageDeep, { depth: 0.75 });
    for (const wy of [1.45, 3.45]) {
      for (let wx = box.x0 + 1.05; wx <= box.x1 - 1.05; wx += 1.75) {
        P.layer(rrectPts(wx - 0.48, wy - 0.06, 0.96, 1.18, 0.06), PALETTE.creamWall, { depth: 0.75 });
        P.layer(rrectPts(wx - 0.36, wy + 0.06, 0.72, 0.94, 0.04), PALETTE.amberDim, { lip: 0, depth: 0.45 });
        P.glow((g) => {
          g.fillStyle = 'rgba(255, 228, 178, 0.38)';
          D.rect(g, wx - 0.34, wy + 0.08, 0.68, 0.9, 0.03);
        });
      }
    }
    P.innerShade(PALETTE.woodDark, { alpha: 0.24, blurPx: 10 });
  };
  const paintRoof = (P) => {
    P.gradient(PALETTE.roofRose, PALETTE.blushDeep, 0.5);
    P.felt(0.65);
    P.marks('scallop', { color: PALETTE.creamWall, alpha: 0.35, size: 0.14 });
  };
  const node = prismFold(fp, {
    h,
    roof: 'pyramid',
    roofH: 1.75,
    paper: H.paper,
    seed,
    paints: { wall: paintWall, roof: paintRoof },
    print,
  });
  H.glowing(node);
  return node;
}

// ---- 3. Wrought-sage streetlamp post with warm glowing paper lantern head (`crossCard` + `H.glowing`)
export function makeCornerStreetLamp(seed = 31) {
  const [pts, paintBase] = P2.drawnPiece(
    (g, ink) => {
      // Stepped stone & sage base
      g.fillStyle = ink(PALETTE.sageDark);
      D.rect(g, -0.44, 0, 0.88, 0.34, 0.07);
      D.rect(g, -0.3, 0.3, 0.6, 0.36, 0.06);
      // Tapered post
      g.fillStyle = ink(PALETTE.sageDeep);
      D.rect(g, -0.14, 0.6, 0.28, 2.35, 0.06);
      D.rect(g, -0.26, 2.84, 0.52, 0.18, 0.05);
      // Lantern housing + glowing panes + finial cap
      g.fillStyle = ink(PALETTE.sageDark);
      D.poly(g, [
        [-0.36, 3.0],
        [0.36, 3.0],
        [0.46, 3.74],
        [-0.46, 3.74],
      ]);
      g.fillStyle = ink(PALETTE.amberLight);
      D.poly(g, [
        [-0.24, 3.1],
        [0.24, 3.1],
        [0.32, 3.64],
        [-0.32, 3.64],
      ]);
      // Scalloped roof cap
      g.fillStyle = ink(PALETTE.blushDeep);
      D.poly(g, [
        [-0.56, 3.72],
        [0.56, 3.72],
        [0.18, 4.08],
        [-0.18, 4.08],
      ]);
      g.fillStyle = ink(PALETTE.silverLight);
      D.ell(g, 0, 4.14, 0.13, 0.13);
    },
    { w: 1.35, h: 4.35 }
  );
  const paint = (P) => {
    paintBase(P);
    P.glow((g) => {
      g.fillStyle = '#ffffff';
      D.poly(g, [
        [-0.24, 3.1],
        [0.24, 3.1],
        [0.32, 3.64],
        [-0.32, 3.64],
      ]);
    });
  };
  return { pts: snapFoot(pts), paint };
}

// ---- 4. Overhead fairy-light festoon post-to-shop garland card (`H.glowing`, clearly high above street)
export function makeStreetFairySpan(seed = 37, spanW = 4.6) {
  const [pts, paintBase] = P2.drawnPiece(
    (g, ink) => {
      // Two end posts so the overhead light string stands cleanly on y = 0 as one connected cut
      g.fillStyle = ink(PALETTE.sageDark);
      D.rect(g, -spanW / 2 - 0.16, 0, 0.3, 3.45, 0.06);
      D.rect(g, spanW / 2 - 0.14, 0, 0.3, 3.45, 0.06);
      for (let i = 0; i <= 32; i++) {
        const t = i / 32;
        const lx = -spanW / 2 + t * spanW;
        const ly = 3.32 - Math.sin(t * PI) * 0.46;
        g.fillStyle = ink(PALETTE.woodDark);
        D.ell(g, lx, ly, 0.13, 0.075);
        if (i > 2 && i < 30 && i % 5 === 1) {
          g.fillStyle = ink(PALETTE.blushMid);
          D.poly(g, [
            [lx - 0.12, ly - 0.02],
            [lx + 0.12, ly - 0.02],
            [lx, ly - 0.24],
          ]);
          g.fillStyle = ink(PALETTE.amberLight);
          D.ell(g, lx, ly - 0.28, 0.14, 0.17);
        }
      }
    },
    { w: spanW + 0.6, h: 3.65 }
  );
  const paint = (P) => {
    paintBase(P);
    P.glow((g) => {
      g.fillStyle = '#ffffff';
      for (let i = 6; i < 30; i += 5) {
        const t = i / 32;
        const lx = -spanW / 2 + t * spanW;
        const ly = 3.32 - Math.sin(t * PI) * 0.46;
        D.ell(g, lx, ly - 0.28, 0.15, 0.18);
      }
    });
  };
  return { pts: snapFoot(pts), paint };
}

// ---- 5. Potted boutique olive/topiary tree in striped ceramic planter (`crossCard`)
export function makePottedBoutiqueTree(seed = 41) {
  const r = P2.rng(seed);
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      // Terracotta & cream-striped planter pot on flat base
      g.fillStyle = ink(PALETTE.terracotta);
      D.poly(g, [
        [-0.54, 0],
        [0.54, 0],
        [0.68, 0.92],
        [-0.68, 0.92],
      ]);
      g.fillStyle = ink(PALETTE.creamWall);
      D.rect(g, -0.63, 0.42, 1.26, 0.18, 0.04);
      g.fillStyle = ink(PALETTE.blushMid);
      D.rect(g, -0.74, 0.86, 1.48, 0.22, 0.07);
      // Woody stem
      g.fillStyle = ink(PALETTE.woodWarm);
      D.rect(g, -0.15, 1.02, 0.3, 0.92, 0.06);
      // Lush rounded sage topiary crown with blush & pearl blossoms
      g.fillStyle = ink(PALETTE.sageDeep);
      D.ell(g, 0, 2.52, 1.08, 0.94);
      D.ell(g, -0.58, 2.32, 0.62, 0.56);
      D.ell(g, 0.58, 2.34, 0.62, 0.56);
      D.ell(g, 0, 3.05, 0.68, 0.54);
      g.fillStyle = ink(PALETTE.sageMid);
      D.ell(g, -0.18, 2.66, 0.76, 0.64);
      for (let i = 0; i < 8; i++) {
        const a = (i / 8) * PI * 2 + r() * 0.3;
        const rad = 0.25 + r() * 0.55;
        drawBlossomCluster(
          g,
          Math.cos(a) * rad,
          2.55 + Math.sin(a) * rad * 0.78,
          0.19,
          i % 2 === 0 ? ink(PALETTE.blushPale) : ink(PALETTE.silverLight),
          ink(PALETTE.amberLight)
        );
      }
    },
    { w: 2.65, h: 3.75 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 6. Sidewalk gift-box display table (closed boxes tied with ribbons on a sage table — NO labels, NO jewelry)
export function makeGiftParcelTable(seed = 53) {
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      // Chunky sage display table with lower shelf so legs + shelf form one sturdy connected cut
      g.fillStyle = ink(PALETTE.sageDark);
      D.rect(g, -1.12, 0, 0.26, 0.96, 0.05);
      D.rect(g, 0.86, 0, 0.26, 0.96, 0.05);
      D.rect(g, -1.12, 0.22, 2.24, 0.18, 0.04);
      g.fillStyle = ink(PALETTE.creamWall);
      D.rect(g, -1.26, 0.9, 2.52, 0.22, 0.07);
      // Scalloped blush table runner cloth
      g.fillStyle = ink(PALETTE.blushPale);
      D.rect(g, -0.92, 0.76, 1.84, 0.34, 0.08);

      // Closed wrapped gift boxes with ribbon bows on top and on lower shelf
      drawRibbonGiftBox(
        g,
        -0.46,
        1.1,
        0.92,
        0.66,
        ink(PALETTE.blushMid),
        ink(PALETTE.creamWall),
        ink(PALETTE.silverLight)
      );
      drawRibbonGiftBox(
        g,
        -0.44,
        1.74,
        0.64,
        0.48,
        ink(PALETTE.silverLight),
        ink(PALETTE.blushPale),
        ink(PALETTE.blushDeep)
      );
      drawRibbonGiftBox(
        g,
        0.54,
        1.1,
        0.78,
        0.58,
        ink(PALETTE.sagePale),
        ink(PALETTE.creamWall),
        ink(PALETTE.blushMid)
      );
      drawRibbonGiftBox(
        g,
        0.02,
        0.38,
        0.84,
        0.48,
        ink(PALETTE.creamWall),
        ink(PALETTE.blushMid),
        ink(PALETTE.sageDeep)
      );
    },
    { w: 2.75, h: 2.55 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 7. Stepped flower-pot rack outside shop corner (pure plants & blossoms, NO price cards!)
export function makeFlowerPotStand(seed = 61) {
  const r = P2.rng(seed);
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      // Two-step wooden rack
      g.fillStyle = ink(PALETTE.woodWarm);
      D.rect(g, -1.15, 0, 2.3, 0.42, 0.06);
      D.rect(g, -0.92, 0.38, 1.84, 0.44, 0.06);

      // 3 lower pots + 2 upper pots with lush sage leaves & blush/white blossoms
      const pots = [
        [-0.72, 0.4, PALETTE.terracotta, PALETTE.blushPale],
        [0, 0.4, PALETTE.sageMid, PALETTE.silverLight],
        [0.72, 0.4, PALETTE.blushDeep, PALETTE.blushPale],
        [-0.42, 0.8, PALETTE.creamWall, PALETTE.blushMid],
        [0.42, 0.8, PALETTE.terracotta, PALETTE.silverLight],
      ];
      for (const [px, py, pcol, fcol] of pots) {
        g.fillStyle = ink(pcol);
        D.poly(g, [
          [px - 0.24, py],
          [px + 0.24, py],
          [px + 0.3, py + 0.38],
          [px - 0.3, py + 0.38],
        ]);
        g.fillStyle = ink(PALETTE.sageDeep);
        D.ell(g, px, py + 0.56, 0.34, 0.26);
        drawBlossomCluster(
          g,
          px + (r() - 0.5) * 0.08,
          py + 0.66,
          0.18,
          ink(fcol),
          ink(PALETTE.amberLight)
        );
      }
    },
    { w: 2.55, h: 1.85 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 8. Boutique sidewalk bench (`layeredCard` in cream & sage ironwork)
export function buildBoutiqueBench(H, { x = 0, z = 0, seed = 71 } = {}) {
  const print = H.cardOpts(x, z, 1, null, 1.0);
  const [frontPts, frontPaint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.sageDark);
      D.rect(g, -1.18, 0, 0.24, 0.68, 0.05);
      D.rect(g, 0.94, 0, 0.24, 0.68, 0.05);
      D.rect(g, -1.18, 0.16, 2.36, 0.14, 0.04);
      g.fillStyle = ink(PALETTE.creamWall);
      D.rect(g, -1.28, 0.56, 2.56, 0.2, 0.06);
      g.fillStyle = ink(PALETTE.blushMid);
      D.ell(g, -0.52, 0.78, 0.32, 0.14, 0.12);
    },
    { w: 2.75, h: 1.05 }
  );
  const [backPts, backPaint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.sageDark);
      D.rect(g, -1.16, 0, 0.24, 1.32, 0.05);
      D.rect(g, 0.92, 0, 0.24, 1.32, 0.05);
      g.fillStyle = ink(PALETTE.sageMid);
      D.rect(g, -1.16, 0.76, 2.32, 0.48, 0.12);
      g.fillStyle = ink(PALETTE.creamWall);
      for (let sx = -0.88; sx <= 0.72; sx += 0.38) {
        D.rect(g, sx, 0.84, 0.22, 0.32, 0.05);
      }
    },
    { w: 2.65, h: 1.45 }
  );
  return layeredCard(
    [
      { pts: snapFoot(backPts), paint: backPaint, z: -0.26 },
      { pts: snapFoot(frontPts), paint: frontPaint, z: 0.16 },
    ],
    { ...print, seed }
  );
}

// ---- 9. Blossoming street tree (`crossCard`: sage foliage + blush/cream blossoms)
export function makeBlossomStreetTree(seed = 83) {
  const r = P2.rng(seed);
  const pts = snapFoot(
    P2.roughen(
      P2.shape.radial(r, {
        cx: 0,
        cy: 4.15,
        rx: 2.35,
        ry: 2.15,
        lobes: 7,
        depth: 0.17,
        stalk: { w: 0.76, base: 0 },
      }),
      r,
      { amp: 0.015 }
    )
  );
  const paint = (P) => {
    const { r: pr } = P;
    P.gradient(PALETTE.sageMid, PALETTE.sageDeep, 0.55);
    P.felt(0.75);
    // Trunk & spreading limbs
    P.layer(
      (g) => {
        P2.fillLimb(g, 0, 0, 0, 3.3, 0.44, 0.22);
        P2.fillLimb(g, -0.08, 2.5, -1.25, 4.35, 0.2, 0.07);
        P2.fillLimb(g, 0.08, 2.6, 1.28, 4.45, 0.2, 0.07);
        P2.fillLimb(g, 0, 3.1, -0.55, 5.15, 0.16, 0.06);
        P2.fillLimb(g, 0, 3.1, 0.62, 5.2, 0.16, 0.06);
      },
      PALETTE.woodWarm,
      { lip: 0.7, shadow: 0.85, depth: 0.9 }
    );
    // Layered sage leaf clusters
    P.layer(
      (g) => {
        for (let i = 0; i < 18; i++) {
          const a = (i / 18) * PI * 2 + pr() * 0.25;
          const rad = 0.45 + pr() * 1.45;
          P2.fillLeaf(
            g,
            Math.cos(a) * rad,
            4.15 + Math.sin(a) * rad * 0.85,
            0.62 + pr() * 0.22,
            a + 0.4
          );
        }
      },
      PALETTE.sagePale,
      { lip: 0.75, shadow: 0.75, depth: 0.85 }
    );
    // Blush & pearl 5-petal blossoms
    P.layer(
      (g) => {
        for (let i = 0; i < 14; i++) {
          const a = (i / 14) * PI * 2 + pr() * 0.3;
          const rad = 0.35 + pr() * 1.55;
          drawBlossomCluster(
            g,
            Math.cos(a) * rad,
            4.2 + Math.sin(a) * rad * 0.84,
            0.24 + pr() * 0.06,
            i % 2 === 0 ? PALETTE.blushPale : PALETTE.silverLight,
            PALETTE.amberLight
          );
        }
      },
      PALETTE.blushPale,
      { lip: 0.75, shadow: 0.7, depth: 0.8 }
    );
    P.innerShade(PALETTE.sageDark, { alpha: 0.26, blurPx: 12 });
  };
  return { pts, paint };
}

// ---- 10. Sage & blush rose hedge mound (`fanCard` / `layeredCard`)
export function buildRoseHedge(H, { x = 0, z = 0, w = 3.0, h = 1.35, seed = 97 } = {}) {
  const r = P2.rng(seed);
  const print = H.cardOpts(x, z, 1, null, 0.95);
  const pts = snapFoot(P2.shape.mound(r, { w, h, lobes: 7, depth: 0.16 }));
  const paint = (P) => {
    const { r: pr } = P;
    P.gradient(PALETTE.sageMid, PALETTE.sageDeep, 0.5);
    P.felt(0.7);
    const inner = snapFoot(
      P2.shape.mound(P2.rng(seed + 5), { w: w * 0.82, h: h * 0.76, lobes: 5, depth: 0.14 })
    );
    P.layer(inner, PALETTE.sagePale, { rim: 0.45, shadow: 0.75, depth: 0.8 });
    P.layer(
      (g) => {
        for (let i = 0; i < 7; i++) {
          const bx = -w * 0.34 + (i / 6) * w * 0.68 + (pr() - 0.5) * 0.14;
          const by = h * (0.34 + pr() * 0.4);
          drawBlossomCluster(
            g,
            bx,
            by,
            0.18 + pr() * 0.04,
            i % 2 === 0 ? PALETTE.blushMid : PALETTE.silverLight,
            PALETTE.amberLight
          );
        }
      },
      PALETTE.blushMid,
      { lip: 0.7, shadow: 0.65, depth: 0.7 }
    );
    P.innerShade(PALETTE.sageDark, { alpha: 0.24, blurPx: 8 });
  };
  return fanCard(pts, { ...print, seed, paint });
}

// ---- 11. Low cream & sage picket courtyard fence
export function makeCourtyardFence(seed = 109, w = 3.2) {
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.sageMid);
      D.rect(g, -w / 2, 0.22, w, 0.16, 0.04);
      D.rect(g, -w / 2, 0.64, w, 0.16, 0.04);
      const count = 7;
      for (let i = 0; i < count; i++) {
        const px = -w / 2 + 0.12 + (i / (count - 1)) * (w - 0.48);
        g.fillStyle = ink(PALETTE.creamWall);
        D.rect(g, px, 0, 0.24, 0.96, 0.08);
        g.fillStyle = ink(PALETTE.blushMid);
        D.ell(g, px + 0.12, 1.0, 0.11, 0.11);
      }
    },
    { w: w + 0.25, h: 1.2 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 12. Sidewalk stone bollard pair with connected curb base
export function makeSidewalkBollards(seed = 121) {
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.creamStone);
      D.rect(g, -0.95, 0, 1.9, 0.18, 0.05);
      for (const bx of [-0.62, 0.62]) {
        g.fillStyle = ink(PALETTE.sageDeep);
        D.rect(g, bx - 0.19, 0.14, 0.38, 0.66, 0.09);
        g.fillStyle = ink(PALETTE.silverLight);
        D.ell(g, bx, 0.84, 0.18, 0.14);
      }
    },
    { w: 2.1, h: 1.08 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 13. Low flower tuft filler (`drawnPiece`)
export function makeBlushFlowerTuft(seed = 131) {
  const r = P2.rng(seed);
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.sageDeep);
      D.rect(g, -0.72, 0, 1.44, 0.26, 0.06);
      D.ell(g, 0, 0.34, 0.72, 0.26);
      g.fillStyle = ink(PALETTE.sageMid);
      D.ell(g, -0.28, 0.42, 0.36, 0.24, -0.3);
      D.ell(g, 0.28, 0.42, 0.36, 0.24, 0.3);
      for (const fx of [-0.36, 0.02, 0.38]) {
        drawBlossomCluster(
          g,
          fx,
          0.48 + r() * 0.1,
          0.16,
          fx === 0.02 ? ink(PALETTE.silverLight) : ink(PALETTE.blushPale),
          ink(PALETTE.amberLight)
        );
      }
    },
    { w: 1.75, h: 0.92 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 14. Cozy cream-and-blush boutique cat (`paper-life` `perch`)
export function makeBoutiqueCat(seed = 149) {
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      // Curled tail + plump sitting body + head + ears
      g.fillStyle = ink(PALETTE.blushMid);
      D.ell(g, 0.34, 0.18, 0.26, 0.13, 0.25);
      g.fillStyle = ink(PALETTE.creamWall);
      D.rect(g, -0.34, 0, 0.68, 0.2, 0.06);
      D.ell(g, -0.04, 0.34, 0.32, 0.34);
      D.ell(g, -0.06, 0.72, 0.24, 0.22);
      // Pointed ears
      D.poly(g, [
        [-0.25, 0.84],
        [-0.12, 0.88],
        [-0.22, 1.06],
      ]);
      D.poly(g, [
        [0.02, 0.88],
        [0.15, 0.84],
        [0.12, 1.06],
      ]);
      // Soft blush ear inner & sage collar ribbon bow (no bell circle!)
      g.fillStyle = ink(PALETTE.blushMid);
      D.ell(g, 0.08, 0.38, 0.14, 0.16);
      g.fillStyle = ink(PALETTE.sageDeep);
      D.rect(g, -0.22, 0.52, 0.32, 0.08, 0.03);
      // Sleeping eyes
      g.fillStyle = ink(PALETTE.ink, 'print');
      D.rect(g, -0.17, 0.72, 0.07, 0.03, 0.01);
      D.rect(g, -0.03, 0.72, 0.07, 0.03, 0.01);
    },
    { w: 1.3, h: 1.18 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 15. Distant soft town roofline & hill sails (`H.stack` for the upper soft-focus background)
export function buildTownBackdropSails(H, x, z, { seed = 163, scale = 1 } = {}) {
  const tones = [PALETTE.sagePale, PALETTE.blushPale, PALETTE.creamStone];
  const layers = [0, 1, 2].map((i) => {
    const r = P2.rng(seed + i * 19);
    const w = (11.5 - i * 1.6) * scale;
    const h = (4.2 - i * 0.65) * scale;
    const pts = snapFoot(P2.shape.hill(r, { w, h, bumps: 3 }));
    const col = tones[i];
    const paint = (P) => {
      P.gradient(P2.shade(col, 0.08), P2.shade(col, -0.1), 0.3);
      P.felt(0.55);
      P.innerShade(PALETTE.woodDark, { alpha: 0.16, blurPx: 10 });
    };
    return { pts, paint, d: i * 1.15, yaw: (i - 1) * 0.06 };
  });
  return H.stack(x, z, layers, { yaw: 0, res: 0.65 });
}
