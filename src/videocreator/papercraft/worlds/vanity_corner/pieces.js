// Written for Video Creator V2 using the papercraft library (MIT, commit 30e9aaf).
import * as THREE from 'three';
import * as P2 from 'papercraft/lib/paperkit-2d.js';
import {
  makeCard,
  layeredCard,
  fanCard,
  prismFold,
  platform,
} from 'papercraft/lib/paperkit-3d.js';

const D = P2.draw2;
const PI = Math.PI;

// Palette for "Góc bàn trang điểm" (Vanity Corner):
// warm white, beige, terracotta, dusty rose, rich walnut darks (third value), copper & matte silver mirror.
export const PALETTE = {
  stock: '#faf6f0',
  ground: '#eae5dc',
  woodFloorLight: '#f4f0e8',
  woodFloorMid: '#e2ddd3',
  woodFloorDark: '#cac2b5',
  rugCream: '#f6eee3',
  rugBeige: '#e2d0bc',
  rugRose: '#d29493',
  rugTerracotta: '#c07154',
  wallWarmWhite: '#f6efe5',
  wallBeige: '#dfd0bc',
  wallBlush: '#ecd8d2',
  wallDado: '#c5ae95',
  curtainSheer: '#fcf7f0',
  curtainFold: '#e3d3c1',
  oakLight: '#c49a76',
  oakMid: '#916748',
  oakDark: '#4f3220',
  terracottaLight: '#db9376',
  terracottaMid: '#be6e50',
  terracottaDeep: '#87432c',
  rosePale: '#efd3d0',
  roseMid: '#cf9190',
  roseDeep: '#985a5c',
  copperAccent: '#c58d59',
  silverBright: '#f1f5fb',
  silverMid: '#cdd5e3',
  silverShade: '#9aa5ba',
  foliageLight: '#9cb39b',
  foliageMid: '#68866c',
  foliageDeep: '#3d5642',
  lampCream: '#fff2d2',
  lampWarm: '#ffd07d',
  ink: '#3a2317',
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

// ---- 1. Left Corner Wall with Real Cut 4-Pane Window `holes` & Sheer Paper Curtains (`rèm mỏng`)
//         No `H.glowing` on the window panes (D3): real `key` sunlight streams through the cut `holes`
//         onto the floor in `day` and `golden`, and disappears naturally at `night`!
export function buildWindowRoomWall(H, { x = 0, z = 0, w = 11.8, h = 7.9, seed = 11 } = {}) {
  const print = H.cardOpts(x, z, 1, null, 1.05);
  const group = new THREE.Group();

  // Local coordinates: x from -w/2 to +w/2 (right edge +w/2 meets the room corner apex!)
  // Placed at x = +0.55 so the window stays 100% inside the 9:16 frame across the entire `glide` push-in
  // and casts its 4 sunlit window-pane rectangles squarely across the central woven rug!
  const winCx = 0.55;
  const paneW = 1.66;
  const paneH = 1.64;
  const gap = 0.42;
  const winY0 = 2.15;

  const holes = [
    rrectPts(winCx - gap / 2 - paneW, winY0, paneW, paneH, 0.08),
    rrectPts(winCx + gap / 2, winY0, paneW, paneH, 0.08),
    rrectPts(winCx - gap / 2 - paneW, winY0 + paneH + gap, paneW, paneH, 0.08),
    rrectPts(winCx + gap / 2, winY0 + paneH + gap, paneW, paneH, 0.08),
  ];

  const wallPts = P2.shape.rect(w, h);
  const wallCard = makeCard(wallPts, {
    ...print,
    seed,
    folds: ['bottom', 'right'],
    holes,
    paint: (P) => {
      P.gradient(PALETTE.wallWarmWhite, PALETTE.wallBeige, 0.38);
      P.felt(0.85);

      // Textured vertical botanical-stripe wallpaper ribs above dado rail
      P.layer(
        (g) => {
          for (let sx = -w / 2 + 0.32; sx <= w / 2 - 0.32; sx += 0.68) {
            D.rect(g, sx, 1.82, 0.24, h - 2.24, 0.03);
          }
        },
        PALETTE.wallBlush,
        { lip: 0.55, shadow: 0.45, depth: 0.55 }
      );
      // Small alternating geometric diamond/dot wallpaper accents near top frieze (pure dots, zero symbols!)
      P.layer(
        (g) => {
          for (let dx = -w / 2 + 0.44; dx <= w / 2 - 0.44; dx += 0.68) {
            D.ell(g, dx, h - 0.66, 0.09, 0.09);
          }
        },
        PALETTE.terracottaLight,
        { lip: 0.5, depth: 0.5 }
      );

      // Lower wainscoted dado panel, recessed frames, & dark walnut baseboard (rich third value!)
      P.layer(rrectPts(-w / 2 - 0.04, 0, w + 0.08, 1.82, 0.03), PALETTE.wallDado, {
        lip: 0.8,
        shadow: 0.75,
        depth: 0.85,
      });
      P.layer(rrectPts(-w / 2 - 0.04, 1.68, w + 0.08, 0.16, 0.03), PALETTE.oakMid, {
        lip: 0.8,
        shadow: 0.75,
        depth: 0.85,
      });
      P.layer(
        (g) => {
          for (let px = -w / 2 + 0.48; px <= w / 2 - 1.48; px += 1.78) {
            D.rect(g, px, 0.38, 1.38, 1.12, 0.06);
          }
        },
        PALETTE.wallWarmWhite,
        { lip: 0.75, shadow: 0.7, depth: 0.75 }
      );
      P.layer(rrectPts(-w / 2 - 0.04, 0, w + 0.08, 0.28, 0.02), PALETTE.oakDark, {
        lip: 0.85,
        depth: 0.85,
      });

      // Top walnut cornice crown moulding
      P.layer(rrectPts(-w / 2 - 0.04, h - 0.38, w + 0.08, 0.38, 0.03), PALETTE.oakMid, {
        lip: 0.85,
        shadow: 0.85,
        depth: 0.9,
      });
      P.layer(rrectPts(-w / 2 - 0.04, h - 0.16, w + 0.08, 0.16, 0.02), PALETTE.oakDark, {
        lip: 0.85,
        depth: 0.9,
      });

      // Moulded dark-walnut & oak window casing + deep windowsill around the 4 cut panes
      const totalW = paneW * 2 + gap;
      const totalH = paneH * 2 + gap;
      P.layer(
        rrectPts(winCx - totalW / 2 - 0.38, winY0 - 0.24, totalW + 0.76, totalH + 0.56, 0.1),
        PALETTE.oakMid,
        { lip: 0.9, shadow: 0.9, depth: 0.98 }
      );
      P.layer(
        rrectPts(winCx - totalW / 2 - 0.18, winY0 - 0.12, totalW + 0.36, totalH + 0.32, 0.06),
        PALETTE.oakDark,
        { lip: 0.85, shadow: 0.85, depth: 0.9 }
      );
      P.layer(
        rrectPts(winCx - totalW / 2 - 0.58, winY0 - 0.36, totalW + 1.16, 0.26, 0.07),
        PALETTE.oakDark,
        { lip: 0.95, shadow: 0.95, depth: 1.08 }
      );
      P.innerShade(PALETTE.oakDark, { alpha: 0.24, blurPx: 14 });
    },
  });
  group.add(wallCard);

  // Sheer cream-and-rose pleated paper curtain panels (`rèm mỏng`) mounted on both sides of the window
  // so all 4 window holes remain 100% open to cast the directional sunbeams!
  const totalW = paneW * 2 + gap;
  const rodY = winY0 + paneH * 2 + gap + 0.56;
  const curtainH = rodY - 0.52;

  for (const side of [-1, 1]) {
    const [cPts, cPaint] = P2.drawnPiece(
      (g, ink) => {
        g.fillStyle = ink(PALETTE.curtainSheer);
        D.poly(g, [
          [-0.64, 0.1],
          [0.62, 0.04],
          [0.5, curtainH * 0.44],
          [0.66, curtainH],
          [-0.66, curtainH],
          [-0.52, curtainH * 0.44],
        ]);
        // Pleat folds & dusty-rose hem border
        g.fillStyle = ink(PALETTE.curtainFold);
        D.rect(g, -0.42, 0.14, 0.16, curtainH - 0.22, 0.05);
        D.rect(g, -0.06, 0.14, 0.14, curtainH - 0.22, 0.05);
        D.rect(g, 0.26, 0.12, 0.16, curtainH - 0.2, 0.05);
        g.fillStyle = ink(PALETTE.rosePale);
        D.rect(g, -0.58, 0.12, 1.14, 0.26, 0.05);
        // Dusty-rose tieback sash + terracotta rosette button
        g.fillStyle = ink(PALETTE.roseDeep);
        D.rect(g, -0.54, curtainH * 0.42, 1.06, 0.22, 0.07);
        g.fillStyle = ink(PALETTE.terracottaMid);
        D.ell(g, 0, curtainH * 0.42 + 0.11, 0.14, 0.14);
      },
      { w: 1.55, h: curtainH + 0.16 }
    );
    const curtainCard = makeCard(cPts, {
      ...print,
      seed: seed + (side < 0 ? 17 : 23),
      pxPerUnit: 48,
      paint: cPaint,
    });
    curtainCard.position.set(
      winCx + side * (totalW / 2 + 0.56),
      0.52,
      0.2
    );
    group.add(curtainCard);
  }

  // Dark walnut curtain rod with copper finials
  const rodW = totalW + 2.55;
  const rodCard = makeCard(rrectPts(-rodW / 2, 0, rodW, 0.22, 0.09), {
    ...print,
    seed: seed + 29,
    paint: (P) => {
      P.gradient(PALETTE.oakDark, PALETTE.copperAccent, 0.35);
      P.felt(0.6);
    },
  });
  rodCard.position.set(winCx, rodY - 0.05, 0.29);
  group.add(rodCard);

  // Small geometric Bauhaus wall frame mounted to the left of the curtains (side-by-side offset bars, zero text/portrait!)
  const leftFrame = makeCard(rrectPts(-0.56, 0, 1.12, 1.42, 0.06), {
    ...print,
    seed: seed + 37,
    pxPerUnit: 48,
    paint: (P) => {
      P.gradient(PALETTE.oakDark, PALETTE.oakMid, 0.4);
      P.felt(0.65);
      P.layer(rrectPts(-0.42, 0.14, 0.84, 1.14, 0.04), PALETTE.stock, { depth: 0.6 });
      P.layer(rrectPts(-0.3, 0.26, 0.26, 0.88, 0.04), PALETTE.terracottaMid, {
        lip: 0.65,
        shadow: 0.55,
        depth: 0.6,
      });
      P.layer(rrectPts(0.04, 0.44, 0.26, 0.7, 0.04), PALETTE.roseMid, {
        lip: 0.65,
        shadow: 0.55,
        depth: 0.6,
      });
    },
  });
  leftFrame.position.set(-w / 2 + 1.55, 5.15, 0.16);
  group.add(leftFrame);

  return group;
}

// ---- 2. Right Corner Wall with 3 Geometric Abstract Framed Prints (`khung tranh hình khối, không chữ`)
//         & Two Floating Walnut Shelves with Ceramic Vessels + Trailing Foliage
export function buildVanityBackWall(H, { x = 0, z = 0, w = 11.8, h = 7.9, seed = 31 } = {}) {
  const print = H.cardOpts(x, z, 1, null, 1.05);
  const group = new THREE.Group();

  // Left edge (-w/2) meets the Left Wall at the 90-degree room corner
  const wallCard = makeCard(P2.shape.rect(w, h), {
    ...print,
    seed,
    folds: ['bottom', 'left'],
    paint: (P) => {
      P.gradient(PALETTE.wallWarmWhite, PALETTE.wallBeige, 0.42);
      P.felt(0.85);

      // Vertical tonal stripes matching the Left Wall
      P.layer(
        (g) => {
          for (let sx = -w / 2 + 0.34; sx <= w / 2 - 0.34; sx += 0.68) {
            D.rect(g, sx, 1.82, 0.24, h - 2.24, 0.03);
          }
        },
        PALETTE.wallBlush,
        { lip: 0.5, shadow: 0.4, depth: 0.5 }
      );

      // Framed blush-terracotta architectural arch alcove painted behind the vanity mirror zone!
      P.layer(
        [
          [-2.75, 1.82],
          [2.15, 1.82],
          [2.15, 4.95],
          ...arcPts(-0.3, 4.95, 2.45, 1.95, 0, PI, 20).slice(1, -1),
          [-2.75, 4.95],
        ],
        '#ead2cb',
        { lip: 0.75, shadow: 0.7, depth: 0.78 }
      );

      // Lower dado wainscoting & dark walnut baseboard matching the Left Wall
      P.layer(rrectPts(-w / 2 - 0.04, 0, w + 0.08, 1.82, 0.03), PALETTE.wallDado, {
        lip: 0.8,
        shadow: 0.75,
        depth: 0.85,
      });
      P.layer(rrectPts(-w / 2 - 0.04, 1.68, w + 0.08, 0.16, 0.03), PALETTE.oakMid, {
        lip: 0.8,
        shadow: 0.75,
        depth: 0.85,
      });
      P.layer(
        (g) => {
          for (let px = -w / 2 + 0.52; px <= w / 2 - 1.48; px += 1.78) {
            D.rect(g, px, 0.38, 1.38, 1.12, 0.06);
          }
        },
        PALETTE.wallWarmWhite,
        { lip: 0.75, shadow: 0.7, depth: 0.75 }
      );
      P.layer(rrectPts(-w / 2 - 0.04, 0, w + 0.08, 0.28, 0.02), PALETTE.oakDark, {
        lip: 0.85,
        depth: 0.85,
      });
      P.layer(rrectPts(-w / 2 - 0.04, h - 0.38, w + 0.08, 0.38, 0.03), PALETTE.oakMid, {
        lip: 0.85,
        shadow: 0.85,
        depth: 0.9,
      });
      P.layer(rrectPts(-w / 2 - 0.04, h - 0.16, w + 0.08, 0.16, 0.02), PALETTE.oakDark, {
        lip: 0.85,
        depth: 0.9,
      });
      P.innerShade(PALETTE.oakDark, { alpha: 0.24, blurPx: 14 });
    },
  });
  group.add(wallCard);

  // Three raised walnut-framed geometric art prints (`khung tranh hình khối, không chữ` — D1):
  // Pure Bauhaus rectangular bars, overlapping ovals & corner quarter-circles (NO disc centered above a block/arch!)
  const frames = [
    {
      fx: -3.65,
      fy: 4.85,
      fw: 1.46,
      fh: 1.88,
      sd: seed + 11,
      drawArt: (P) => {
        P.layer(rrectPts(-0.56, 0.16, 1.12, 1.56, 0.04), PALETTE.stock, { depth: 0.6 });
        // Two opposing diagonal Bauhaus corner quarter-circles (bottom-left terracotta, top-right dusty-rose)
        P.layer(
          [
            [-0.42, 0.28],
            [0.36, 0.28],
            ...arcPts(-0.42, 0.28, 0.78, 0.78, 0, PI / 2, 14).slice(1, -1),
            [-0.42, 1.06],
          ],
          PALETTE.terracottaMid,
          { lip: 0.75, shadow: 0.65, depth: 0.7 }
        );
        P.layer(
          [
            [0.42, 1.56],
            [-0.26, 1.56],
            ...arcPts(0.42, 1.56, 0.68, 0.68, PI, 1.5 * PI, 14).slice(1, -1),
            [0.42, 0.88],
          ],
          PALETTE.roseDeep,
          { lip: 0.7, shadow: 0.6, depth: 0.65 }
        );
      },
    },
    {
      fx: 2.55,
      fy: 5.05,
      fw: 1.42,
      fh: 1.76,
      sd: seed + 19,
      drawArt: (P) => {
        P.layer(rrectPts(-0.54, 0.15, 1.08, 1.46, 0.04), PALETTE.stock, { depth: 0.6 });
        P.layer(
          (g) => {
            D.ell(g, -0.1, 0.76, 0.34, 0.44);
          },
          PALETTE.roseDeep,
          { lip: 0.7, shadow: 0.6, depth: 0.65 }
        );
        P.layer(
          (g) => {
            D.ell(g, 0.18, 1.06, 0.24, 0.3, 0.35);
          },
          PALETTE.foliageDeep,
          { lip: 0.7, shadow: 0.6, depth: 0.65 }
        );
      },
    },
    {
      fx: 4.32,
      fy: 4.45,
      fw: 1.24,
      fh: 1.54,
      sd: seed + 23,
      drawArt: (P) => {
        P.layer(rrectPts(-0.46, 0.14, 0.92, 1.26, 0.04), PALETTE.stock, { depth: 0.6 });
        // Two full-height side-by-side Bauhaus vertical bands + horizontal semicircle anchored on left edge at mid-height
        P.layer(rrectPts(-0.34, 0.26, 0.32, 1.02, 0.04), PALETTE.copperAccent, {
          lip: 0.65,
          shadow: 0.55,
          depth: 0.6,
        });
        P.layer(rrectPts(0.02, 0.26, 0.32, 1.02, 0.04), PALETTE.terracottaDeep, {
          lip: 0.65,
          shadow: 0.55,
          depth: 0.6,
        });
        P.layer(
          [
            [-0.34, 0.47],
            ...arcPts(-0.34, 0.77, 0.3, 0.3, -PI / 2, PI / 2, 14).slice(1, -1),
            [-0.34, 1.07],
          ],
          PALETTE.foliageDeep,
          { lip: 0.65, shadow: 0.55, depth: 0.6 }
        );
      },
    },
  ];

  for (const fr of frames) {
    const fCard = makeCard(rrectPts(-fr.fw / 2, 0, fr.fw, fr.fh, 0.06), {
      ...print,
      seed: fr.sd,
      pxPerUnit: 50,
      paint: (P) => {
        P.gradient(PALETTE.oakDark, PALETTE.oakMid, 0.45);
        P.felt(0.65);
        fr.drawArt(P);
      },
    });
    fCard.position.set(fr.fx, fr.fy, 0.16);
    group.add(fCard);
  }

  // Floating walnut wall shelf with closed ceramic vessels & trailing eucalyptus leaves
  const [shelfPts, shelfPaint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.oakDark);
      D.rect(g, -1.25, 0.24, 2.5, 0.2, 0.05);
      // Left closed terracotta jar
      g.fillStyle = ink(PALETTE.terracottaMid);
      D.rect(g, -0.92, 0.42, 0.52, 0.62, 0.12);
      g.fillStyle = ink(PALETTE.oakDark);
      D.rect(g, -0.82, 1.02, 0.32, 0.13, 0.04);
      // Middle closed cream ceramic bud jar + blank stacked boxes
      g.fillStyle = ink(PALETTE.wallWarmWhite);
      D.ell(g, -0.06, 0.68, 0.27, 0.3);
      // Right small rose pot with trailing leaves
      g.fillStyle = ink(PALETTE.roseDeep);
      D.poly(g, [
        [0.44, 0.42],
        [0.92, 0.42],
        [0.98, 0.88],
        [0.38, 0.88],
      ]);
      g.fillStyle = ink(PALETTE.foliageDeep);
      D.ell(g, 0.68, 1.02, 0.34, 0.24);
      g.fillStyle = ink(PALETTE.foliageMid);
      D.ell(g, 0.96, 0.58, 0.2, 0.34, -0.35);
      D.ell(g, 1.02, 0.24, 0.15, 0.24, -0.2);
    },
    { w: 2.75, h: 1.45 }
  );
  const shelfCard = makeCard(shelfPts, {
    ...print,
    seed: seed + 29,
    pxPerUnit: 48,
    paint: shelfPaint,
  });
  shelfCard.position.set(2.85, 3.18, 0.18);
  group.add(shelfCard);

  return group;
}

// ---- 3. Main Vanity Dressing Table (`platform` parallel-fold desk carrying:
//         round silver mirror with printed sheen & NO reflection,
//         EMPTY divided jewelry tray, ceramic flower vase, closed keepsake box, and glowing pleated table lamp!)
export function buildVanityDressingTable(H, { x = 0, z = 0, seed = 41 } = {}) {
  const W = 5.1;
  const Dp = 2.3;
  const deskH = 2.38;
  const print = H.cardOpts(x, z, 1, null, 1.08);

  const legW = 0.4;
  const apronY = 1.48;
  const facePts = [
    [-W / 2, 0],
    [-W / 2 + legW, 0],
    [-W / 2 + legW + 0.08, apronY],
    [W / 2 - legW - 0.08, apronY],
    [W / 2 - legW, 0],
    [W / 2, 0],
    [W / 2, deskH],
    [-W / 2, deskH],
  ];
  const supportPts = [
    [-W / 2 + 0.1, -deskH],
    [-W / 2 + 0.1 + legW, -deskH],
    [-W / 2 + 0.18 + legW, -0.82],
    [W / 2 - 0.18 - legW, -0.82],
    [W / 2 - 0.1 - legW, -deskH],
    [W / 2 - 0.1, -deskH],
    [W / 2 - 0.1, 0],
    [-W / 2 + 0.1, 0],
  ];

  const paintFace = (P) => {
    P.gradient(PALETTE.oakMid, PALETTE.oakDark, 0.45);
    P.felt(0.75);
    // Two warm-cream drawer fronts with straight rectangular copper bar pulls (zero rings/loops!)
    for (const dx of [-1.16, 1.16]) {
      P.layer(rrectPts(dx - 0.98, apronY + 0.16, 1.96, 0.62, 0.06), PALETTE.wallWarmWhite, {
        lip: 0.85,
        shadow: 0.8,
        depth: 0.85,
      });
      P.layer(rrectPts(dx - 0.2, apronY + 0.43, 0.4, 0.1, 0.04), PALETTE.copperAccent, {
        lip: 0.75,
        shadow: 0.65,
        depth: 0.7,
      });
    }
    P.innerShade(PALETTE.oakDark, { alpha: 0.28, blurPx: 10 });
  };

  const paintDeck = (P) => {
    P.gradient(PALETTE.oakLight, PALETTE.oakMid, 0.4);
    P.felt(0.75);
    // Cream & dusty-rose inlaid dressing mat on the vanity tabletop
    P.layer(rrectPts(-W / 2 + 0.18, 0.16, W - 0.36, Dp - 0.32, 0.09), PALETTE.wallWarmWhite, {
      lip: 0.7,
      shadow: 0.55,
      depth: 0.7,
    });
    P.layer(rrectPts(-W / 2 + 0.34, 0.28, W - 0.68, Dp - 0.56, 0.08), PALETTE.rosePale, {
      rim: 0.5,
      depth: 0.65,
    });
    P.innerShade(PALETTE.oakDark, { alpha: 0.2, blurPx: 8 });
  };

  const paintSupport = (P) => {
    P.gradient(PALETTE.oakMid, PALETTE.oakDark, 0.4);
    P.felt(0.65);
  };

  const desk = platform({
    w: W,
    d: Dp,
    h: deskH,
    paper: H.paper,
    seed,
    facePts,
    supportPts,
    paints: { face: paintFace, deck: paintDeck, support: paintSupport },
    print,
  });

  const deckFrame = desk.userData.deck;

  // 3A) Large Round Silver Vanity Mirror (`gương tròn`: matte silver card with printed diagonal sheen streaks,
  //     NO mirror reflection, NO figure or silhouette inside!)
  const [mirrorPts, mirrorPaint] = P2.drawnPiece(
    (g, ink) => {
      // Sculpted dark-walnut cradle stand on y = 0 supporting the circular frame
      g.fillStyle = ink(PALETTE.oakDark);
      D.rect(g, -1.04, 0, 2.08, 0.24, 0.08);
      D.rect(g, -0.22, 0.18, 0.44, 0.38, 0.06);
      // Outer walnut & copper circular mirror frame
      const mcx = 0;
      const mcy = 1.66;
      const mr = 1.32;
      g.fillStyle = ink(PALETTE.oakDark);
      D.ell(g, mcx, mcy, mr, mr);
      g.fillStyle = ink(PALETTE.copperAccent);
      D.ell(g, mcx, mcy, mr - 0.09, mr - 0.09);
      g.fillStyle = ink(PALETTE.wallWarmWhite);
      D.ell(g, mcx, mcy, mr - 0.18, mr - 0.18);
      // Matte pearl-silver mirror surface
      g.fillStyle = ink(PALETTE.silverMid);
      D.ell(g, mcx, mcy, mr - 0.25, mr - 0.25);
      // Printed paper-sheen highlight bands ONLY (pure diagonal light sheen, NO reflected shapes!)
      g.fillStyle = ink(PALETTE.silverBright);
      D.poly(g, [
        [-0.62, mcy - 0.66],
        [-0.34, mcy - 0.82],
        [0.68, mcy + 0.58],
        [0.4, mcy + 0.76],
      ]);
      D.poly(g, [
        [-0.14, mcy - 0.86],
        [0.04, mcy - 0.9],
        [0.82, mcy + 0.2],
        [0.68, mcy + 0.36],
      ]);
    },
    { w: 2.95, h: 3.15 }
  );
  H.popup(snapFoot(mirrorPts), mirrorPaint, {
    parent: deckFrame,
    x: -0.1,
    z: -1.74,
    yaw: 0,
    order: 2.4,
  });

  // 3B) EMPTY Jewelry Tray (`khay trang sức trống` — D2, D5, D6):
  //     Open rectangular tray (`prismFold` with `roof: 'none'`) + printed empty 4-compartment blush-velvet floor!
  const trayW = 1.42;
  const trayD = 0.96;
  const trayRimH = 0.24;
  const trayFp = [
    [-trayW / 2, 0],
    [trayW / 2, 0],
    [trayW / 2, -trayD],
    [-trayW / 2, -trayD],
  ];
  const trayBox = prismFold(trayFp, {
    h: trayRimH,
    roof: 'none',
    paper: H.paper,
    seed: seed + 19,
    paints: {
      wall: (P) => {
        P.gradient(PALETTE.oakDark, PALETTE.copperAccent, 0.35);
        P.felt(0.6);
      },
    },
    print,
  });
  const trayFloor = makeCard(P2.shape.rect(trayW - 0.08, trayD - 0.08), {
    ...print,
    seed: seed + 23,
    pxPerUnit: 58,
    paint: (P) => {
      P.fill(PALETTE.oakMid);
      P.felt(0.7);
      // 4 empty recessed blush-velvet rectangular wells (ZERO dots, ZERO rings, ZERO hooks, ZERO chains!)
      const cw = (trayW - 0.3) / 2;
      const cd = (trayD - 0.28) / 2;
      P.layer(
        (g) => {
          D.rect(g, -cw - 0.05, 0.08, cw, cd, 0.04);
          D.rect(g, 0.05, 0.08, cw, cd, 0.04);
          D.rect(g, -cw - 0.05, 0.16 + cd, cw, cd, 0.04);
          D.rect(g, 0.05, 0.16 + cd, cw, cd, 0.04);
        },
        PALETTE.wallWarmWhite,
        { lip: 0.7, shadow: 0.7, depth: 0.75 }
      );
    },
  });
  trayFloor.rotation.x = -PI / 2;
  trayFloor.position.set(0, 0.06, -0.04);
  trayBox.add(trayFloor);

  H.popup(null, null, {
    node: trayBox,
    parent: deckFrame,
    x: -0.28,
    z: -0.22,
    yaw: 0.12,
    height: trayRimH,
    level: true,
    order: 2.5,
  });

  // 3C) Ribbed Terracotta Ceramic Vase with Paper Botanicals (`bình hoa`) on left of vanity tabletop
  const [vasePts, vasePaint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.terracottaDeep);
      D.rect(g, -0.36, 0, 0.72, 0.22, 0.06);
      g.fillStyle = ink(PALETTE.terracottaMid);
      D.ell(g, 0, 0.56, 0.46, 0.5);
      D.rect(g, -0.2, 0.94, 0.4, 0.32, 0.05);
      g.fillStyle = ink(PALETTE.terracottaLight);
      D.rect(g, -0.15, 0.2, 0.11, 0.7, 0.04);
      D.rect(g, 0.06, 0.2, 0.11, 0.7, 0.04);

      g.fillStyle = ink(PALETTE.foliageDeep);
      D.rect(g, -0.06, 1.16, 0.12, 0.72, 0.03);
      D.poly(g, [
        [-0.04, 1.2],
        [-0.48, 1.74],
        [-0.36, 1.82],
        [0.05, 1.24],
      ]);
      D.poly(g, [
        [0.04, 1.2],
        [0.48, 1.7],
        [0.36, 1.78],
        [-0.04, 1.24],
      ]);
      g.fillStyle = ink(PALETTE.foliageMid);
      D.ell(g, -0.48, 1.56, 0.22, 0.14, -0.5);
      D.ell(g, 0.48, 1.52, 0.22, 0.14, 0.5);
      g.fillStyle = ink(PALETTE.roseDeep);
      D.ell(g, -0.36, 1.86, 0.26, 0.24);
      g.fillStyle = ink(PALETTE.roseMid);
      D.ell(g, 0.36, 1.8, 0.24, 0.22);
      g.fillStyle = ink(PALETTE.wallWarmWhite);
      D.ell(g, 0.02, 2.0, 0.27, 0.25);
    },
    { w: 1.55, h: 2.4 }
  );
  H.popup(snapFoot(vasePts), vasePaint, {
    parent: deckFrame,
    x: -1.82,
    z: -1.26,
    yaw: 0.14,
    order: 2.6,
  });

  // 3D) Pleated Table Lamp (`đèn bàn` — `H.glowing` shade, dim by day, bright warm beacon at `night`!)
  const [lampPts, lampPaintBase] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.oakDark);
      D.rect(g, -0.36, 0, 0.72, 0.18, 0.05);
      g.fillStyle = ink(PALETTE.terracottaMid);
      D.ell(g, 0, 0.48, 0.38, 0.38);
      g.fillStyle = ink(PALETTE.copperAccent);
      D.rect(g, -0.1, 0.78, 0.2, 0.34, 0.03);
      // Trapezoid pleated paper lampshade
      g.fillStyle = ink(PALETTE.lampCream);
      D.poly(g, [
        [-0.74, 1.02],
        [0.74, 1.02],
        [0.48, 1.88],
        [-0.48, 1.88],
      ]);
      g.fillStyle = ink(PALETTE.lampWarm);
      D.poly(g, [
        [-0.38, 1.06],
        [-0.14, 1.06],
        [-0.08, 1.84],
        [-0.26, 1.84],
      ]);
      D.poly(g, [
        [0.14, 1.06],
        [0.38, 1.06],
        [0.26, 1.84],
        [0.08, 1.84],
      ]);
      g.fillStyle = ink(PALETTE.terracottaDeep);
      D.rect(g, -0.74, 1.02, 1.48, 0.1, 0.03);
      D.rect(g, -0.49, 1.8, 0.98, 0.09, 0.03);
    },
    { w: 1.72, h: 2.08 }
  );
  const lampPaint = (P) => {
    lampPaintBase(P);
    P.glow((g) => {
      g.fillStyle = '#ffffff';
      D.poly(g, [
        [-0.7, 1.08],
        [0.7, 1.08],
        [0.45, 1.82],
        [-0.45, 1.82],
      ]);
    });
  };
  const lampHandle = H.popup(snapFoot(lampPts), lampPaint, {
    parent: deckFrame,
    x: 1.68,
    z: -1.25,
    yaw: -0.15,
    order: 2.65,
  });
  H.glowing(lampHandle.group);
  desk.userData.lampGroup = lampHandle.group;

  return desk;
}

// ---- 4. Matching 3-Drawer Walnut & Cream Side Chest (`platform` flat-top cabinet block beside Vanity)
export function buildSideDrawerChest(H, { x = 0, z = 0, seed = 53 } = {}) {
  const w = 2.3;
  const d = 1.42;
  const h = 2.42;
  const print = H.cardOpts(x, z, 1, null, 1.0);
  const legW = 0.28;
  const facePts = [
    [-w / 2, 0],
    [-w / 2 + legW, 0],
    [-w / 2 + legW + 0.05, 0.24],
    [w / 2 - legW - 0.05, 0.24],
    [w / 2 - legW, 0],
    [w / 2, 0],
    [w / 2, h],
    [-w / 2, h],
  ];
  const chest = platform({
    w,
    d,
    h,
    paper: H.paper,
    seed,
    facePts,
    paints: {
      face: (P) => {
        P.gradient(PALETTE.oakMid, PALETTE.oakDark, 0.45);
        P.felt(0.75);
        for (const dy of [0.34, 1.02, 1.7]) {
          P.layer(rrectPts(-w / 2 + 0.18, dy, w - 0.36, 0.56, 0.06), PALETTE.wallWarmWhite, {
            lip: 0.85,
            shadow: 0.78,
            depth: 0.82,
          });
          P.layer(rrectPts(-0.22, dy + 0.24, 0.44, 0.1, 0.04), PALETTE.copperAccent, {
            lip: 0.7,
            depth: 0.65,
          });
        }
        P.innerShade(PALETTE.oakDark, { alpha: 0.26, blurPx: 8 });
      },
      deck: (P) => {
        P.gradient(PALETTE.oakLight, PALETTE.oakMid, 0.35);
        P.felt(0.7);
        P.layer(rrectPts(-w / 2 + 0.16, 0.16, w - 0.32, d - 0.32, 0.06), PALETTE.rosePale, {
          rim: 0.45,
          depth: 0.6,
        });
      },
      support: (P) => {
        P.gradient(PALETTE.oakMid, PALETTE.oakDark, 0.5);
        P.felt(0.7);
      },
    },
    print,
  });

  // Closed ceramic diffuser / keepsake jar sitting cleanly on the flat chest top
  const [topPropPts, topPropPaint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.wallWarmWhite);
      D.rect(g, -0.52, 0, 0.64, 0.52, 0.08);
      g.fillStyle = ink(PALETTE.roseDeep);
      D.rect(g, -0.56, 0.44, 0.72, 0.12, 0.04);
      g.fillStyle = ink(PALETTE.terracottaMid);
      D.ell(g, 0.36, 0.28, 0.24, 0.28);
    },
    { w: 1.35, h: 0.72 }
  );
  H.popup(snapFoot(topPropPts), topPropPaint, {
    parent: chest.userData.deck,
    x: 0.05,
    z: -0.72,
    yaw: 0.1,
    order: 2.3,
  });
  return chest;
}

// ---- 5. Tall Flat-Topped Walnut Bookcase / Curio Cabinet (`platform` with recessed walnut shelves, blank art books & vases)
export function buildCornerBookcase(H, { x = 0, z = 0, seed = 61 } = {}) {
  const w = 2.25;
  const d = 1.18;
  const h = 4.35;
  const print = H.cardOpts(x, z, 1, null, 1.0);
  return platform({
    w,
    d,
    h,
    paper: H.paper,
    seed,
    paints: {
      face: (P) => {
        P.gradient(PALETTE.oakMid, PALETTE.oakDark, 0.45);
        P.felt(0.75);
        P.layer(rrectPts(-w / 2 + 0.2, 0.22, w - 0.4, 1.08, 0.06), PALETTE.wallWarmWhite, {
          lip: 0.8,
          shadow: 0.75,
          depth: 0.8,
        });
        for (const [idx, sy] of [1.52, 2.42, 3.32].entries()) {
          P.layer(rrectPts(-w / 2 + 0.2, sy, w - 0.4, 0.74, 0.05), PALETTE.oakDark, {
            lip: 0.85,
            shadow: 0.8,
            depth: 0.88,
          });
          if (idx !== 1) {
            P.layer(
              (g) => {
                D.rect(g, -0.72, sy + 0.06, 0.22, 0.52, 0.03);
                D.rect(g, -0.46, sy + 0.06, 0.24, 0.58, 0.03);
                D.rect(g, -0.18, sy + 0.06, 0.2, 0.48, 0.03);
              },
              idx === 0 ? PALETTE.terracottaLight : PALETTE.rosePale,
              { lip: 0.65, depth: 0.65 }
            );
            P.layer(
              (g) => {
                D.ell(g, 0.44, sy + 0.3, 0.23, 0.25);
              },
              PALETTE.wallWarmWhite,
              { lip: 0.65, depth: 0.65 }
            );
          } else {
            P.layer(
              (g) => {
                D.ell(g, -0.34, sy + 0.32, 0.26, 0.26);
                D.rect(g, 0.14, sy + 0.06, 0.54, 0.4, 0.04);
              },
              PALETTE.roseMid,
              { lip: 0.65, depth: 0.65 }
            );
          }
        }
      },
      deck: (P) => {
        P.gradient(PALETTE.oakLight, PALETTE.oakMid, 0.4);
        P.felt(0.75);
        P.layer(rrectPts(-w / 2 + 0.14, 0.14, w - 0.28, d - 0.28, 0.05), PALETTE.wallBeige, {
          rim: 0.45,
          depth: 0.6,
        });
      },
      support: (P) => {
        P.gradient(PALETTE.oakMid, PALETTE.oakDark, 0.5);
        P.felt(0.7);
      },
    },
    print,
  });
}

// ---- 6. Tufted Dusty-Rose & Walnut Vanity Stool (`ghế`, `platform` parallel fold)
export function buildVanityStool(H, { x = 0, z = 0, seed = 67 } = {}) {
  const w = 1.75;
  const d = 1.24;
  const h = 1.28;
  const print = H.cardOpts(x, z, 1, null, 1.0);
  const legW = 0.3;
  const facePts = [
    [-w / 2, 0],
    [-w / 2 + legW, 0],
    [-w / 2 + legW + 0.06, 0.78],
    [w / 2 - legW - 0.06, 0.78],
    [w / 2 - legW, 0],
    [w / 2, 0],
    [w / 2, h],
    [-w / 2, h],
  ];
  const supportPts = [
    [-w / 2 + 0.08, -h],
    [-w / 2 + 0.08 + legW, -h],
    [-w / 2 + 0.14 + legW, -0.48],
    [w / 2 - 0.14 - legW, -0.48],
    [w / 2 - 0.08 - legW, -h],
    [w / 2 - 0.08, -h],
    [w / 2 - 0.08, 0],
    [-w / 2 + 0.08, 0],
  ];
  return platform({
    w,
    d,
    h,
    paper: H.paper,
    seed,
    facePts,
    supportPts,
    paints: {
      face: (P) => {
        P.gradient(PALETTE.oakMid, PALETTE.oakDark, 0.45);
        P.felt(0.7);
        P.layer(rrectPts(-w / 2 - 0.04, 0.86, w + 0.08, 0.42, 0.12), PALETTE.roseDeep, {
          lip: 0.85,
          shadow: 0.75,
          depth: 0.8,
        });
      },
      deck: (P) => {
        P.gradient(PALETTE.rosePale, PALETTE.roseMid, 0.4);
        P.felt(0.75);
        P.layer(rrectPts(-w / 2 + 0.16, 0.14, w - 0.32, d - 0.28, 0.14), PALETTE.wallWarmWhite, {
          rim: 0.5,
          depth: 0.65,
        });
      },
      support: (P) => {
        P.gradient(PALETTE.oakMid, PALETTE.oakDark, 0.45);
        P.felt(0.65);
      },
    },
    print,
  });
}

// ---- 7. Cozy Upholstered Window Lounge Bench (`platform` parallel fold)
export function buildBoudoirBench(H, { x = 0, z = 0, seed = 73 } = {}) {
  const w = 2.55;
  const d = 1.25;
  const h = 1.22;
  const print = H.cardOpts(x, z, 1, null, 1.0);
  const legW = 0.32;
  const facePts = [
    [-w / 2, 0],
    [-w / 2 + legW, 0],
    [-w / 2 + legW + 0.06, 0.68],
    [w / 2 - legW - 0.06, 0.68],
    [w / 2 - legW, 0],
    [w / 2, 0],
    [w / 2, h],
    [-w / 2, h],
  ];
  return platform({
    w,
    d,
    h,
    paper: H.paper,
    seed,
    facePts,
    paints: {
      face: (P) => {
        P.gradient(PALETTE.oakMid, PALETTE.oakDark, 0.45);
        P.felt(0.7);
        P.layer(rrectPts(-w / 2 - 0.04, 0.72, w + 0.08, 0.5, 0.14), PALETTE.terracottaMid, {
          lip: 0.85,
          shadow: 0.75,
          depth: 0.82,
        });
      },
      deck: (P) => {
        P.gradient(PALETTE.terracottaLight, PALETTE.terracottaMid, 0.4);
        P.felt(0.75);
        P.layer(rrectPts(-w / 2 + 0.18, 0.14, w - 0.36, d - 0.28, 0.14), PALETTE.wallWarmWhite, {
          rim: 0.5,
          depth: 0.65,
        });
      },
      support: (P) => {
        P.gradient(PALETTE.oakMid, PALETTE.oakDark, 0.45);
        P.felt(0.65);
      },
    },
    print,
  });
}

// ---- 8. Potted Indoor Fiddle-Leaf Fig Plant in Ribbed Terracotta Pot (`chậu cây`, `crossCard`)
export function makePottedRoomPlant(seed = 79) {
  const r = P2.rng(seed);
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.oakDark);
      D.rect(g, -0.58, 0, 1.16, 0.26, 0.06);
      g.fillStyle = ink(PALETTE.terracottaDeep);
      D.poly(g, [
        [-0.6, 0.2],
        [0.6, 0.2],
        [0.74, 1.28],
        [-0.74, 1.28],
      ]);
      g.fillStyle = ink(PALETTE.wallWarmWhite);
      D.rect(g, -0.72, 0.7, 1.44, 0.22, 0.05);
      g.fillStyle = ink(PALETTE.terracottaLight);
      D.rect(g, -0.8, 1.2, 1.6, 0.22, 0.07);

      g.fillStyle = ink(PALETTE.oakDark);
      D.rect(g, -0.14, 1.36, 0.28, 1.68, 0.06);
      D.poly(g, [
        [-0.08, 1.76],
        [-0.88, 2.68],
        [-0.7, 2.82],
        [0.08, 1.88],
      ]);
      D.poly(g, [
        [0.08, 1.86],
        [0.9, 2.78],
        [0.72, 2.9],
        [-0.08, 1.98],
      ]);

      const leaves = [
        [-0.84, 2.72, 0.58, 0.4, -0.45, PALETTE.foliageDeep],
        [0.84, 2.78, 0.58, 0.4, 0.45, PALETTE.foliageDeep],
        [-0.54, 3.34, 0.56, 0.4, -0.25, PALETTE.foliageMid],
        [0.56, 3.38, 0.56, 0.4, 0.28, PALETTE.foliageMid],
        [0, 3.8, 0.54, 0.44, 0.05 + (r() - 0.5) * 0.1, PALETTE.foliageLight],
        [-0.18, 2.4, 0.6, 0.4, 0.15, PALETTE.foliageMid],
        [0.24, 3.0, 0.54, 0.38, -0.18, PALETTE.foliageLight],
      ];
      for (const [lx, ly, rx, ry, ang, col] of leaves) {
        g.fillStyle = ink(col);
        D.ell(g, lx, ly, rx, ry, ang);
      }
    },
    { w: 3.05, h: 4.45 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 9. Stack of Closed Round Hat / Gift Boxes with Ribbon Bows (`đóng nắp, không chữ`)
export function makeStackedHatBoxes(seed = 91) {
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.wallBeige);
      D.rect(g, -0.82, 0, 1.64, 0.76, 0.1);
      g.fillStyle = ink(PALETTE.roseDeep);
      D.rect(g, -0.12, 0, 0.24, 0.88, 0.03);
      g.fillStyle = ink(PALETTE.oakDark);
      D.rect(g, -0.88, 0.68, 1.76, 0.2, 0.07);

      g.fillStyle = ink(PALETTE.terracottaMid);
      D.rect(g, -0.58, 0.86, 1.16, 0.58, 0.08);
      g.fillStyle = ink(PALETTE.wallWarmWhite);
      D.rect(g, -0.1, 0.86, 0.2, 0.68, 0.02);
      g.fillStyle = ink(PALETTE.rosePale);
      D.rect(g, -0.64, 1.34, 1.28, 0.18, 0.06);
      g.fillStyle = ink(PALETTE.roseDeep);
      D.ell(g, -0.17, 1.58, 0.17, 0.11, -0.35);
      D.ell(g, 0.17, 1.58, 0.17, 0.11, 0.35);
    },
    { w: 2.0, h: 1.85 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 10. Small Round Window-Side Tea & Book Table (blank geometric book covers, NO text!)
export function makeWindowSideTable(seed = 103) {
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.oakDark);
      D.rect(g, -0.7, 0, 0.24, 1.22, 0.05);
      D.rect(g, 0.48, 0, 0.24, 1.22, 0.05);
      D.rect(g, -0.12, 0, 0.24, 1.22, 0.05);
      D.rect(g, -0.7, 0.34, 1.4, 0.16, 0.04);
      g.fillStyle = ink(PALETTE.oakMid);
      D.rect(g, -0.96, 1.18, 1.92, 0.22, 0.09);

      g.fillStyle = ink(PALETTE.terracottaDeep);
      D.rect(g, -0.7, 1.38, 0.86, 0.17, 0.04);
      g.fillStyle = ink(PALETTE.wallWarmWhite);
      D.rect(g, -0.64, 1.53, 0.74, 0.15, 0.04);
      g.fillStyle = ink(PALETTE.rosePale);
      D.rect(g, 0.24, 1.38, 0.4, 0.36, 0.08);
    },
    { w: 2.15, h: 1.95 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 11. Woven Paper Storage Basket with Folded Cream & Terracotta Throws
export function makeWovenThrowBasket(seed = 117) {
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.rosePale);
      D.ell(g, -0.24, 1.0, 0.4, 0.28, -0.15);
      g.fillStyle = ink(PALETTE.terracottaMid);
      D.ell(g, 0.26, 0.98, 0.38, 0.26, 0.2);
      g.fillStyle = ink(PALETTE.oakMid);
      D.poly(g, [
        [-0.6, 0],
        [0.6, 0],
        [0.78, 0.54],
        [0.66, 0.96],
        [-0.66, 0.96],
        [-0.78, 0.54],
      ]);
      g.fillStyle = ink(PALETTE.wallWarmWhite);
      D.rect(g, -0.72, 0.44, 1.44, 0.19, 0.05);
      g.fillStyle = ink(PALETTE.oakDark);
      D.ell(g, -0.54, 1.0, 0.15, 0.15);
      D.ell(g, 0.54, 1.0, 0.15, 0.15);
    },
    { w: 1.85, h: 1.42 }
  );
  return { pts: snapFoot(pts), paint };
}

// ---- 12. Low Smaller Potted Botanical Filler (`fanCard`)
export function buildSmallPottedFern(H, { x = 0, z = 0, scale = 1, seed = 131 } = {}) {
  const print = H.cardOpts(x, z, scale, null, 0.95);
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.terracottaDeep);
      D.poly(g, [
        [-0.38, 0],
        [0.38, 0],
        [0.48, 0.6],
        [-0.48, 0.6],
      ]);
      g.fillStyle = ink(PALETTE.wallWarmWhite);
      D.rect(g, -0.5, 0.54, 1.0, 0.14, 0.04);
      g.fillStyle = ink(PALETTE.foliageDeep);
      D.ell(g, 0, 0.94, 0.64, 0.38);
      g.fillStyle = ink(PALETTE.foliageLight);
      D.ell(g, -0.26, 1.04, 0.38, 0.25, -0.35);
      D.ell(g, 0.26, 1.04, 0.38, 0.25, 0.35);
      g.fillStyle = ink(PALETTE.roseMid);
      D.ell(g, 0, 1.2, 0.2, 0.17);
    },
    { w: 1.56, h: 1.54 }
  );
  return fanCard(snapFoot(pts), { ...print, seed, paint });
}

// ---- 13. Cozy Woven Floor Pouf Cushion (`layeredCard`)
export function buildFloorPouf(H, { x = 0, z = 0, seed = 143 } = {}) {
  const r = P2.rng(seed);
  const print = H.cardOpts(x, z, 1, null, 0.95);
  const pts = snapFoot(P2.shape.mound(r, { w: 1.9, h: 0.82, lobes: 3, depth: 0.06 }));
  const paint = (P) => {
    P.gradient(PALETTE.terracottaMid, PALETTE.terracottaDeep, 0.45);
    P.felt(0.8);
    P.layer(rrectPts(-0.82, 0.28, 1.64, 0.19, 0.07), PALETTE.wallWarmWhite, {
      lip: 0.7,
      depth: 0.7,
    });
    P.innerShade(PALETTE.oakDark, { alpha: 0.26, blurPx: 8 });
  };
  return layeredCard(
    [
      { pts, paint, z: -0.15 },
      { pts, paint, z: 0.13 },
    ],
    { ...print, seed }
  );
}

// ---- 14. Sleeping Cream-and-Terracotta Cat curled on the Sunny Rug (`paper-life` `perch`)
export function makeSleepingRoomCat(seed = 157) {
  const [pts, paint] = P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.wallWarmWhite);
      D.rect(g, -0.54, 0, 1.08, 0.2, 0.06);
      D.ell(g, 0.04, 0.3, 0.56, 0.3);
      g.fillStyle = ink(PALETTE.terracottaMid);
      D.ell(g, 0.22, 0.36, 0.26, 0.17, -0.2);
      D.ell(g, 0.44, 0.17, 0.23, 0.12, 0.15);
      g.fillStyle = ink(PALETTE.wallWarmWhite);
      D.ell(g, -0.35, 0.38, 0.25, 0.23);
      D.poly(g, [
        [-0.52, 0.5],
        [-0.37, 0.54],
        [-0.48, 0.7],
      ]);
      D.poly(g, [
        [-0.29, 0.54],
        [-0.15, 0.5],
        [-0.21, 0.7],
      ]);
      g.fillStyle = ink(PALETTE.ink, 'print');
      D.rect(g, -0.45, 0.36, 0.08, 0.03, 0.01);
      D.rect(g, -0.31, 0.36, 0.08, 0.03, 0.01);
    },
    { w: 1.45, h: 0.88 }
  );
  return { pts: snapFoot(pts), paint };
}
