// Written for Video Creator V2 using the papercraft library (MIT, commit 30e9aaf).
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

// Palette dedicated to Silver Night Garden:
// indigo / night-blue floor, silver-white blossoms & moon, soft lilac, mint-eucalyptus foliage, tiny warm firefly gold.
export const PALETTE = {
  stock: '#f7f4f2',
  ground: '#3e507a',
  washDeep: '#2b3a60',
  washMid: '#495c89',
  washCool: '#3a547a',
  washLilac: '#504e7c',
  bedMoss: '#3a5c68',
  pathBed: '#7d8ead',
  pathLight: '#b9c6de',
  stoneLight: '#e4e7f2',
  stoneMid: '#aebad1',
  stoneDark: '#697899',
  pondRim: '#9aa9c7',
  pondWater: '#21345e',
  pondDeep: '#152345',
  pondRipple: '#dde7fa',
  moonSilver: '#f5f4fa',
  moonGlow: '#dfe5f5',
  moonShadow: '#9aaad0',
  cloudSilver: '#ced5e8',
  cloudIndigo: '#586894',
  petalWhite: '#f7f5fa',
  petalCream: '#eaeaf5',
  lilacPale: '#d4c7f0',
  lilacMid: '#b29fe0',
  lilacDeep: '#7f6cb3',
  mintLight: '#97cebf',
  mintMid: '#6ba899',
  mintDeep: '#457a6f',
  mintShadow: '#2c544e',
  cypressMid: '#3a6268',
  cypressDeep: '#25434c',
  bark: '#2a3352',
  iron: '#242e4c',
  ironLight: '#5a6a91',
  amberGlow: '#ffd87d',
  amberSoft: '#ffe9ad',
  ink: '#1a223b',
};

const snapBase = (pts, eps = 0.03) =>
  pts.map(([x, y]) => [x, y < eps ? 0 : y]);

const drawFivePetalFlower = (g, cx, cy, rad, rot = 0) => {
  for (let k = 0; k < 5; k++) {
    const a = rot + (k * PI * 2) / 5;
    g.beginPath();
    g.ellipse(
      cx + Math.cos(a) * rad * 0.56,
      cy + Math.sin(a) * rad * 0.56,
      rad * 0.46,
      rad * 0.34,
      a,
      0,
      PI * 2
    );
    g.fill();
  }
};

// 1. Pop-up silver moon standee: 3 layered cards rising on a single hinge behind the arch.
// A wide billowy night-cloud mound cradles a soft silver-blue halo and the luminous cratered silver moon disc.
export function buildSilverMoonStandee(H, { x, z, scale = 1, yaw = 0 } = {}) {
  const r0 = P2.rng(401);
  const stalkBackPts = snapBase(
    P2.roughen(
      P2.fromDrawing(
        (g) => {
          D.ell(g, 0, 1.62, 4.1, 1.48);
          D.ell(g, -2.55, 1.25, 1.82, 1.12);
          D.ell(g, 2.55, 1.28, 1.82, 1.14);
          D.ell(g, -1.5, 2.6, 1.75, 1.25);
          D.ell(g, 1.5, 2.65, 1.75, 1.25);
          D.rect(g, -1.25, 0.05, 2.5, 4.3, 0.25);
          D.ell(g, 0, 7.15, 3.62, 3.62);
        },
        { w: 10.8, h: 11.8, name: 'moon-halo-back' }
      ),
      r0,
      { amp: 0.008 }
    )
  );
  const paintHaloBack = (P) => {
    P.gradient(PALETTE.cloudIndigo, PALETTE.washDeep, 0.55);
    P.felt(0.6);
    P.layer(
      (g) => {
        g.beginPath();
        g.arc(0, 7.15, 3.42, 0, PI * 2);
        g.fill();
      },
      PALETTE.moonShadow,
      { rim: 0.7, lip: 0.7 }
    );
    P.layer(
      (g) => {
        g.beginPath();
        g.ellipse(-1.7, 2.25, 1.55, 0.92, 0.08, 0, PI * 2);
        g.ellipse(1.65, 2.3, 1.55, 0.94, -0.06, 0, PI * 2);
        g.ellipse(0, 2.85, 1.85, 1.05, 0, 0, PI * 2);
        g.fill();
      },
      P2.shade(PALETTE.cloudIndigo, 0.14),
      { lip: 0.65, shadow: 0.55 }
    );
    P.innerShade(PALETTE.ink, { alpha: 0.36, blurPx: 9 });
  };

  const r1 = P2.rng(409);
  const moonMidPts = snapBase(
    P2.roughen(
      P2.fromDrawing(
        (g) => {
          D.rect(g, -0.88, 0, 1.76, 4.35, 0.18);
          D.ell(g, 0, 7.15, 3.16, 3.16);
        },
        { w: 7.0, h: 10.9, name: 'moon-disc' }
      ),
      r1,
      { amp: 0.006 }
    )
  );
  const paintMoonMid = (P) => {
    P.fill(PALETTE.cloudIndigo);
    P.felt(0.55);
    P.layer(
      (g) => {
        g.beginPath();
        g.arc(0, 7.15, 3.1, 0, PI * 2);
        g.fill();
      },
      PALETTE.moonSilver,
      { rim: 0.8, lip: 0.85, shadow: 0.9 }
    );
    // Soft asymmetrical lunar maria on the silver moon (natural crescent distribution, not clustered in center)
    P.layer(
      (g) => {
        for (const [cx, cy, rx, ry, a] of [
          [-1.18, 7.92, 0.88, 0.56, -0.42],
          [-1.42, 6.68, 0.64, 0.44, 0.35],
          [1.08, 6.42, 0.72, 0.48, -0.28],
          [0.76, 8.28, 0.48, 0.32, 0.25],
        ]) {
          g.beginPath();
          g.ellipse(cx, cy, rx, ry, a, 0, PI * 2);
          g.fill();
        }
      },
      PALETTE.moonGlow,
      { lip: 0.5, shadow: 0.38 }
    );
    P.layer(
      (g) => {
        for (const [cx, cy, cr] of [
          [-0.52, 8.56, 0.22],
          [1.46, 7.38, 0.24],
          [-0.36, 5.78, 0.2],
        ]) {
          g.beginPath();
          g.arc(cx, cy, cr, 0, PI * 2);
          g.fill();
        }
      },
      P2.mix(PALETTE.moonShadow, PALETTE.lilacPale, 0.5),
      { lip: 0.45, shadow: 0.35 }
    );
    P.glow((g) => {
      g.fillStyle = 'rgba(255,252,245,0.44)';
      g.beginPath();
      g.arc(0, 7.15, 2.94, 0, PI * 2);
      g.fill();
    });
  };

  const r2 = P2.rng(419);
  const cloudFrontPts = snapBase(
    P2.roughen(
      P2.shape.mound(r2, { w: 8.8, h: 4.15, lobes: 7, depth: 0.22 }),
      r2,
      { amp: 0.009 }
    )
  );
  const paintCloudFront = (P) => {
    P.gradient(PALETTE.cloudIndigo, PALETTE.washDeep, 0.55);
    P.felt(0.65);
    P.layer(
      (g) => {
        for (const [cx, cy, rx, ry] of [
          [-2.1, 1.85, 1.45, 0.86],
          [0.0, 2.45, 1.85, 1.06],
          [2.05, 1.8, 1.4, 0.84],
        ]) {
          g.beginPath();
          g.ellipse(cx, cy, rx, ry, 0, 0, PI * 2);
          g.fill();
        }
      },
      PALETTE.cloudSilver,
      { lip: 0.75, shadow: 0.65 }
    );
    P.layer(
      (g) => {
        for (const [cx, cy, rx, ry] of [
          [-0.95, 1.35, 1.15, 0.62],
          [0.95, 1.3, 1.1, 0.6],
        ]) {
          g.beginPath();
          g.ellipse(cx, cy, rx, ry, 0, 0, PI * 2);
          g.fill();
        }
      },
      PALETTE.lilacPale,
      { lip: 0.7, shadow: 0.55 }
    );
    P.innerShade(PALETTE.ink, { alpha: 0.34, blurPx: 8 });
  };

  const opts = {
    ...H.cardOpts(x, z, scale),
    glowColor: '#dce8ff',
    glow: 1.05,
  };
  const node = layeredCard(
    [
      { pts: stalkBackPts, paint: paintHaloBack, z: 0 },
      { pts: moonMidPts, paint: paintMoonMid, z: 0.34 },
      { pts: cloudFrontPts, paint: paintCloudFront, z: 0.68 },
    ],
    opts
  );
  const handle = H.popup(null, null, {
    node,
    height: 11.0,
    x,
    z,
    yaw,
    scale,
    solid: 2.2,
    effects: 1,
  });
  H.glowing(handle.group);
  return handle;
}

// 2. Vine-draped silver-stone garden arch gateway:
// Two folded stone piers + central arched stone card with a real cut archway hole + front/rear climbing vine & blossom cards.
export function buildVineArchGateway(H, { x, z, yaw = -0.14, scale = 1 } = {}) {
  const r = P2.rng(503);
  const archW = 6.6;
  const archH = 7.1;
  const openW = 3.2;
  const openLegH = 3.55;

  const outerPts = snapBase(
    P2.roughen(
      (() => {
        const pts = [
          [-archW / 2 - 0.25, 0],
          [archW / 2 + 0.25, 0],
          [archW / 2 + 0.1, 4.3],
        ];
        for (let i = 0; i <= 24; i++) {
          const a = (i / 24) * PI;
          pts.push([
            Math.cos(a) * (archW / 2 + 0.18),
            4.3 + Math.sin(a) * (archH - 4.3),
          ]);
        }
        pts.push([-archW / 2 - 0.1, 4.3]);
        return pts;
      })(),
      r,
      { amp: 0.008 }
    )
  );

  // Real cut hole for the archway portal so the moonlit path and distant silver moon/garden show right through it
  const holePts = (() => {
    const pts = [
      [-openW / 2, 0.08],
      [openW / 2, 0.08],
      [openW / 2, openLegH],
    ];
    for (let i = 1; i < 18; i++) {
      const a = (i / 18) * PI;
      pts.push([
        Math.cos(a) * (openW / 2),
        openLegH + Math.sin(a) * 1.65,
      ]);
    }
    pts.push([-openW / 2, openLegH]);
    return pts;
  })();

  const paintArchStone = (P) => {
    P.gradient(PALETTE.stoneLight, PALETTE.stoneMid, 0.55);
    P.felt(0.75);
    P.marks('brick', {
      color: PALETTE.stoneDark,
      alpha: 0.52,
      size: 0.075,
      density: 0.9,
    });
    // Carved arch keystone & Ashlar blocks around the portal
    P.layer(
      (g) => {
        for (let i = 0; i <= 8; i++) {
          const a = (0.1 + (0.8 * i) / 8) * PI;
          const rad = openW / 2 + 0.42;
          const cx = Math.cos(a) * rad;
          const cy = openLegH + Math.sin(a) * 2.02;
          g.beginPath();
          g.ellipse(cx, cy, 0.34, 0.24, a - PI / 2, 0, PI * 2);
          g.fill();
        }
        // Pillar plinth caps
        D.rect(g, -archW / 2 - 0.18, 0.05, 1.65, 0.55, 0.08);
        D.rect(g, archW / 2 - 1.47, 0.05, 1.65, 0.55, 0.08);
      },
      PALETTE.moonSilver,
      { lip: 0.8, shadow: 0.75 }
    );
    // Climbing vine tendrils directly printed on the stone
    P.layer(
      (g) => {
        for (const side of [-1, 1]) {
          for (let k = 0; k < 7; k++) {
            const ly = 0.8 + k * 0.78;
            const lx = side * (openW / 2 + 0.78 + Math.sin(k * 1.3) * 0.25);
            P2.fillLeaf(g, lx, ly, 0.62, side * (0.5 + (k % 2) * 0.45));
          }
        }
      },
      PALETTE.mintDeep,
      { lip: 0.65, shadow: 0.6 }
    );
    P.innerShade(PALETTE.ink, { alpha: 0.36, blurPx: 8 });
  };

  // Draping vine & white/lilac flower garland card hanging over the arch crown
  const garlandPts = snapBase(
    P2.roughen(
      P2.fromDrawing(
        (g) => {
          D.rect(g, -archW / 2 + 0.05, 0, 1.05, 4.7, 0.25);
          D.rect(g, archW / 2 - 1.1, 0, 1.05, 4.7, 0.25);
          for (let i = 0; i <= 12; i++) {
            const a = (i / 12) * PI;
            D.ell(
              g,
              Math.cos(a) * (archW / 2 - 0.35),
              4.35 + Math.sin(a) * 2.35,
              0.82,
              0.72
            );
          }
        },
        { w: archW + 2.2, h: archH + 1.6, name: 'arch-garland' }
      ),
      r,
      { amp: 0.01 }
    )
  );

  const garlandHoles = [
    (() => {
      const hw = openW / 2 + 0.36;
      const pts = [
        [-hw, 0.1],
        [hw, 0.1],
        [hw, openLegH + 0.05],
      ];
      for (let i = 1; i < 18; i++) {
        const a = (i / 18) * PI;
        pts.push([
          Math.cos(a) * hw,
          openLegH + 0.05 + Math.sin(a) * 1.92,
        ]);
      }
      pts.push([-hw, openLegH + 0.05]);
      return pts;
    })(),
  ];

  const paintGarland = (P) => {
    const rr = P.r;
    P.gradient(PALETTE.mintMid, PALETTE.mintDeep, 0.6);
    P.felt(0.7);
    P.layer(
      (g) => {
        for (let i = 0; i <= 18; i++) {
          const a = (i / 18) * PI;
          const cx = Math.cos(a) * (archW / 2 - 0.38) + (rr() - 0.5) * 0.25;
          const cy = 4.35 + Math.sin(a) * 2.25 + (rr() - 0.5) * 0.25;
          P2.fillLeaf(g, cx, cy, 0.68, a + (rr() - 0.5) * 0.8);
        }
        for (const side of [-1, 1]) {
          for (let y = 0.7; y < 4.3; y += 0.65) {
            P2.fillLeaf(
              g,
              side * (archW / 2 - 0.55) + (rr() - 0.5) * 0.2,
              y,
              0.6,
              side * 0.6
            );
          }
        }
      },
      PALETTE.mintLight,
      { lip: 0.7, shadow: 0.65 }
    );
    // White moonflowers & pale lilac blossoms along the vine arch
    P.layer(
      (g) => {
        for (let i = 0; i <= 11; i++) {
          const a = (0.06 + (0.88 * i) / 11) * PI;
          const cx = Math.cos(a) * (archW / 2 - 0.35);
          const cy = 4.38 + Math.sin(a) * 2.22;
          if (i % 2 === 0) drawFivePetalFlower(g, cx, cy, 0.38, i * 0.5);
        }
        for (const side of [-1, 1]) {
          drawFivePetalFlower(g, side * (archW / 2 - 0.52), 2.1, 0.34, 0.3);
          drawFivePetalFlower(g, side * (archW / 2 - 0.48), 3.4, 0.36, 0.9);
        }
      },
      PALETTE.petalWhite,
      { lip: 0.8, shadow: 0.75 }
    );
    P.layer(
      (g) => {
        for (let i = 1; i <= 10; i += 2) {
          const a = (0.06 + (0.88 * i) / 11) * PI;
          const cx = Math.cos(a) * (archW / 2 - 0.42);
          const cy = 4.25 + Math.sin(a) * 2.1;
          drawFivePetalFlower(g, cx, cy, 0.32, i * 0.7);
        }
      },
      PALETTE.lilacPale,
      { lip: 0.7, shadow: 0.6 }
    );
    P.innerShade(PALETTE.ink, { alpha: 0.3, blurPx: 6 });
  };

  const baseOpts = H.cardOpts(x, z, scale);
  const group = new H.THREE.Group();
  const mainStone = makeCard(outerPts, {
    ...baseOpts,
    thickness: 0.16,
    seed: 517,
    paint: paintArchStone,
    holes: [holePts],
    back: 'mirror',
  });
  const frontGarland = makeCard(garlandPts, {
    ...baseOpts,
    seed: 523,
    paint: paintGarland,
    holes: garlandHoles,
    back: 'mirror',
  });
  frontGarland.position.z = 0.24;
  group.add(mainStone, frontGarland);

  // Two folded 3D stone pier plinths flanking the arch base so it reads as true 3D masonry from every glide angle
  const pierPrint = (P) => {
    P.gradient(PALETTE.stoneLight, PALETTE.stoneDark, 0.5);
    P.felt(0.7);
    P.marks('brick', { color: PALETTE.ink, alpha: 0.42, size: 0.14 });
    P.innerShade(PALETTE.ink, { alpha: 0.35, blurPx: 5 });
  };
  const piers = [-archW / 2 + 0.52, archW / 2 - 0.52].map((px, idx) => {
    const pNode = prismFold(
      [
        [-0.62, 0],
        [0.62, 0],
        [0.62, -0.78],
        [-0.62, -0.78],
      ],
      {
        h: 2.35,
        roof: 'flat',
        paper: H.paper,
        seed: 540 + idx * 11,
        paints: { wall: pierPrint, roof: pierPrint },
        print: baseOpts,
        center: true,
      }
    );
    pNode.position.set(px, 0, 0.06);
    group.add(pNode);
    return pNode;
  });
  group.userData.follow = (p) => {
    for (const pr of piers) pr.userData.follow?.(p);
  };

  return H.popup(null, null, {
    node: group,
    height: archH,
    x,
    z,
    yaw,
    scale,
    solid: 2.8,
    effects: 1,
  });
}

// 3. Silver-blossom round-crowned tree (slotted full cross)
export function makeSilverBlossomTree(rnd) {
  const h = 7.2 + rnd() * 2.0;
  const w = h * (0.76 + rnd() * 0.1);
  const trunkW = w * 0.15;
  const crownR = w * 0.48;
  const pts = snapBase(
    P2.roughen(
      P2.shape.radial(rnd, {
        cx: 0,
        cy: h - crownR * 0.96,
        rx: crownR,
        ry: crownR * 0.88,
        lobes: 7 + Math.floor(rnd() * 3),
        depth: 0.16,
        stalk: { w: trunkW, base: 0 },
      }),
      rnd,
      { amp: 0.008 }
    )
  );
  const leafBase = rnd() < 0.55 ? PALETTE.mintMid : PALETTE.mintDeep;
  const blossomCol = rnd() < 0.65 ? PALETTE.petalWhite : PALETTE.lilacPale;
  const paint = (P) => {
    const rr = P.r;
    const crownY = h - crownR * 0.96;
    P.gradient(P2.shade(leafBase, 0.12), P2.shade(leafBase, -0.18), 0.55);
    P.felt(0.75);
    // Trunk and spreading branches
    P.layer(
      (g) => {
        P2.fillLimb(g, 0, 0, 0, crownY * 0.72, trunkW * 0.52, trunkW * 0.24);
        for (const [ang, len] of [
          [-0.85, 0.68],
          [-0.38, 0.76],
          [0.32, 0.74],
          [0.82, 0.66],
          [-1.18, 0.52],
          [1.15, 0.52],
        ]) {
          const y0 = crownY * 0.56;
          P2.fillLimb(
            g,
            0,
            y0,
            Math.sin(ang) * crownR * len,
            y0 + Math.cos(ang) * crownR * len * 0.85,
            trunkW * 0.22,
            trunkW * 0.07
          );
        }
      },
      PALETTE.bark,
      { lip: 0.6, shadow: 0.7 }
    );
    // Big countable silver-mint leaves
    P.layer(
      (g) => {
        for (let i = 0; i < 18; i++) {
          const a = (i / 18) * PI * 2 + rr() * 0.25;
          const rad = crownR * (0.28 + 0.56 * Math.sqrt((i % 7) / 7 + rr() * 0.12));
          const lx = Math.cos(a) * rad * 0.86;
          const ly = crownY + Math.sin(a) * rad * 0.74;
          if (ly > h * 0.28) {
            P2.fillLeaf(g, lx, ly, crownR * 0.26, a + 0.4);
          }
        }
      },
      PALETTE.mintLight,
      { lip: 0.75, shadow: 0.7 }
    );
    // Contrasting silver-white / pale-lilac five-petal blossoms
    P.layer(
      (g) => {
        for (let i = 0; i < 11; i++) {
          const a = (i / 11) * PI * 2 + 0.35;
          const rad = crownR * (0.25 + 0.55 * ((i * 3) % 7) / 7);
          const fx = Math.cos(a) * rad * 0.82;
          const fy = crownY + Math.sin(a) * rad * 0.7;
          if (fy > h * 0.34) {
            drawFivePetalFlower(g, fx, fy, crownR * 0.13, i * 0.6);
          }
        }
      },
      blossomCol,
      { lip: 0.8, shadow: 0.75 }
    );
    P.innerShade(PALETTE.ink, { alpha: 0.38, blurPx: 9 });
  };
  return [pts, paint];
}

// 4. Slender tiered moonlit cypress / juniper (slotted full cross)
export function makeNightCypress(rnd) {
  const h = 7.8 + rnd() * 2.2;
  const w = h * 0.46;
  const tiers = 4;
  const pts = snapBase(
    P2.roughen(
      P2.fromDrawing(
        (g) => {
          D.rect(g, -w * 0.13, 0, w * 0.26, h * 0.22);
          for (let t = 0; t < tiers; t++) {
            const u = t / tiers;
            const tw = w * (1 - u * 0.58);
            const y0 = h * (0.14 + u * 0.62);
            const th = h * (0.34 - u * 0.04);
            D.poly(g, [
              [-tw / 2, y0],
              [tw / 2, y0],
              [tw * 0.16, y0 + th],
              [-tw * 0.16, y0 + th],
            ]);
          }
          D.ell(g, 0, h * 0.88, w * 0.16, h * 0.11);
        },
        { w: w + 0.4, h: h + 0.3, name: 'night-cypress' }
      ),
      rnd,
      { amp: 0.008 }
    )
  );
  const paint = (P) => {
    P.gradient(PALETTE.cypressMid, PALETTE.cypressDeep, 0.5);
    P.felt(0.7);
    P.layer(
      (g) => {
        D.rect(g, -w * 0.11, 0, w * 0.22, h * 0.18);
      },
      PALETTE.bark,
      { lip: 0.5 }
    );
    for (let t = 0; t < tiers; t++) {
      const u = t / tiers;
      const tw = w * (0.94 - u * 0.54);
      const y0 = h * (0.16 + u * 0.61);
      const th = h * 0.22;
      const col = P2.mix(PALETTE.cypressMid, PALETTE.mintLight, 0.16 + u * 0.22);
      P.layer(
        (g) => {
          D.poly(g, [
            [-tw / 2, y0],
            [tw / 2, y0],
            [tw * 0.24, y0 + th],
            [-tw * 0.24, y0 + th],
          ]);
        },
        col,
        { rim: 0.65, lip: 0.75, shadow: 0.75 }
      );
    }
    P.marks('tick', {
      color: PALETTE.moonSilver,
      alpha: 0.34,
      size: 0.045,
      angle: 1.2,
    });
    P.innerShade(PALETTE.ink, { alpha: 0.4, blurPx: 8 });
  };
  return [pts, paint];
}

// 5. Round-leaf bush stack ("bụi lá tròn"): 2-card layeredCard with bold coin-shaped eucalyptus leaves & buds
export function buildRoundLeafBushStack(
  H,
  rnd,
  x,
  z,
  { yaw = null, scale = 1, sway = 0.55, res = 1 } = {}
) {
  const w = 5.0 + rnd() * 1.8;
  const h = w * 0.46;
  const outerCol = rnd() < 0.5 ? PALETTE.mintDeep : PALETTE.cypressMid;
  const innerCol = P2.mix(outerCol, PALETTE.mintLight, 0.52);
  const budCol = rnd() < 0.6 ? PALETTE.petalWhite : PALETTE.lilacPale;

  const backPts = snapBase(
    P2.roughen(P2.shape.mound(rnd, { w, h, lobes: 7, depth: 0.19 }), rnd)
  );
  const frontPts = snapBase(
    P2.roughen(
      P2.shape.mound(rnd, { w: w * 0.76, h: h * 0.74, lobes: 6, depth: 0.15 }),
      rnd
    )
  );

  const paintBack = (P) => {
    P.gradient(P2.shade(outerCol, 0.08), P2.shade(outerCol, -0.2), 0.55);
    P.felt(0.75);
    P.layer(
      (g) => {
        for (let i = 0; i < 11; i++) {
          const a = (0.12 + (0.76 * i) / 10) * PI;
          const cx = Math.cos(a) * w * 0.36;
          const cy = h * 0.22 + Math.sin(a) * h * 0.58;
          g.beginPath();
          g.arc(cx, cy, w * 0.075, 0, PI * 2);
          g.fill();
        }
      },
      P2.mix(outerCol, PALETTE.mintLight, 0.28),
      { lip: 0.65, shadow: 0.6 }
    );
    P.innerShade(PALETTE.ink, { alpha: 0.38, blurPx: 7 });
  };

  const paintFront = (P) => {
    const rr = P.r;
    P.gradient(P2.shade(innerCol, 0.1), P2.shade(innerCol, -0.14), 0.55);
    P.felt(0.7);
    // Stems fanning from the base
    P.layer(
      (g) => {
        for (const ang of [-0.7, -0.25, 0.25, 0.7]) {
          P2.fillLimb(
            g,
            0,
            0.05,
            Math.sin(ang) * w * 0.26,
            h * 0.48,
            0.12,
            0.05
          );
        }
      },
      PALETTE.mintShadow,
      { lip: 0.45 }
    );
    // Countable round coin-leaves ("bụi lá tròn")
    P.layer(
      (g) => {
        for (let i = 0; i < 12; i++) {
          const ux = ((i % 4) - 1.5) * w * 0.15 + (rr() - 0.5) * 0.22;
          const uy = h * (0.16 + Math.floor(i / 4) * 0.19) + (rr() - 0.5) * 0.14;
          if (Math.hypot(ux / (w * 0.34), uy / (h * 0.68)) < 0.95) {
            g.beginPath();
            g.arc(ux, Math.max(0.22, uy), w * 0.068, 0, PI * 2);
            g.fill();
          }
        }
      },
      PALETTE.moonGlow,
      { lip: 0.75, shadow: 0.65 }
    );
    // Contrasting white / pale-lilac pearl buds
    P.layer(
      (g) => {
        for (const [bx, by] of [
          [-w * 0.18, h * 0.42],
          [0, h * 0.54],
          [w * 0.19, h * 0.38],
          [-w * 0.07, h * 0.28],
        ]) {
          g.beginPath();
          g.arc(bx, by, w * 0.036, 0, PI * 2);
          g.fill();
        }
      },
      budCol,
      { lip: 0.8, shadow: 0.6 }
    );
    P.innerShade(PALETTE.ink, { alpha: 0.3, blurPx: 6 });
  };

  const node = layeredCard(
    [
      { pts: backPts, paint: paintBack, z: 0 },
      { pts: frontPts, paint: paintFront, z: 0.36 },
    ],
    H.cardOpts(x, z, scale, null, res)
  );
  return H.popup(null, null, {
    node,
    height: h,
    x,
    z,
    yaw,
    scale,
    sway,
  });
}

// 6. White paper flower cluster ("hoa giấy trắng")
export function makeWhitePaperFlowers(rnd) {
  const w = 4.6 + rnd() * 1.4;
  const h = 2.0 + rnd() * 0.65;
  const pts = snapBase(
    P2.roughen(P2.shape.mound(rnd, { w, h, lobes: 9, depth: 0.22 }), rnd)
  );
  const paint = (P) => {
    const rr = P.r;
    P.gradient(PALETTE.mintMid, PALETTE.mintShadow, 0.55);
    P.felt(0.75);
    P.layer(
      (g) => {
        for (let i = 0; i < 9; i++) {
          const lx = (i / 8 - 0.5) * w * 0.76;
          const ly = h * (0.2 + 0.35 * Math.sin((i / 8) * PI));
          P2.fillLeaf(g, lx, ly, w * 0.13, (i - 4) * 0.22);
        }
      },
      PALETTE.mintLight,
      { lip: 0.65, shadow: 0.6 }
    );
    const spots = [
      [-w * 0.28, h * 0.44, 0.44],
      [-w * 0.1, h * 0.66, 0.5],
      [w * 0.11, h * 0.58, 0.48],
      [w * 0.29, h * 0.4, 0.42],
      [0, h * 0.32, 0.38],
    ];
    P.layer(
      (g) => {
        for (const [fx, fy, fr] of spots) {
          drawFivePetalFlower(g, fx, fy, fr, rr() * PI);
        }
      },
      PALETTE.petalWhite,
      { lip: 0.85, shadow: 0.8 }
    );
    P.layer(
      (g) => {
        for (const [fx, fy, fr] of spots) {
          g.beginPath();
          g.arc(fx, fy, fr * 0.24, 0, PI * 2);
          g.fill();
        }
      },
      PALETTE.lilacMid,
      { lip: 0.5 }
    );
    P.innerShade(PALETTE.ink, { alpha: 0.32, blurPx: 6 });
  };
  return [pts, paint];
}

// 7. Pale lilac hydrangea / moon-verbena mound
export function makeLilacBlossoms(rnd) {
  const w = 4.0 + rnd() * 1.2;
  const h = 1.9 + rnd() * 0.6;
  const pts = snapBase(
    P2.roughen(P2.shape.mound(rnd, { w, h, lobes: 8, depth: 0.2 }), rnd)
  );
  const paint = (P) => {
    const rr = P.r;
    P.gradient(PALETTE.mintDeep, PALETTE.ink, 0.55);
    P.felt(0.7);
    P.layer(
      (g) => {
        for (const [cx, cy, rad] of [
          [-w * 0.22, h * 0.48, h * 0.34],
          [0.04, h * 0.62, h * 0.38],
          [w * 0.24, h * 0.44, h * 0.32],
        ]) {
          g.beginPath();
          g.arc(cx, cy, rad, 0, PI * 2);
          g.fill();
        }
      },
      PALETTE.lilacMid,
      { lip: 0.75, shadow: 0.75 }
    );
    P.layer(
      (g) => {
        for (let i = 0; i < 14; i++) {
          const a = (i / 14) * PI * 2;
          const fx = (i % 3 - 1) * w * 0.21 + Math.cos(a) * 0.24;
          const fy = h * (0.42 + (i % 2) * 0.18) + Math.sin(a) * 0.14;
          drawFivePetalFlower(g, fx, fy, 0.2 + rr() * 0.06, i * 0.4);
        }
      },
      PALETTE.lilacPale,
      { lip: 0.8, shadow: 0.55 }
    );
    P.innerShade(PALETTE.ink, { alpha: 0.34, blurPx: 6 });
  };
  return [pts, paint];
}

// 8. Low stone garden lantern (with warm glowing paper chamber for dusk & night; zero text/symbols)
export function makeStoneLantern(rnd) {
  const pts = snapBase(
    P2.roughen(
      P2.fromDrawing(
        (g) => {
          D.rect(g, -0.58, 0, 1.16, 0.36, 0.08);
          D.rect(g, -0.24, 0.3, 0.48, 1.25, 0.06);
          D.rect(g, -0.52, 1.48, 1.04, 0.22, 0.05);
          D.rect(g, -0.44, 1.66, 0.88, 0.72, 0.06);
          D.poly(g, [
            [-0.84, 2.34],
            [0.84, 2.34],
            [0.24, 2.86],
            [-0.24, 2.86],
          ]);
          D.ell(g, 0, 2.98, 0.18, 0.18);
        },
        { w: 1.85, h: 3.25, name: 'stone-lantern' }
      ),
      rnd,
      { amp: 0.007 }
    )
  );
  const paint = (P) => {
    P.gradient(PALETTE.stoneLight, PALETTE.stoneDark, 0.52);
    P.felt(0.75);
    P.marks('dot', {
      color: PALETTE.ink,
      alpha: 0.35,
      size: 0.04,
      density: 0.7,
    });
    // Cap & shelf layers
    P.layer(
      (g) => {
        D.poly(g, [
          [-0.8, 2.35],
          [0.8, 2.35],
          [0.22, 2.84],
          [-0.22, 2.84],
        ]);
        D.rect(g, -0.5, 1.5, 1.0, 0.18, 0.04);
      },
      PALETTE.moonSilver,
      { lip: 0.8, shadow: 0.7 }
    );
    // Warm amber paper window pane inside the lantern chamber
    P.layer(
      (g) => {
        D.rect(g, -0.26, 1.78, 0.22, 0.46, 0.04);
        D.rect(g, 0.04, 1.78, 0.22, 0.46, 0.04);
      },
      PALETTE.amberGlow,
      { lip: 0.4, shadow: 0.5 }
    );
    P.glow((g) => {
      g.fillStyle = '#ffffff';
      g.fillRect(-0.26, 1.78, 0.22, 0.46);
      g.fillRect(0.04, 1.78, 0.22, 0.46);
    });
    P.innerShade(PALETTE.ink, { alpha: 0.38, blurPx: 5 });
  };
  return [pts, paint];
}

// 9. Open 3D carved silver-stone garden bench (platform parallel fold)
export function buildStoneBench(H, x, z, { yaw = 0.25, seed = 611 } = {}) {
  const bw = 3.3;
  const bd = 1.25;
  const bh = 0.98;
  const legFace = P2.fromDrawing(
    (g) => {
      D.rect(g, -bw / 2, bh - 0.22, bw, 0.22);
      D.rect(g, -bw / 2 + 0.22, 0, 0.48, bh);
      D.rect(g, bw / 2 - 0.7, 0, 0.48, bh);
    },
    { w: bw + 0.1, h: bh + 0.05, name: 'bench-legs' }
  );
  const stoneSlabPrint = (P) => {
    P.gradient(PALETTE.stoneLight, PALETTE.stoneMid, 0.5);
    P.felt(0.75);
    P.marks('brick', { color: PALETTE.stoneDark, alpha: 0.45, size: 0.14 });
    P.layer(
      (g) => {
        D.rect(g, P.box.x0 + 0.18, P.box.y0 + 0.14, P.box.w - 0.36, P.box.h - 0.28, 0.08);
      },
      PALETTE.moonSilver,
      { lip: 0.75, shadow: 0.55 }
    );
    P.innerShade(PALETTE.ink, { alpha: 0.32, blurPx: 5 });
  };
  const node = platform({
    w: bw,
    d: bd,
    h: bh,
    paper: H.paper,
    seed,
    facePts: legFace,
    supportPts: legFace.map(([px, py]) => [px * 0.9, py - bh]),
    paints: {
      face: stoneSlabPrint,
      deck: stoneSlabPrint,
      support: stoneSlabPrint,
    },
    print: H.cardOpts(x, z),
  });
  return H.popup(null, null, {
    node,
    height: bh,
    x,
    z,
    yaw,
    level: true,
    solid: 1.5,
  });
}

// 10. Octagonal silver-stone flower planter plinth (prismFold with white paper blossoms on top — zero jewelry)
export function buildGardenBasinPlinth(H, x, z, { seed = 641 } = {}) {
  const fp = P2.shape.ngon(8, 1.12);
  const wallPaint = (P) => {
    P.gradient(PALETTE.stoneLight, PALETTE.stoneDark, 0.5);
    P.felt(0.7);
    P.layer(
      (g) => {
        D.rect(g, P.box.x0 + 0.08, P.box.y0 + 0.2, P.box.w - 0.16, P.box.h - 0.4, 0.06);
      },
      PALETTE.stoneMid,
      { lip: 0.7, shadow: 0.5 }
    );
    P.innerShade(PALETTE.ink, { alpha: 0.35, blurPx: 4 });
  };
  const planterTopPaint = (P) => {
    P.fill(PALETTE.mintDeep);
    P.felt(0.65);
    P.layer(
      (g) => {
        for (let i = 0; i < 6; i++) {
          const a = (i / 6) * PI * 2;
          P2.fillLeaf(g, Math.cos(a) * 0.45, 1.0 + Math.sin(a) * 0.45, 0.48, a);
        }
      },
      PALETTE.mintLight,
      { lip: 0.65, shadow: 0.5 }
    );
    P.layer(
      (g) => {
        drawFivePetalFlower(g, -0.26, 1.12, 0.28, 0.2);
        drawFivePetalFlower(g, 0.28, 0.96, 0.26, 0.9);
        drawFivePetalFlower(g, 0.02, 0.78, 0.24, 0.5);
      },
      PALETTE.petalWhite,
      { lip: 0.75, shadow: 0.6 }
    );
  };
  const node = prismFold(fp, {
    h: 1.25,
    roof: 'flat',
    paper: H.paper,
    seed,
    center: true,
    paints: { wall: wallPaint, roof: planterTopPaint },
    print: H.cardOpts(x, z),
  });
  const handle = H.popup(null, null, {
    node,
    height: 1.3,
    x,
    z,
    solid: 1.2,
  });
  if (node.userData.top) {
    const cr = P2.rng(seed + 29);
    const [fPts, fPaint] = makeWhitePaperFlowers(cr);
    H.popup(fPts, fPaint, {
      parent: node.userData.top,
      x: 0,
      z: 0,
      scale: 0.38,
      order: handle.order + 0.4,
    });
  }
  return handle;
}

// 11. Ornamental garden fence with fat arched pickets & climbing mint leaves (no text/symbols)
export function makeGardenFence(rnd) {
  const w = 4.9;
  const h = 1.9;
  const pickets = 6;
  const pts = snapBase(
    P2.roughen(
      P2.fromDrawing(
        (g) => {
          D.rect(g, -w / 2, 0.26, w, 0.24, 0.04);
          D.rect(g, -w / 2, 1.12, w, 0.24, 0.04);
          for (let i = 0; i < pickets; i++) {
            const px = -w / 2 + 0.2 + (i * (w - 0.82)) / (pickets - 1);
            D.rect(g, px, 0, 0.42, h - 0.22, 0.06);
            D.ell(g, px + 0.21, h - 0.2, 0.22, 0.22);
          }
        },
        { w: w + 0.2, h: h + 0.15, name: 'garden-fence' }
      ),
      rnd,
      { amp: 0.006 }
    )
  );
  const paint = (P) => {
    P.gradient(PALETTE.ironLight, PALETTE.iron, 0.55);
    P.felt(0.65);
    P.layer(
      (g) => {
        D.rect(g, -w / 2, 1.14, w, 0.18, 0.03);
        for (let i = 0; i < pickets; i++) {
          const cx = -w / 2 + 0.41 + (i * (w - 0.82)) / (pickets - 1);
          g.beginPath();
          g.arc(cx, h - 0.2, 0.15, 0, PI * 2);
          g.fill();
        }
      },
      PALETTE.stoneMid,
      { lip: 0.7, shadow: 0.6 }
    );
    // Small climbing mint leaves & white buds on the rails
    P.layer(
      (g) => {
        for (const [lx, ly, la] of [
          [-1.3, 0.95, 0.5],
          [-0.2, 1.28, -0.4],
          [1.1, 0.85, 0.6],
        ]) {
          P2.fillLeaf(g, lx, ly, 0.52, la);
        }
      },
      PALETTE.mintLight,
      { lip: 0.65, shadow: 0.5 }
    );
    P.innerShade(PALETTE.ink, { alpha: 0.4, blurPx: 5 });
  };
  return [pts, paint];
}

// 12. Mint-silver fern fan (fanCard for 2-layer depth)
export function buildFernFan(H, rnd, x, z, { scale = 1, sway = 0.65, res = 1 } = {}) {
  const w = 3.3 + rnd() * 0.9;
  const h = 2.2 + rnd() * 0.6;
  const pts = snapBase(
    P2.roughen(P2.shape.mound(rnd, { w, h, lobes: 7, depth: 0.36 }), rnd)
  );
  const paint = (P) => {
    P.gradient(PALETTE.mintLight, PALETTE.mintDeep, 0.5);
    P.felt(0.7);
    P.layer(
      (g) => {
        for (let i = -2; i <= 2; i++) {
          const ang = i * 0.34;
          P2.fillLeaf(
            g,
            Math.sin(ang) * w * 0.24,
            h * 0.44 + Math.cos(ang) * h * 0.14,
            h * 0.48,
            ang
          );
        }
      },
      PALETTE.moonGlow,
      { lip: 0.75, shadow: 0.65 }
    );
    P.innerShade(PALETTE.ink, { alpha: 0.34, blurPx: 6 });
  };
  const node = fanCard(pts, {
    ...H.cardOpts(x, z, scale, null, res),
    paint,
  });
  return H.popup(null, null, {
    node,
    height: h,
    x,
    z,
    scale,
    sway,
  });
}

// 13. Waterside silver-plume reeds & moon-iris blades
export function makeWatersideIris(rnd) {
  const w = 2.9 + rnd() * 0.8;
  const h = 3.1 + rnd() * 0.85;
  const pts = snapBase(
    P2.roughen(P2.shape.mound(rnd, { w, h, lobes: 8, depth: 0.38 }), rnd)
  );
  const irisCol = rnd() < 0.5 ? PALETTE.lilacPale : PALETTE.petalWhite;
  const paint = (P) => {
    P.gradient(PALETTE.mintMid, PALETTE.cypressDeep, 0.5);
    P.felt(0.7);
    P.layer(
      (g) => {
        for (const [bx, bh2, ba] of [
          [-w * 0.22, h * 0.62, -0.22],
          [0, h * 0.76, 0.04],
          [w * 0.21, h * 0.58, 0.24],
        ]) {
          P2.fillLeaf(g, bx, bh2 * 0.55, bh2 * 0.52, ba);
        }
      },
      PALETTE.mintLight,
      { lip: 0.7, shadow: 0.6 }
    );
    P.layer(
      (g) => {
        drawFivePetalFlower(g, -w * 0.14, h * 0.72, 0.32, 0.2);
        drawFivePetalFlower(g, w * 0.16, h * 0.64, 0.28, 0.9);
      },
      irisCol,
      { lip: 0.8, shadow: 0.65 }
    );
    P.innerShade(PALETTE.ink, { alpha: 0.36, blurPx: 6 });
  };
  return [pts, paint];
}

// 14. Faceted silver-slate garden boulder with mint-moss cap (slotted half-cross)
export function makeSilverBoulder(rnd) {
  const w = 3.5 + rnd() * 1.3;
  const h = w * (0.54 + rnd() * 0.08);
  const pts = snapBase(
    P2.roughen(P2.shape.mound(rnd, { w, h, lobes: 4, depth: 0.1 }), rnd)
  );
  const paint = (P) => {
    const { box } = P;
    P.gradient(PALETTE.stoneLight, PALETTE.stoneDark, 0.48);
    P.felt(0.75);
    // Darker shaded stone facet
    P.layer(
      (g) => {
        g.beginPath();
        g.moveTo(box.x0 + box.w * 0.48, box.y1);
        g.lineTo(box.x1 + 0.1, box.y0);
        g.lineTo(box.x0 + box.w * 0.32, box.y0);
        g.closePath();
        g.fill();
      },
      PALETTE.stoneDark,
      { lip: 0.65, shadow: 0.6 }
    );
    // Mint-moss cap along the upper shoulder
    P.layer(
      (g) => {
        g.beginPath();
        g.ellipse(-w * 0.08, h * 0.76, w * 0.28, h * 0.16, -0.12, 0, PI * 2);
        g.fill();
      },
      PALETTE.mintMid,
      { lip: 0.7, shadow: 0.55 }
    );
    P.marks('dot', {
      color: PALETTE.moonSilver,
      alpha: 0.38,
      size: 0.035,
      density: 0.5,
    });
    P.innerShade(PALETTE.ink, { alpha: 0.4, blurPx: 7 });
  };
  return [pts, paint];
}

// 15. Slanted silver-slate rock outcrop cluster (3-4 nested slanted cards)
export function buildSlateOutcrop(H, rnd, x, z, { n = 3, scale = 1 } = {}) {
  const peakPts = (w, h, lean) => {
    const p = [[w / 2, 0]];
    for (let i = 1; i < 24; i++) {
      const t = i / 24;
      const px = w / 2 - t * w;
      const k = Math.min(1, Math.abs(px / (w / 2) - lean));
      p.push([px, h * (1 - Math.pow(k, 1.65)) * (0.96 + 0.04 * Math.sin(t * 9))]);
    }
    p.push([-w / 2, 0]);
    return snapBase(P2.roughen(p, rnd, { amp: 0.008 }));
  };
  for (let k = 0; k < n; k++) {
    const h = (2.8 + rnd() * 1.7) * scale * (k === 1 ? 1.22 : 1);
    const w = h * (0.48 + rnd() * 0.1);
    const col = P2.mix(PALETTE.stoneMid, PALETTE.stoneLight, (k / n) * 0.45);
    const paint = (P) => {
      const { box } = P;
      P.gradient(P2.shade(col, 0.12), P2.shade(col, -0.18), 0.5);
      P.felt(0.65);
      P.layer(
        (g) => {
          g.beginPath();
          g.moveTo(box.x0 + box.w * 0.52, box.y1);
          g.lineTo(box.x1 + 0.1, 0);
          g.lineTo(box.x0 + box.w * 0.4, 0);
          g.closePath();
          g.fill();
        },
        PALETTE.stoneDark,
        { lip: 0.7 }
      );
      P.marks('tick', {
        color: PALETTE.ink,
        alpha: 0.35,
        size: 0.05,
        angle: 0.85,
      });
      P.innerShade(PALETTE.ink, { alpha: 0.36, blurPx: 6 });
    };
    H.popup(peakPts(w, h, 0.25 + rnd() * 0.18), paint, {
      x: x + (k - (n - 1) / 2) * w * 0.56,
      z: z + (k % 2) * 0.55 - k * 0.18,
      yaw: (rnd() - 0.5) * 0.42,
      solid: w * 0.4,
    });
  }
}

// 16. Nested night-garden hill / hedge backdrop sails (3-4 parallel cards stepped in value)
export function buildNightHillSails(
  H,
  rnd,
  x,
  z,
  { w = 11, h = 6.2, n = 3, yaw = null, res = 0.8 } = {}
) {
  const layers = [];
  for (let k = 0; k < n; k++) {
    const t = k / Math.max(1, n - 1);
    const lw = w * (1 - k * 0.11);
    const lh = h * (1 - k * 0.17);
    const baseCol = P2.mix(PALETTE.washDeep, PALETTE.cloudIndigo, 0.25 + t * 0.55);
    const crestCol = P2.mix(baseCol, PALETTE.moonGlow, 0.38);
    const pts = snapBase(
      P2.roughen(P2.shape.hill(rnd, { w: lw, h: lh, bumps: 3 }), rnd)
    );
    const paint = (P) => {
      P.gradient(P2.shade(baseCol, 0.1), P2.shade(baseCol, -0.2), 0.55);
      P.felt(0.65);
      // Pale silver-lit crest band along the upper silhouette
      P.layer(
        (g) => {
          g.beginPath();
          pts.forEach(([px, py], idx) => {
            if (idx === 0) g.moveTo(px, py);
            else g.lineTo(px, py);
          });
          g.closePath();
          g.save();
          g.clip();
          g.fillRect(-lw / 2 - 0.2, lh * 0.58, lw + 0.4, lh * 0.5);
          g.restore();
        },
        crestCol,
        { lip: 0.7, shadow: 0.5 }
      );
      P.marks('dab', {
        color: PALETTE.mintMid,
        alpha: 0.32,
        size: 0.06,
        density: 0.55,
      });
      P.innerShade(PALETTE.ink, { alpha: 0.38, blurPx: 9 });
    };
    layers.push({
      pts,
      paint,
      d: k * 0.75,
      dx: (k - 1) * 0.45,
      yaw: (k - 1) * 0.05,
    });
  }
  return H.stack(x, z, layers, { yaw, res, solid: w * 0.32 });
}

// 17. Peaceful silver-white paper garden cat sitting by the bench/lantern
export function makeSleepingWhiteCat() {
  return P2.drawnPiece(
    (g, ink) => {
      // Tail curled around base
      g.fillStyle = ink(PALETTE.cloudSilver);
      D.ell(g, -0.34, 0.18, 0.32, 0.14);
      // Plump seated body
      g.fillStyle = ink(PALETTE.moonSilver);
      D.ell(g, 0.04, 0.42, 0.38, 0.42);
      D.rect(g, -0.28, 0, 0.64, 0.26, 0.08);
      // Soft lilac-silver patch on back
      g.fillStyle = ink(PALETTE.lilacPale);
      D.ell(g, -0.1, 0.48, 0.18, 0.22);
      // Round head + pointed ears overlapping head
      g.fillStyle = ink(PALETTE.petalWhite);
      D.ell(g, 0.18, 0.88, 0.28, 0.26);
      D.poly(g, [
        [0.0, 1.04],
        [0.08, 1.3],
        [0.18, 1.08],
      ]);
      D.poly(g, [
        [0.2, 1.08],
        [0.32, 1.3],
        [0.38, 1.04],
      ]);
      // Inner ears & serene closed eyes (print-only details)
      g.fillStyle = ink(PALETTE.lilacMid, 'print');
      D.poly(g, [
        [0.04, 1.07],
        [0.09, 1.23],
        [0.15, 1.09],
      ]);
      D.poly(g, [
        [0.23, 1.09],
        [0.3, 1.23],
        [0.35, 1.07],
      ]);
      g.fillStyle = ink(PALETTE.ink, 'print');
      D.rect(g, 0.1, 0.87, 0.07, 0.025, 0.01);
      D.rect(g, 0.24, 0.87, 0.07, 0.025, 0.01);
    },
    { w: 1.5, h: 1.4, name: 'silver-cat' }
  );
}

// 18. Floating white lotus blossom card on the moonlit pond
export function makeFloatingLotus() {
  return P2.drawnPiece(
    (g, ink) => {
      g.fillStyle = ink(PALETTE.mintMid);
      D.rect(g, -0.46, 0, 0.92, 0.16, 0.07);
      g.fillStyle = ink(PALETTE.petalWhite);
      D.poly(g, [
        [-0.34, 0.12],
        [-0.18, 0.48],
        [0, 0.14],
      ]);
      D.poly(g, [
        [0, 0.14],
        [0.18, 0.48],
        [0.34, 0.12],
      ]);
      D.ell(g, 0, 0.3, 0.18, 0.26);
      g.fillStyle = ink(PALETTE.lilacPale, 'print');
      D.ell(g, 0, 0.24, 0.1, 0.13);
    },
    { w: 1.1, h: 0.62, name: 'floating-lotus' }
  );
}
