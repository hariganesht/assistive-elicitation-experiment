// The 3D room used in Study 1. The geometry is the same as the Room class in app.js
// (Study 2), with three additions: a fourth decor option, a view of one option on its own,
// and dispose() so that many rooms can be shown one after another.
import * as THREE from "three";

export const FEATURES = ["furniture", "lighting", "wall", "decor"];

export const LEVELS = {
  furniture: ["connected-l", "sofa-chairs", "sofa-beanbag", "four-armchairs"],
  lighting: ["bright-overhead", "localized-lamps", "pendant-cluster", "chandelier"],
  wall: ["neutral", "warm", "dark", "brick"],
  decor: ["photo-frames", "bicycle", "wall-bookshelf", "hanging-plants"],
};

// How each option is described in words.
export const DESCRIPTIONS = {
  "connected-l": "a long L-shaped sofa",
  "sofa-chairs": "a sofa with two armchairs",
  "sofa-beanbag": "a sofa with a beanbag",
  "four-armchairs": "four armchairs around a small round table",
  "bright-overhead": "bright ceiling lights",
  "localized-lamps": "two floor lamps",
  "pendant-cluster": "a cluster of pendant lights",
  chandelier: "a chandelier",
  neutral: "off-white walls",
  warm: "warm terracotta walls",
  dark: "dark charcoal walls",
  brick: "exposed brick walls",
  "photo-frames": "framed pictures on the wall",
  bicycle: "a bicycle mounted on the wall",
  "wall-bookshelf": "bookshelves on the wall",
  "hanging-plants": "plants hanging on the wall",
};

export const FEATURE_NAMES = { furniture: "Furniture", lighting: "Lighting", wall: "Walls", decor: "Wall decor" };

const SHOWROOM_GREY = 0x8d9296; // a wall colour that is not one of the four options

// Settings shared by every room on the page (set from study1.js).
//   window:   show the window in complete rooms (29 Oct: it may distract from the options)
//   exposure: overall brightness (29 Oct: the rooms looked too bright)
export const ROOM_SETTINGS = { window: true, exposure: 1 };

export class Room {
  constructor(el, config, { preserve = false } = {}) {
    this.el = el;
    this.s = new THREE.Scene();
    this.s.background = new THREE.Color(0xe7e3dc);
    this.cam = new THREE.PerspectiveCamera(43, 1, 0.1, 100);
    this.cam.position.set(0, 3.8, 12.8);
    this.cam.lookAt(0, 2.15, -0.5);
    this.r = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: preserve });
    this.r.outputColorSpace = THREE.SRGBColorSpace;
    this.r.toneMapping = THREE.ACESFilmicToneMapping;
    this.r.toneMappingExposure = ROOM_SETTINGS.exposure;
    el.appendChild(this.r.domElement);
    this.wall = new THREE.MeshStandardMaterial({ color: 0xeee8df, roughness: 0.9 });
    this.wood = new THREE.MeshStandardMaterial({ color: 0x704b32, roughness: 0.8 });
    this.fabric = new THREE.MeshStandardMaterial({ color: 0xb4aa9d, roughness: 1 });
    this.fabric2 = new THREE.MeshStandardMaterial({ color: 0x88796d, roughness: 1 });
    this.white = new THREE.MeshStandardMaterial({ color: 0xf2efe9 });
    this.dark = new THREE.MeshStandardMaterial({ color: 0x343637 });
    this.fixed = new THREE.Group();       // floor, walls and ceiling
    this.props = new THREE.Group();       // the rug
    this.table = new THREE.Group();       // the coffee table (hidden with four armchairs, which have their own table)
    this.win = new THREE.Group();         // the window
    this.furn = new THREE.Group();
    this.fx = new THREE.Group();
    this.dec = new THREE.Group();
    this.lit = new THREE.Group();
    this.s.add(this.fixed, this.props, this.table, this.win, this.furn, this.fx, this.dec, this.lit);
    this.build();
    this.s.add(new THREE.HemisphereLight(0xfff4dc, 0x66717a, 0.52));
    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(el);
    if (config) this.set(config);
    this.resize();
  }

  box(w, h, d, m, x, y, z) { const q = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); q.position.set(x, y, z); return q; }
  cyl(r, h, m, x, y, z) { const q = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, 32), m); q.position.set(x, y, z); return q; }
  clear(g) { while (g.children.length) g.remove(g.children[0]); }

  build() {
    this.floorMat = new THREE.MeshStandardMaterial({ color: 0x815d43 });
    this.ceilMat = this.white.clone();
    this.floor = this.box(13, 0.14, 9, this.floorMat, 0, 0, -0.4);
    this.back = this.box(13, 5.8, 0.14, this.wall, 0, 2.9, -4.9);
    this.sides = [this.box(0.14, 5.8, 9, this.wall, -6.5, 2.9, -0.4), this.box(0.14, 5.8, 9, this.wall, 6.5, 2.9, -0.4)];
    this.ceiling = this.box(13, 0.14, 9, this.ceilMat, 0, 5.8, -0.4);
    this.fixed.add(this.floor, this.back, ...this.sides, this.ceiling);
    // 2 Dec: a larger rug, so every sofa and chair stands wholly on it (it used to stop under the sofas' backs).
    this.props.add(this.box(8.0, 0.03, 5.2, new THREE.MeshStandardMaterial({ color: 0xc6b79f }), 0, 0.09, -0.7));
    this.table.add(this.box(2.3, 0.18, 1.15, this.wood, 0, 0.62, 0.45));
    for (const x of [-0.92, 0.92]) for (const z of [0.05, 0.85]) this.table.add(this.box(0.12, 0.55, 0.12, this.wood, x, 0.32, z));
    // The window (26 Nov, Duy): a night sky with a few stars, so it never looks like a source of daylight the room
    // doesn't get. Unlit materials, so the room's own lights don't brighten the view outside.
    const sky = new THREE.MeshBasicMaterial({ color: 0x141c33 }), ground = new THREE.MeshBasicMaterial({ color: 0x0b0f14 });
    const star = new THREE.MeshBasicMaterial({ color: 0xf4f1e2 });
    this.win.add(this.box(3.35, 2.85, 0.1, this.wood, -3.85, 3.05, -4.77), this.box(2.98, 1.62, 0.025, sky, -3.85, 3.48, -4.73), this.box(2.98, 0.82, 0.025, ground, -3.85, 2.26, -4.72), this.box(0.07, 2.48, 0.05, this.white, -3.85, 3.05, -4.56), this.box(2.98, 0.07, 0.05, this.white, -3.85, 3.05, -4.56));
    for (const [x, y, r] of [[-4.95, 4.05, 0.03], [-4.55, 3.55, 0.022], [-4.1, 4.2, 0.026], [-3.55, 3.75, 0.02], [-3.15, 4.1, 0.03], [-2.75, 3.4, 0.022], [-4.75, 3.25, 0.018], [-3.35, 3.3, 0.018], [-2.6, 4.0, 0.02]])
      this.win.add(this.box(r * 2, r * 2, 0.01, star, x, y, -4.715));
  }

  // Back to a complete room: every surface and prop in its usual colour.
  whole() {
    for (const m of [this.floor, this.back, ...this.sides, this.ceiling]) m.visible = true;
    this.floorMat.color.setHex(0x815d43); this.ceilMat.color.setHex(0xf2efe9);
    this.props.visible = true; this.table.visible = true; this.win.visible = ROOM_SETTINGS.window;
    this.s.background.setHex(0xe7e3dc);
    if (this.fill) this.fill.visible = false;
  }

  chair(x, z, rot = 0, m = this.fabric2) { const g = new THREE.Group(); g.add(this.box(1.12, 0.46, 1.12, m, 0, 0.56, 0), this.box(1.12, 0.86, 0.2, m, 0, 1.15, -0.46)); g.position.set(x, 0, z); g.rotation.y = rot; this.furn.add(g); }
  sofa(x, z, w, rot = 0, m = this.fabric) { const g = new THREE.Group(); g.add(this.box(w, 0.48, 1.15, m, 0, 0.58, 0), this.box(w, 0.82, 0.22, m, 0, 1.15, -0.48)); g.position.set(x, 0, z); g.rotation.y = rot; this.furn.add(g); }

  // A beanbag (28 Oct): a soft, upright pear shape leaning back a little, with a hollow where you sit.
  beanbag(x, z) {
    const m = new THREE.MeshStandardMaterial({ color: 0xb08435, roughness: 1 });
    const pts = [[0.0, 0.0], [0.6, 0.02], [0.74, 0.16], [0.79, 0.4], [0.73, 0.66], [0.59, 0.88], [0.41, 1.04], [0.21, 1.13], [0.0, 1.15]].map(([r, y]) => new THREE.Vector2(r, y));
    const g = new THREE.Group();
    const body = new THREE.Mesh(new THREE.LatheGeometry(pts, 40), m); body.scale.set(1.05, 1, 0.95); body.rotation.x = -0.18; g.add(body);
    const seat = new THREE.Mesh(new THREE.SphereGeometry(0.4, 24, 16), new THREE.MeshStandardMaterial({ color: 0x8f6a28, roughness: 1 }));
    seat.scale.set(1.05, 0.38, 0.75); seat.position.set(0, 0.66, 0.36); g.add(seat);
    g.position.set(x, 0.07, z); g.rotation.y = -0.45; this.furn.add(g);
  }

  setF(t) {
    this.clear(this.furn);
    this.table.visible = this.props.visible && t !== "four-armchairs";   // four armchairs come with their own round table (26 Nov)
    // L-shaped sofa centred on the rug (26 Nov: it ran past the rug's right edge).
    if (t === "connected-l") this.furn.add(this.box(5.85, 0.5, 1.18, this.fabric, 0, 0.58, -2.55), this.box(1.2, 0.5, 3.15, this.fabric, -2.33, 0.58, -1.55), this.box(5.85, 0.82, 0.22, this.fabric, 0, 1.15, -3.03), this.box(0.22, 0.82, 2.95, this.fabric, -2.87, 1.15, -1.57));
    if (t === "sofa-chairs") { this.sofa(0, -2.55, 3.55); this.chair(-3, -0.35, Math.PI / 3); this.chair(3, -0.35, -Math.PI / 3); }
    if (t === "sofa-beanbag") { this.sofa(0, -2.55, 3.25); this.beanbag(2.75, -0.35); }   // sofa centred on the table (2 Dec)
    if (t === "four-armchairs") { this.chair(-2.1, -1.85, Math.PI / 4); this.chair(2.1, -1.85, -Math.PI / 4); this.chair(-2.1, 1.05, Math.PI * 0.72); this.chair(2.1, 1.05, -Math.PI * 0.72); this.furn.add(this.cyl(0.68, 0.1, this.wood, 0, 0.58, -0.25), this.cyl(0.1, 0.54, this.wood, 0, 0.3, -0.25)); }
  }

  setW(t) {
    this.clear(this.fx);
    this.wall.color.setHex({ neutral: 0xeee8df, warm: 0xb96f4f, dark: 0x30363a, brick: 0x6f4035, showroom: SHOWROOM_GREY }[t]);
    if (t === "brick") { const ms = [0x5d3029, 0x71392e, 0x472722].map((c) => new THREE.MeshStandardMaterial({ color: c, roughness: 1 })); for (let r = 0; r < 18; r++) { const y = 0.25 + r * 0.31, o = (r % 2) * 0.38; for (let x = -6.1 - o; x < 6.2; x += 0.77) this.fx.add(this.box(0.7, 0.26, 0.04, ms[(r + Math.floor(x + 10)) % 3], x, y, -4.78)); } }
  }

  setD(t) {
    this.clear(this.dec);
    if (t === "photo-frames") for (const [x, y, w, h, c] of [[-0.9, 3.5, 1.15, 1.25, 0xb54e3c], [0.65, 3.2, 1.35, 0.9, 0x3f6f80], [2.25, 3.55, 0.9, 1.15, 0xd09b43]]) { const frame = this.box(w + 0.12, h + 0.12, 0.05, this.dark, x, y, -4.65), art = this.box(w, h, 0.06, new THREE.MeshStandardMaterial({ color: c }), x, y, -4.61); this.dec.add(frame, art); }
    // Bicycle (17 Nov): red frame, black tyres and silver rims, so it shows on light, dark and brick walls alike.
    if (t === "bicycle") {
      const frame = new THREE.MeshStandardMaterial({ color: 0xd0342c, roughness: 0.45 });
      const tyre = new THREE.MeshStandardMaterial({ color: 0x1c1c1c, roughness: 0.8 });
      const rim = new THREE.MeshStandardMaterial({ color: 0xd8dadc, metalness: 0.5, roughness: 0.3 });
      for (const x of [-0.8, 0.8]) {
        const w = new THREE.Mesh(new THREE.TorusGeometry(0.6, 0.07, 10, 40), tyre); w.position.set(x, 2.55, -4.62);
        const rr = new THREE.Mesh(new THREE.TorusGeometry(0.5, 0.035, 8, 40), rim); rr.position.set(x, 2.55, -4.6);
        const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, 0.06, 16), rim); hub.rotation.x = Math.PI / 2; hub.position.set(x, 2.55, -4.58);
        this.dec.add(w, rr, hub);
      }
      const bar = (len, x, y, rot, m = frame, t = 0.09) => { const q = this.box(len, t, t, m, x, y, -4.57); q.rotation.z = rot; this.dec.add(q); };
      bar(1.0, -0.4, 2.55, 0); bar(1.05, -0.33, 2.98, 0.82); bar(1.0, 0.33, 2.98, -0.9); bar(1.05, 0.12, 3.33, 0.04); bar(0.95, 0.5, 2.88, 1.15);
      bar(0.42, -0.27, 3.55, 0, tyre, 0.1);                 // saddle
      bar(0.5, 0.82, 3.55, 0, tyre, 0.08);                  // handlebar
    }
    if (t === "wall-bookshelf") for (let r = 0; r < 3; r++) { this.dec.add(this.box(3.4, 0.12, 0.42, this.wood, 1.2, 2.05 + r * 0.75, -4.48)); for (let i = 0; i < 7; i++) { const colors = [0x8d5947, 0x526b75, 0xb38a55, 0x6d7658]; const h = 0.38 + (i % 3) * 0.08; this.dec.add(this.box(0.18, h, 0.24, new THREE.MeshStandardMaterial({ color: colors[(i + r) % colors.length] }), -0.05 + i * 0.4, 2.3 + r * 0.75, -4.23)); } }
    if (t === "hanging-plants") {
      // Plants on wall shelves (28 Oct): leafy tops and trailing vines of small leaves, in terracotta pots.
      const pot = new THREE.MeshStandardMaterial({ color: 0xb9653f, roughness: 0.9 });
      const leaves = [0x4f7a4a, 0x3f6a3f, 0x6a8f55, 0x5b8a4c].map((c) => new THREE.MeshStandardMaterial({ color: c, roughness: 1 }));
      const leaf = (m, x, y, z, sx, sy, rz) => { const l = new THREE.Mesh(new THREE.SphereGeometry(1, 10, 8), m); l.scale.set(sx, sy, 0.05); l.position.set(x, y, z); l.rotation.z = rz; this.dec.add(l); };
      [[-0.85, 3.55], [0.75, 3.0], [2.3, 3.65]].forEach(([x, y], i) => {
        this.dec.add(this.box(1.0, 0.07, 0.36, this.wood, x, y - 0.3, -4.62));                   // shelf
        const p = new THREE.Mesh(new THREE.CylinderGeometry(0.27, 0.2, 0.42, 24), pot); p.position.set(x, y - 0.05, -4.58); this.dec.add(p);
        for (let k = 0; k < 9; k++) {                                                        // leafy top, fanned out
          const a = -1.2 + (2.4 * k) / 8, len = 0.34 + 0.08 * ((k + i) % 3);
          leaf(leaves[(k + i) % 4], x + Math.sin(a) * len * 0.55, y + 0.18 + Math.cos(a) * len * 0.6, -4.5 + (k % 2) * 0.04, 0.09, len * 0.55, -a);
        }
        for (const [dx, n] of [[-0.24, 6], [0.02, 8], [0.25, 5]]) {                          // trailing vines over the edge
          for (let k = 0; k < n; k++) {
            const yy = y - 0.12 - k * 0.17, sway = Math.sin(k * 0.9 + i) * 0.05;
            leaf(leaves[(k + i + 1) % 4], x + dx + sway + (k % 2 ? 0.06 : -0.06), yy, -4.36, 0.08, 0.06, k % 2 ? 0.7 : -0.7);
          }
        }
      });
    }
  }

  setL(t) {
    this.clear(this.lit);
    const add = (x, y, z, p, col = 0xffd39c) => { const l = new THREE.PointLight(col, p, 10, 1.4); l.position.set(x, y, z); this.lit.add(l); };
    // Ceiling lights (17 Nov): flat glowing panels set into the ceiling, so the front and back rows look alike
    // (the front row used to look black from below).
    if (t === "bright-overhead") {
      const panel = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xfff3dc, emissiveIntensity: 1.2 });
      const trim = new THREE.MeshStandardMaterial({ color: 0x55585c, metalness: 0.3, roughness: 0.5 });   // dark rim, so the lights show on a pale ceiling (17 Nov)
      for (const [x, z] of [[-3, -1.7], [0, -1.7], [3, -1.7], [-3, 1.4], [0, 1.4], [3, 1.4]]) {
        const rimDisc = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.5, 0.05, 36), trim); rimDisc.position.set(x, 5.715, z); this.lit.add(rimDisc);
        const disc = new THREE.Mesh(new THREE.CylinderGeometry(0.38, 0.38, 0.06, 36), panel); disc.position.set(x, 5.7, z); this.lit.add(disc);
        add(x, 5.15, z, 18, 0xffe8c9);
      }
    }
    // Floor lamps (17 Nov): pale fabric shades that glow from inside, light spilling up and down, so the
    // lamps no longer look dark and shadowy.
    if (t === "localized-lamps") {
      // Warmer linen shade with dark rims and a bronze pole (17 Nov), so the lamps stand out against pale walls.
      const shade = new THREE.MeshStandardMaterial({ color: 0xe2b877, emissive: 0xffb860, emissiveIntensity: 0.75, side: THREE.DoubleSide });
      const brass = new THREE.MeshStandardMaterial({ color: 0x5a4630, metalness: 0.4, roughness: 0.4 });
      for (const [x, z] of [[-4.2, -0.6], [4.2, -0.6]]) {
        this.lit.add(this.cyl(0.32, 0.05, brass, x, 0.1, z), this.cyl(0.045, 2.3, brass, x, 1.2, z));
        const s = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.58, 0.62, 32, 1, true), shade); s.position.set(x, 2.5, z); this.lit.add(s);
        for (const [rad, yy] of [[0.42, 2.81], [0.58, 2.19]]) { const ring = new THREE.Mesh(new THREE.TorusGeometry(rad, 0.025, 8, 40), brass); ring.rotation.x = Math.PI / 2; ring.position.set(x, yy, z); this.lit.add(ring); }
        add(x, 2.3, z, 30); add(x, 2.9, z, 10, 0xffe2b8);
      }
    }
    // Pendants (28 Oct): three large copper domes hanging low over the table on long cords, each with a glowing
    // bulb and a pool of light below. Clearly unlike the chandelier, which is one fitting with many small lights.
    if (t === "pendant-cluster") {
      const copper = new THREE.MeshStandardMaterial({ color: 0xb87344, metalness: 0.35, roughness: 0.45, side: THREE.DoubleSide });
      const glow = new THREE.MeshStandardMaterial({ color: 0xfff1cf, emissive: 0xffd28a, emissiveIntensity: 1.4 });
      for (const [x, y] of [[-1.25, 4.6], [0, 4.45], [1.25, 4.6]]) {   // high enough not to hide the wall decor (17 Nov)
        const z = 0.6, cord = 5.8 - y - 0.3;
        this.lit.add(this.cyl(0.02, cord, this.dark, x, y + 0.3 + cord / 2, z));
        const dome = new THREE.Mesh(new THREE.SphereGeometry(0.46, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2), copper); dome.position.set(x, y, z); this.lit.add(dome);
        const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.13, 16, 12), glow); bulb.position.set(x, y - 0.04, z); this.lit.add(bulb);
        const spot = new THREE.SpotLight(0xffd29a, 30, 9, 0.8, 0.5, 1.2); spot.position.set(x, y - 0.1, z); spot.target.position.set(x, 0, z); this.lit.add(spot, spot.target);
        add(x, y - 0.25, z, 13);
      }
    }
    // Chandelier (28 Oct): one brass fitting high in the middle of the ceiling, two rings of candle lights and
    // hanging crystals, brighter than before.
    if (t === "chandelier") {
      const brass = new THREE.MeshStandardMaterial({ color: 0x8a6528, metalness: 0.45, roughness: 0.35 });   // darker brass (17 Nov)
      const flame = new THREE.MeshStandardMaterial({ color: 0xfff0c8, emissive: 0xffcf7a, emissiveIntensity: 1.8 });
      const crystal = new THREE.MeshStandardMaterial({ color: 0xdff2ff, emissive: 0x9fc9e8, emissiveIntensity: 0.35, roughness: 0.1, transparent: true, opacity: 0.85 });
      const cx = 0, cz = 0.6;
      this.lit.add(this.cyl(0.04, 0.45, brass, cx, 5.55, cz), this.cyl(0.16, 0.4, brass, cx, 5.15, cz));   // raised (17 Nov)
      const drop = new THREE.Mesh(new THREE.SphereGeometry(0.12, 16, 12), crystal); drop.scale.set(1, 1.6, 1); drop.position.set(cx, 4.8, cz); this.lit.add(drop);
      for (const [r, y, n, h] of [[1.25, 4.9, 8, 0.28], [0.7, 5.2, 5, 0.22]]) {
        const ring = new THREE.Mesh(new THREE.TorusGeometry(r, 0.035, 8, 48), brass); ring.rotation.x = Math.PI / 2; ring.position.set(cx, y, cz); this.lit.add(ring);
        for (let i = 0; i < n; i++) {
          const a = (i * 2 * Math.PI) / n, x = cx + Math.cos(a) * r, z = cz + Math.sin(a) * r;
          const arm = this.box(r, 0.04, 0.04, brass, cx + Math.cos(a) * r / 2, y, cz + Math.sin(a) * r / 2); arm.rotation.y = -a; this.lit.add(arm);
          this.lit.add(this.cyl(0.06, h, this.white, x, y + h / 2 + 0.02, z));
          const f = new THREE.Mesh(new THREE.SphereGeometry(0.075, 12, 10), flame); f.scale.set(1, 1.5, 1); f.position.set(x, y + h + 0.1, z); this.lit.add(f);
          const c = new THREE.Mesh(new THREE.OctahedronGeometry(0.07), crystal); c.scale.set(1, 1.8, 1); c.position.set(x, y - 0.2, z); this.lit.add(c);
          add(x, y + h + 0.1, z, r > 1 ? 9 : 7);
        }
      }
      add(cx, 4.6, cz, 22, 0xffe2b0);
    }
  }

  // A complete room: one option for each of the four features.
  set(c) { this.whole(); this.setF(c.furniture); this.setW(c.wall); this.setD(c.decor); this.setL(c.lighting); this.render(); }

  // A kitchen for the tutorial's worked example (20 Nov): red cabinets, a white marble island with bar stools,
  // light oak floorboards and a copper range hood. None of these is part of the study's living rooms; the walls,
  // sink and light are plain and are not described.
  kitchen() {
    this.whole(); this.clear(this.furn); this.clear(this.dec); this.clear(this.lit); this.clear(this.fx);
    this.props.visible = false; this.table.visible = false; this.win.visible = true;
    this.wall.color.setHex(0xf0e9de); this.floorMat.color.setHex(0xc9a578); this.ceilMat.color.setHex(0xf6f3ee);
    const M = (color, roughness = 0.6, metalness = 0) => new THREE.MeshStandardMaterial({ color, roughness, metalness });
    const red = M(0xa8322d, 0.5), gap = M(0x6e1f1c, 0.7), top = M(0xf3f1ec, 0.25), steel = M(0xc4c7ca, 0.3, 0.7);
    const copper = M(0xc07a45, 0.35, 0.55), oak = [0xd2ae80, 0xc9a171, 0xdbb98d].map((c) => M(c, 0.7));
    const marble = M(0xf4f3ef, 0.15), vein = M(0xb4b6ba, 0.3), white = M(0xf7f5f0, 0.5), black = M(0x2b2b2d, 0.5);
    // Light oak floorboards, running towards the viewer.
    for (let i = 0; i < 28; i++) this.fx.add(this.box(0.45, 0.02, 9, oak[(i * 7) % 3], -6.3 + i * 0.465, 0.08, -0.4));
    // Red base cabinets along the whole back wall, with a pale worktop, door gaps and steel handles.
    this.furn.add(this.box(12.8, 1.0, 0.9, red, 0, 0.6, -4.38), this.box(12.9, 0.1, 1.0, top, 0, 1.15, -4.35), this.box(12.8, 0.1, 0.8, gap, 0, 0.12, -4.36));
    for (let x = -5.6; x <= 5.7; x += 1.6) { this.furn.add(this.box(0.03, 0.9, 0.02, gap, x + 0.8, 0.62, -3.92), this.box(0.04, 0.32, 0.05, steel, x + 0.6, 0.85, -3.9)); }
    // Red wall cabinets either side of the hood (right of the window).
    for (const [x, w] of [[-0.35, 3.1], [4.85, 3.1]]) {
      this.furn.add(this.box(w, 1.15, 0.6, red, x, 3.8, -4.55));
      this.furn.add(this.box(0.03, 1.05, 0.02, gap, x, 3.8, -4.24), this.box(0.04, 0.3, 0.05, steel, x - 0.2, 3.45, -4.22), this.box(0.04, 0.3, 0.05, steel, x + 0.2, 3.45, -4.22));
    }
    // A copper hood above the stove, between the wall cabinets.
    const hood = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 1.05, 0.95, 4, 1), copper); hood.rotation.y = Math.PI / 4; hood.scale.set(1, 1, 0.55); hood.position.set(2.25, 3.55, -4.45);
    this.furn.add(hood, this.box(0.62, 1.85, 0.5, copper, 2.25, 4.95, -4.6), this.box(1.6, 0.05, 0.85, black, 2.25, 1.22, -4.35));
    for (const [x, z] of [[1.85, -4.55], [2.65, -4.55], [1.85, -4.15], [2.65, -4.15]]) { const r = new THREE.Mesh(new THREE.TorusGeometry(0.15, 0.02, 6, 24), steel); r.rotation.x = Math.PI / 2; r.position.set(x, 1.26, z); this.furn.add(r); }
    // A sink under the window, with a few herbs on the sill.
    this.furn.add(this.box(1.5, 0.04, 0.6, steel, -3.85, 1.21, -4.35), this.cyl(0.04, 0.6, steel, -3.85, 1.5, -4.7), this.box(0.06, 0.06, 0.4, steel, -3.85, 1.78, -4.52));
    for (const x of [-4.6, -3.1]) { this.dec.add(this.cyl(0.16, 0.26, M(0xb9653f, 0.9), x, 1.35, -4.72)); const l = new THREE.Mesh(new THREE.SphereGeometry(0.24, 12, 10), M(0x5f8a4e, 1)); l.position.set(x, 1.62, -4.7); this.dec.add(l); }
    // A white marble island with three bar stools.
    this.furn.add(this.box(3.6, 1.05, 1.4, white, 0, 0.6, -0.7), this.box(3.85, 0.12, 1.65, marble, 0, 1.18, -0.7));
    for (const [x, z, w, r] of [[-1.0, -1.0, 1.6, 0.35], [0.5, -0.45, 1.2, -0.25], [1.3, -0.85, 0.9, 0.5]]) { const v = this.box(w, 0.005, 0.025, vein, x, 1.245, z); v.rotation.y = r; this.furn.add(v); }
    for (const x of [-1.2, 0, 1.2]) {
      this.furn.add(this.cyl(0.3, 0.08, oak[1], x, 1.0, 0.5), this.cyl(0.035, 0.9, black, x, 0.53, 0.5), this.cyl(0.24, 0.03, black, x, 0.1, 0.5));
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.2, 0.02, 6, 24), black); ring.rotation.x = Math.PI / 2; ring.position.set(x, 0.42, 0.5); this.furn.add(ring);
    }
    // Soft, warm daylight.
    if (!this.kfill) {
      this.kfill = new THREE.Group();
      const sun = new THREE.DirectionalLight(0xfff1dc, 1.2); sun.position.set(-4, 6, 10);
      const ceil = new THREE.PointLight(0xffe6c4, 14, 14, 1.2); ceil.position.set(0, 5.2, -1);
      this.kfill.add(new THREE.AmbientLight(0xfff3e4, 1.15), sun, ceil);
    }
    this.lit.add(this.kfill);
    this.render();
  }

  // One option on its own (29 Oct): in the same place as in a complete room, with everything else taken
  // away (no window, rug, table or other options), in the same empty grey room for every feature. Lighting
  // options light the room themselves; the others are shown in even light.
  showOption(feature, value) {
    this.clear(this.furn); this.clear(this.dec); this.clear(this.lit); this.clear(this.fx);
    if (!this.fill) {                               // even, neutral light when the option is not a light
      this.fill = new THREE.Group();
      const front = new THREE.DirectionalLight(0xffffff, 1.6); front.position.set(2, 6, 12);
      this.fill.add(new THREE.AmbientLight(0xffffff, 1.7), front);
      this.s.add(this.fill);
    }
    this.props.visible = false; this.table.visible = false; this.win.visible = false;
    this.fill.visible = feature !== "lighting";   // lighting options are shown by their own light
    // The same empty grey room for every feature (2 Nov): grey floor, ceiling and walls (the walls' own colour
    // when the option is a kind of wall), so the four features look alike apart from the option itself.
    for (const m of [this.floor, this.back, ...this.sides, this.ceiling]) m.visible = true;
    this.floorMat.color.setHex(0x6b6d70); this.ceilMat.color.setHex(0xd9dadb); this.s.background.setHex(0xe7e3dc);
    this.setW(feature === "wall" ? value : "showroom");
    if (feature === "furniture") this.setF(value);
    if (feature === "decor") this.setD(value);
    if (feature === "lighting") this.setL(value);
    this.render();
  }

  resize() { const w = this.el.clientWidth, h = this.el.clientHeight; if (!w || !h) return; this.cam.aspect = w / h; this.cam.updateProjectionMatrix(); this.r.setSize(w, h, false); this.render(); }
  render() { this.r.render(this.s, this.cam); }
  dispose() { this.observer.disconnect(); this.r.dispose(); this.r.forceContextLoss(); this.r.domElement.remove(); }
}

// A still picture of a room, or of one option on its own, as an image URL (29 Oct). One hidden renderer draws
// every picture, so a screen can show many rooms without running out of WebGL contexts (browsers allow about 16).
// what: a complete room ({furniture, lighting, wall, decor}) or one option ({feature, option}).
let painter = null;
const pictures = new Map();
export function roomPicture(what) {
  const key = JSON.stringify(what);
  if (pictures.has(key)) return pictures.get(key);
  if (!painter) {
    const host = document.createElement("div");
    host.style.cssText = "position:fixed;left:-20000px;top:0;width:1280px;height:720px;pointer-events:none";
    host.setAttribute("aria-hidden", "true");
    document.body.append(host);
    painter = new Room(host, null, { preserve: true });
    painter.observer.disconnect();
  }
  if (what.scene === "kitchen") painter.kitchen(); else if (what.feature) painter.showOption(what.feature, what.option); else painter.set(what);
  const url = painter.r.domElement.toDataURL("image/jpeg", 0.92);
  pictures.set(key, url);
  return url;
}

