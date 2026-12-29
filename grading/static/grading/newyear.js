// New Year for the calculator and its apprentice: jumpers and hats, five things to do together and
// a wintry blanket, on the sign-in page from 15 December to 7 January. It must load before calculator.js, which
// hands over its tools. After the season delete this file and its script tags; nothing else changes.
"use strict";
window.calculatorSeason = ({ T, V, FONT, INK, BLUE, mesh, material, physical, painted, droop, clamp, mix, smooth, bump, hold, wave }, asked) => {
  const now = new Date(), day = now.getMonth() * 100 + now.getDate();
  if (!asked && day < 1115 && day > 7) return null;
  const YEAR = String(now.getFullYear() + (now.getMonth() === 11 ? 1 : 0));
  const RED = 0xc21f32, GREEN = 0x1f6b4f, SNOW = 0xe9eefc, PALE = 0x9db8ff, SILVER = 0xc3cbdb, VELVET = 0xb01628;
  const wool = (color, more) => material(color, { roughness: 0.9, clearcoat: 0, ...more });
  const glow = (color) => new T.MeshBasicMaterial({ color, toneMapped: false });
  const chance = (i, n) => { const x = Math.sin(i * 127.1 + n * 311.7) * 43758.5453; return x - Math.floor(x); };
  const ball = (r, m, x = 0, y = 0, z = 0) => mesh(new T.SphereGeometry(r, 24, 18), m, x, y, z);
  const group = (...parts) => { const g = new T.Group(); g.add(...parts); return g; };

  // A band around a body: rounded corners, a little loose.
  function band(w, d, r, m, y, loose = 0) {
    const points = Array.from({ length: 28 }, (_, i) => {
      const a = (i / 28) * Math.PI * 2, c = Math.cos(a), s = Math.sin(a);
      return V(Math.sign(c) * Math.abs(c) ** 0.35 * w / 2, Math.sin(a * 3) * loose, Math.sign(s) * Math.abs(s) ** 0.35 * d / 2);
    });
    return mesh(new T.TubeGeometry(new T.CatmullRomCurve3(points, true), 90, r, 10, true), m, 0, y, 0);
  }
  function star(r, m) {
    const at = [], n = 10, tip = (i) => { const a = (i / n) * Math.PI * 2 + Math.PI / 2, k = i % 2 ? r * 0.46 : r; return [Math.cos(a) * k, Math.sin(a) * k, 0]; };
    for (let i = 0; i < n; i++) at.push(...tip(i), ...tip(i + 1), 0, 0, r * 0.32, ...tip(i + 1), ...tip(i), 0, 0, -r * 0.32);
    const g = new T.BufferGeometry();
    g.setAttribute("position", new T.BufferAttribute(new Float32Array(at), 3));
    g.computeVertexNormals();
    return mesh(g, m);
  }
  const bow = (size, m) => {
    const g = group(ball(0.13 * size, m));
    for (const s of [-1, 1]) { const loop = ball(0.3 * size, m, s * 0.33 * size, 0.04 * size, 0); loop.scale.set(1.1, 0.68, 0.45); loop.rotation.z = s * 0.3; g.add(loop); }
    return g;
  };
  // Many small things drawn at once: snow and confetti.
  function crowd(count, geometry, m, colors) {
    const out = new T.InstancedMesh(geometry, m, count), one = new T.Group();
    out.frustumCulled = false;
    if (colors) for (let i = 0; i < count; i++) out.setColorAt(i, new T.Color(colors[i % colors.length]));
    out.each = (place) => { for (let i = 0; i < count; i++) { place(one, i); one.updateMatrix(); out.setMatrixAt(i, one.matrix); } out.instanceMatrix.needsUpdate = true; };
    return out;
  }
  function cloth(kind) {
    const { texture, pen } = painted(256, 320), [ground, a, b] = kind;
    pen.fillStyle = ground; pen.fillRect(0, 0, 256, 320);
    pen.lineWidth = 9; pen.lineJoin = "miter";
    const zig = (y, color, h = 14) => { pen.strokeStyle = color; pen.beginPath(); for (let x = -16, i = 0; x <= 272; x += 16, i++) pen.lineTo(x, y + (i % 2 ? h : 0)); pen.stroke(); };
    const flake = (x, y, r, color) => { pen.strokeStyle = color; pen.lineWidth = 5; for (let i = 0; i < 3; i++) { const u = Math.cos(i * Math.PI / 3) * r, v = Math.sin(i * Math.PI / 3) * r; pen.beginPath(); pen.moveTo(x - u, y - v); pen.lineTo(x + u, y + v); pen.stroke(); } pen.lineWidth = 9; };
    for (const y of [22, 112, 202, 292]) { zig(y, a); zig(y + 18, b); }
    for (const y of [78, 168, 258]) for (let x = 20; x < 256; x += 43) flake(x, y, 13, a);
    return texture;
  }

  const ribs = (color) => { const g = new T.Group(), m = [wool(color), wool(SNOW)]; for (let i = 0; i < 26; i++) { const t = (i / 26) * Math.PI * 2; g.add(mesh(new T.CapsuleGeometry(0.078, 0.13, 6, 10), m[i % 2], Math.cos(t) * 0.67, 0.02, Math.sin(t) * 0.55)); } return g; };
  const velvet = (color, more) => physical({ color, roughness: 0.85, sheen: 1, sheenRoughness: 0.35, sheenColor: new T.Color(color).lerp(new T.Color(0xffffff), 0.45), ...more });
  // A real fedora: taller in front, pinched on both sides, a crease along the top, the brim down in front and up behind.
  const surface = (at, rows, cols, m) => {
    const points = [], uv = [], index = [], g = new T.BufferGeometry();
    for (let i = 0; i <= rows; i++) for (let j = 0; j <= cols; j++) { points.push(...at((j / cols) * Math.PI * 2 - Math.PI, i / rows)); uv.push(j / cols, i / rows); if (i < rows && j < cols) { const n = i * (cols + 1) + j, k = n + cols + 1; index.push(n, n + 1, k, n + 1, k + 1, k); } }
    g.setAttribute("position", new T.BufferAttribute(new Float32Array(points), 3)); g.setAttribute("uv", new T.BufferAttribute(new Float32Array(uv), 2)); g.setIndex(index); g.computeVertexNormals();
    const out = mesh(g, m); m.side = T.DoubleSide; return out;
  };
  const RX = 0.6, RZ = 0.52;
  const wall = (a, v, out = 0) => { const pinch = Math.exp(-(((Math.abs(a) - 0.62) / 0.3) ** 2)) * 0.17 * v * v, k = 1 - 0.13 * v - pinch + out; return [Math.sin(a) * RX * k, v * (0.6 + 0.07 * Math.cos(a)), Math.cos(a) * RZ * k]; };
  const crown = (a, q, out = 0) => {
    if (q < 0.5) return wall(a, q * 2, out);
    const w = (q - 0.5) * 2, [x, top, z] = wall(a, 1, out), k = Math.cos(w * Math.PI / 2) ** 0.8, px = x * k, pz = z * k;
    return [px, top * k + (1 - k) * 0.6 + Math.sin(Math.min(1, w * 2.2) * Math.PI / 2) * 0.075 - 0.2 * smooth(w * 1.5) * Math.exp(-((px / (0.2 - pz * 0.12)) ** 2)) + out, pz];
  };
  const rim = (a, t) => { const back = 0.5 - 0.5 * Math.cos(a), side = Math.sin(a) ** 2; return [Math.sin(a) * mix(RX, 1.02, t), t * t * (0.15 * back + 0.09 * side - 0.05 * (1 - back)), Math.cos(a) * mix(RZ, 0.84, t)]; };
  const hat = {
    droopy(color, size) {
      const m = wool(color, { side: T.DoubleSide }), white = wool(SNOW), edge = mesh(new T.TorusGeometry(0.62, 0.12, 14, 40), white);
      edge.rotation.x = Math.PI / 2; edge.scale.y = 0.8;
      const g = group(mesh(droop([[0, 0, 0], [0.02, 0.85, 0], [0.95, 0.32, 0.1]], 0.62), m), edge, ball(0.17, white, 0.98, 0.26, 0.1));
      g.scale.setScalar(size);
      return g;
    },
    // Striped, along a line of points, with a pompom at its end.
    stocking([a, b, c], points, size) {
      const { texture, pen } = painted(16, 512), [x, y, z] = points.at(-1);
      for (let i = 0; i < 16; i++) { pen.fillStyle = i % 4 === 1 ? b : i % 4 === 3 ? c : a; pen.fillRect(0, i * 32, 16, 32); }
      const g = group(mesh(droop(points, 0.66), wool(0xffffff, { map: texture, side: T.DoubleSide })), ball(0.24, wool(SNOW), x, y - 0.06, z), ribs(a));
      g.scale.setScalar(size);
      return g;
    },
    // Navy felt with the jumper's knitting for a band and a red edge.
    fedora() {
      const map = cloth(["#b01628", "#ffffff", "#ffffff"]); map.wrapS = map.wrapT = T.RepeatWrapping; map.repeat.set(4, 0.26); map.offset.y = 0.12;
      const felt = velvet(0x1d2434), way = new T.CatmullRomCurve3(Array.from({ length: 48 }, (_, i) => V(...rim((i / 48) * Math.PI * 2, 1))), true);
      const g = group(surface(crown, 90, 144, felt), surface(rim, 14, 96, felt), mesh(new T.TubeGeometry(way, 140, 0.03, 10, true), wool(VELVET)), surface((a, q) => wall(a, 0.02 + q * 0.3, 0.022), 6, 96, wool(0xffffff, { map })));
      g.position.y = 0.02; g.rotation.set(0.15, 0, -0.07);
      return Object.assign(group(g), { brim: true });
    },
  };
  const wear = (who, y, piece, z) => { piece.position.set(0, y, z); who.top.add(piece); who.hat = { piece, y, z, size: piece.scale.x }; return piece; };
  const BIG = 3.86, LITTLE = 3.24, BACK = -0.3;  // a hat sits behind the eyes and leaves them free

  // The big one is knitted in Santa's red, the apprentice in an elf's green.
  function dress(big, little) {
    const fur = wool(0xffffff);
    for (const [who, arms, colors] of [[big, VELVET, ["#b01628", "#ffffff", "#7d0f1d"]], [little, GREEN, ["#1f6b4f", "#ffffff", "#c21f32"]]]) {
      who.body.material = wool(0xffffff, { map: cloth(colors) });
      who.sides.forEach(({ arm }) => { arm.material = wool(arms); });
    }
    big.top.add(band(2.3, 0.52, 0.12, fur, 0.1), band(2.18, 0.46, 0.09, fur, 2.98)); little.top.add(band(2.5, 0.92, 0.17, fur, 0.12), band(2.2, 0.8, 0.11, fur, 2.24));
    const hats = [wear(big, BIG, hat.fedora(), BACK), wear(little, LITTLE, hat.stocking(["#1f6b4f", "#ffffff", "#c21f32"], [[0, 0, 0], [0.04, 0.45, 0], [0.34, 0.74, 0.02], [0.74, 0.62, 0.05], [0.92, 0.26, 0.08]], 1.1), BACK - 0.05)];
    for (const g of hats) g.rotation.x = -0.22;
    return (clock) => hats.forEach((g, i) => { g.rotation.z = Math.sin(clock * 1.3 + i) * 0.02; });
  }

  function things(scene) {
    const add = (o) => { o.visible = false; scene.add(o); return o; };
    const white = wool(SNOW), red = material(RED, { roughness: 0.4 });
    const flakes = add(crowd(70, new T.SphereGeometry(0.05, 10, 8), glow(PALE)));
    flakes.fall = (t, much = 1, wide = 3) => { flakes.visible = true; flakes.each((p, i) => { const y = 5.2 - ((t * (0.7 + chance(i, 1) * 0.6) + chance(i, 2) * 5.4) % 5.4); p.position.set((chance(i, 3) * 2 - 1) * wide + Math.sin(t + i) * 0.18, y, chance(i, 4) * 2.6 - 1); p.scale.setScalar(Math.max(0.001, much * (0.6 + chance(i, 5) * 0.9) * smooth(y / 0.25))); }); };
    const confetti = add(crowd(90, new T.BoxGeometry(0.13, 0.08, 0.012), new T.MeshBasicMaterial({ color: 0xffffff, side: T.DoubleSide, toneMapped: false }), [BLUE, RED, PALE, GREEN]));
    confetti.burst = (t, x = 0, y = 2.6) => { confetti.visible = t > 0 && t < 5; if (confetti.visible) confetti.each((p, i) => { const a = chance(i, 1) * 6.28, v = 0.5 + chance(i, 2) * 2.1, k = 1 - Math.exp(-t * 2.6); p.position.set(x + Math.cos(a) * v * k + Math.sin(t * 3 + i) * 0.08, Math.max(0.03, y + (1 + chance(i, 3) * 2.2) * k - t * (0.55 + chance(i, 4) * 0.45)), 0.9 + Math.sin(a) * v * 0.4 * k); p.rotation.set(t * (3 + chance(i, 5) * 5), t * 4 + i, i); p.scale.setScalar(1.1 * clamp((5 - t) / 0.6)); }); };
    const tree = add(new T.Group()), green = wool(GREEN), lights = [], tones = [BLUE, RED, 0xffffff].map((c) => glow(c)), off = material(0x59617a);
    tree.add(mesh(new T.CylinderGeometry(0.15, 0.17, 0.5, 20), material(INK), 0, 0.25, 0));
    [[1.12, 1.2, 0.98], [0.9, 1.1, 1.72], [0.66, 1.0, 2.4]].forEach(([r, h, y], n) => { tree.add(mesh(new T.ConeGeometry(r, h, 44), green, 0, y, 0)); for (let i = 0; i < 9 - n * 2; i++) { const a = (i / (9 - n * 2)) * Math.PI * 2 + n * 0.4, b = ball(0.085, off, Math.cos(a) * r * 0.8, y - h * 0.3, Math.sin(a) * r * 0.8); tree.add(b); lights.push(b); } });
    tree.light = (t) => lights.forEach((b, i) => { b.material = t > i * 0.05 && Math.floor(t * 2.5 + i) % 4 ? tones[i % 3] : off; });
    const topper = add(star(0.34, physical({ color: 0xffffff, emissive: PALE, emissiveIntensity: 0.7 })));
    const box = add(new T.Group()), lid = new T.Group(), paper = material(BLUE, { roughness: 0.5 });
    box.add(mesh(new T.RoundedBoxGeometry(1.15, 0.9, 1.0, 5, 0.05), paper, 0, 0.45, 0), mesh(new T.BoxGeometry(0.2, 0.905, 1.02), red, 0, 0.45, 0), lid);
    const knot = bow(1.1, red); knot.position.set(0, 0.26, 0);
    lid.add(mesh(new T.RoundedBoxGeometry(1.26, 0.22, 1.1, 5, 0.05), paper), mesh(new T.BoxGeometry(0.21, 0.225, 1.12), red), knot); box.lid = lid;
    const coil = Array.from({ length: 90 }, (_, i) => V(Math.cos(i * 0.42) * 0.17, i / 89, Math.sin(i * 0.42) * 0.17));
    const spring = add(new T.Group()), wire = mesh(new T.TubeGeometry(new T.CatmullRomCurve3(coil), 200, 0.028, 6), material(SILVER, { metalness: 0.8, roughness: 0.3 })), clown = group(ball(0.36, white), ball(0.06, material(INK), -0.13, 0.08, 0.33), ball(0.06, material(INK), 0.13, 0.08, 0.33), ball(0.08, red, 0, -0.03, 0.36));
    const small = hat.droopy(RED, 0.5); small.position.y = 0.26; clown.add(small); spring.add(wire, clown); spring.wire = wire; spring.head = clown;
    const sled = add(new T.Group()), deck = mesh(new T.RoundedBoxGeometry(1.9, 0.12, 1.0, 4, 0.05), material(BLUE), 0, 0.34, 0); sled.add(deck);
    for (const z of [-0.36, 0.36]) { sled.add(mesh(new T.TubeGeometry(new T.CatmullRomCurve3([V(-0.95, 0.06, z), V(0, 0.05, z), V(0.9, 0.06, z), V(1.22, 0.26, z), V(1.1, 0.5, z)]), 40, 0.05, 8), material(INK))); for (const x of [-0.6, 0.6]) sled.add(mesh(new T.CylinderGeometry(0.04, 0.04, 0.28, 10), material(INK), x, 0.2, z)); }
    // A snowball pressed by hand, so not quite round, and the powder it turns into. Nothing stays behind.
    const lump = new T.SphereGeometry(0.3, 36, 26), place = lump.attributes.position, packed = material(0xe4ecfc, { roughness: 0.95, clearcoat: 0 });
    for (let i = 0; i < place.count; i++) {
      const v = V(place.getX(i), place.getY(i), place.getZ(i)), n = v.clone().normalize();
      v.multiplyScalar(1 + 0.035 * Math.sin(n.x * 7 + n.y * 4) * Math.cos(n.z * 6 + n.y * 5) + 0.02 * Math.sin(n.y * 15 + n.x * 11)); place.setXYZ(i, v.x, v.y, v.z);
    }
    lump.computeVertexNormals();
    const snowball = add(mesh(lump, packed)), powder = add(crowd(130, new T.SphereGeometry(0.036, 8, 6), packed));
    powder.puff = (t, at) => { powder.visible = t > 0 && t < 1.3; if (powder.visible) powder.each((p, i) => { const a = chance(i, 1) * Math.PI * 2, v = 0.5 + chance(i, 2) * 1.7, k = 1 - Math.exp(-t * 4.5); p.position.set(at.x + (Math.cos(a) * v + 0.35) * k, Math.max(0.03, at.y + (Math.sin(a) * v * 0.8 + 0.35) * k - t * t * (1.1 + chance(i, 3))), at.z + 0.1 + chance(i, 4) * 0.7 * k); p.scale.setScalar(Math.max(0.001, (0.6 + chance(i, 5) * 1.3) * smooth(1 - t / (0.7 + chance(i, 6) * 0.6)))); }); };
    const extra = { flakes, confetti, tree, topper, box, spring, sled, snowball, powder };
    return { ...extra, more: Object.values(extra) };
  }

  const ACTS = {
    // The last seconds of the year, on the display.
    countdown: { lasts: 10, play({ t, b, l, o, show }) {
      const each = 0.95, n = Math.floor(t / each), past = t - 5 * each, k = t % each;
      if (past < 0) {
        show(String(5 - n)); b.jump = bump(k, 0.3) * 0.16; l.jump = bump(k - 0.05, 0.34) * (0.2 + n * 0.07); b.wide = l.wide = n / 6; b.look = [0.5, -0.5]; l.look = [-0.6, 0.8];
        b.hands[1].set(1.3, 2.7, 0.5); b.signs[1] = "point"; l.hands[0].set(-1.2, 1.5, 0.7); l.hands[1].set(1.2, 1.5, 0.7); b.quick = 16;
      } else {
        show(YEAR); o.confetti.burst(past); const s = Math.sin(t * 9), end = smooth((10 - t) / 0.5);
        b.hands[0].set(-1.5, 2.95 + s * 0.2, 0.3); b.hands[1].set(1.5, 2.95 - s * 0.2, 0.3); l.hands[0].set(-1.4, 2.6, 0.3); l.hands[1].set(1.4, 2.6, 0.3);
        b.jump = Math.abs(Math.sin(t * 4.5)) * 0.2 * end; l.jump = Math.abs(Math.sin(t * 5.2)) * 0.55 * end; l.spin = smooth((past - 0.4) / 0.7) * Math.PI * 2; b.lean = s * 0.05; b.smile = l.smile = 1; b.grin = past % 2 > 0.8 ? 1 : 0; l.grin = past % 1.7 > 0.7 ? 1 : 0; b.quick = l.quick = 18;
      }
    } },
    // The star goes on top; the little one cannot reach, so the big one lifts it.
    tree: { lasts: 10, play({ t, b, l, o }) {
      const grow = smooth(t / 0.7), up = smooth((t - 2.9) / 0.9) * (1 - smooth((t - 6) / 0.8)), placed = t > 5.1, lit = t - 6.4, peak = V(0.95, 3.18, -0.3);
      o.tree.visible = true; o.tree.position.set(0.95, 0, -0.7); o.tree.scale.setScalar(Math.max(0.01, grow) * (t > 9.6 ? 1 - smooth((t - 9.6) / 0.4) * 0.99 : 1)); o.tree.light(lit);
      b.x = -1.25; b.turn = 0.25; b.quick = 14; l.x = mix(1.75, 0.35, up); l.z = mix(1.0, 0.75, up); l.rise = up * 1.75; l.turn = -0.25; l.quick = 20;
      const held = V(l.x + 0.05, l.rise + 1.72 + (up < 0.1 ? 0 : 0.1), l.z + 0.35), go = smooth((t - 4.5) / 0.6);
      if (t < 2.7) { const hop = bump(t % 0.85 - 0.25, 0.5) * 0.55 * (t > 0.8 ? 1 : 0); l.jump = hop; held.y += hop; held.x -= 0.1; b.look = [0.8, -0.4]; l.effort = 1; }
      o.topper.visible = t < 9.7; o.topper.position.copy(held).lerp(peak, go); o.topper.rotation.y = placed ? Math.sin(t * 2) * 0.4 : 0; o.topper.scale.setScalar(lit > 0 ? 1.12 + Math.sin(t * 6) * 0.08 : 1);
      if (!placed) l.world = [o.topper.position.clone().add(V(-0.2, -0.12, 0.05)), o.topper.position.clone().add(V(0.2, -0.12, 0.05))];
      if (up > 0.02) { b.world[1] = V(l.x, l.rise - 0.02, l.z + 0.05); b.grip = [0.4, 0]; b.hands[0].set(-1.25, 1.3, 0.5); }  // it stands on one hand
      if (up > 0.3) { b.look = [0.8, 0.7]; b.effort = 1; l.look = [0.4, 0.5]; }
      if (lit > 0) { b.look = [0.8, 0.2]; l.look = [-0.4, 0.8]; b.smile = l.smile = b.wide = 1; l.grin = lit > 1 ? 1 : 0; l.jump = bump(lit % 0.6, 0.4) * 0.25; b.hands[0].set(-1.5, 2.6, 0.3); l.hands[0].set(-1.4, 2.4, 0.3); l.hands[1].set(1.4, 2.4, 0.3); }
    } },
    // A present, from someone who cannot wait to see your face.
    gift: { lasts: 8, play({ t, b, l, o }) {
      const push = smooth(t / 1.5), open = t - 3.1, out = open < 0 ? 0 : 1 - Math.exp(-open * 5) * Math.cos(open * 15), away = smooth((t - 7.3) / 0.6), step = Math.sin(t * 15) * (t < 1.5 ? 1 : 0);
      const x = mix(2.6, 0.42, push); b.x = -1.15; b.turn = 0.35; b.quick = 18; l.x = x + 1.12; l.z = 1.0; l.turn = -0.6; l.feet = [Math.max(0, step), Math.max(0, -step)]; l.quick = 22;
      o.box.visible = away < 1; o.box.position.set(x, 0, 1.0); o.box.scale.setScalar(1 - away * 0.99); const shiver = t > 2 && open < 0 ? Math.sin(t * 40) * 0.02 : 0; o.box.rotation.z = shiver;
      const fly = clamp(open / 0.9); o.box.lid.position.set(open > 0 ? 0.75 * fly : 0, 0.96 + (open > 0 ? Math.sin(fly * Math.PI) * 1.5 - fly * 0.8 : 0), open > 0 ? 0.5 * fly : 0); o.box.lid.rotation.z = open > 0 ? -fly * 6.6 : 0;
      if (t < 1.6) l.world = [V(x + 0.6, 0.6, 1.4), V(x + 0.6, 0.6, 0.8)];
      b.look = [0.7, -0.8]; l.look = [-0.7, 0.8];
      if (t > 2 && open < 0) { b.world = [V(x - 0.6, 1.0, 1.3), V(x + 0.45, 1.05, 1.45)]; b.wide = 0.6; l.wide = 1; l.hands[0].set(-0.5, 1.7, 0.75); l.hands[1].set(0.5, 1.7, 0.75); }
      if (open > 0) {
        const h = 1.35 * out * (1 - away); o.spring.visible = away < 1; o.spring.position.set(x, 0.6, 1.0); o.spring.rotation.z = Math.sin(open * 9) * 0.2 * Math.exp(-open * 0.8); o.spring.wire.scale.y = Math.max(0.05, h); o.spring.head.position.y = Math.max(0.05, h) + 0.3; o.confetti.burst(open, x, 1.2);
        const fright = hold(open, 0.08, 0.9, 0.4); b.jump = bump(open, 0.4) * 0.4; b.lean = fright * 0.14; b.wide = fright; b.look = [0.75, 0]; b.hands[0].set(-1.6, 2.7, 0.4); b.hands[1].set(1.55, 2.7, 0.4); if (open > 1.5) { b.smile = b.grin = 1; b.hands[0].set(-1.3, 1.0, 0.3); b.hands[1].set(1.3, 1.0, 0.3); }
        l.grin = l.smile = 1; l.lean = Math.sin(t * 22) * 0.06; l.hands[0].set(-0.6, 1.2, 0.75); l.hands[1].set(0.6, 1.2, 0.75);
      }
    } },
    // The little one scoops up snow, presses it into a ball and throws. It bursts into powder, and the big one brushes it off.
    snowball: { lasts: 7.4, play({ t, b, l, o, at }) {
      const pressed = 2.6, hit = pressed + 0.9, fly = clamp((t - pressed - 0.5) / 0.4), k = t - hit, goal = at("big", 0.35, 1.75, 0.75), s = o.snowball;
      b.x = -0.95; b.turn = 0.3; l.x = 1.5; l.turn = -0.45; l.quick = 20; s.visible = t > 0.5 && fly < 1;
      if (t < pressed) {
        b.look = [-0.7, 0.4]; b.hands[0].set(-1.3, 1.1, 0.4); l.look = [0, -0.85]; l.smile = 0.35;
        if (t < 0.95) {
          const dip = Math.sin(smooth(t / 0.95) * Math.PI), y = mix(1.35, 0.12, dip); l.crouch = 0.85 * dip; l.nod = 0.1 * dip; l.grip = [0.35, 0.35];
          l.world = [-0.42, 0.42].map((x) => at("little", x, 0, 0).setY(y).add(V(0, 0, 1.25))); s.position.copy(at("little", 0, 0, 0)).setY(y + 0.05).add(V(0, 0, 1.25)); s.scale.set(0.95, 0.5, 0.8);
        } else {
          const u = t - 0.95, done = clamp(u / 1.5), pat = Math.abs(Math.sin(u * 8.5)), side = Math.floor((u * 8.5) / Math.PI) % 2 ? 1 : -1, here = at("little", 0, 1.35, 1.28), gap = 0.3 + pat * 0.17;
          s.position.copy(here).add(V(0, pat * 0.03, 0)); s.rotation.set(u * 3.4, u * 2.6, 0); s.scale.set(mix(1, 0.92, done) + pat * 0.05, mix(0.67, 0.97, smooth(done)) - pat * 0.05, mix(0.85, 0.92, done));
          l.world = [here.clone().add(V(-gap, side * 0.1 * pat, 0.02)), here.clone().add(V(gap, -side * 0.1 * pat, 0.02))]; l.palms = [-0.9, 0.9]; l.grip = [0.25, 0.25]; l.effort = 0.35 * (1 - done); l.lean = side * 0.025 * pat;
        }
        return;
      }
      const u = t - pressed, back = smooth(u / 0.38), go = smooth((u - 0.42) / 0.16);
      if (u < 0.62) { l.hands[0].set(mix(mix(-0.7, -0.55, back), -1.5, go), mix(mix(1.4, 3.0, back), 2.1, go), mix(mix(1.1, -0.35, back), 1.0, go)); l.lean = mix(-0.14 * back, 0.13, go); l.turn = mix(-0.45, -0.7, back); l.quick = 30; l.effort = back * (1 - go); }
      b.quick = 22;
      if (fly < 1) {
        s.scale.setScalar(0.92); s.rotation.set(0, 0, t * 9); b.look = [mix(-0.6, 0.8, fly), 0.1];
        if (fly <= 0) s.position.copy(at("little", l.hands[0].x + 0.02, l.hands[0].y + 0.28, l.hands[0].z + 0.1));
        else { s.position.copy(at("little", -0.85, 2.75, 0.3)).lerp(goal, fly); s.position.y += Math.sin(fly * Math.PI) * 0.45; }
        return;
      }
      o.powder.puff(k, goal); b.lean = 0.12 * Math.exp(-k * 3) * Math.cos(k * 9); b.wide = k < 0.9 ? 0.9 : 0; b.look = k < 1 ? [0.2, -0.9] : [0.7, -0.5]; l.smile = l.grin = 1; l.look = [-0.8, 0.7];
      if (k > 0.75 && k < 2.1) { const sweep = Math.sin((k - 0.75) * 11); b.hands[1].set(0.45 + sweep * 0.3, 1.8 + sweep * 0.12, 1.12); b.back = [0, 1]; b.look = [0.25, -0.85]; }
      if (k < 2.1) { l.hands[0].set(-0.28, 2.05, 0.95); l.hands[1].set(0.28, 2.05, 0.95); l.jump = bump(k % 0.5, 0.34) * 0.12; }
      else { b.smile = b.grin = 1; b.hands[1].set(1.3, 2.4, 0.6); b.signs[1] = "up"; l.jump = bump(k - 2.2, 0.45) * 0.35; l.hands[0].set(-1.3, 2.4, 0.4); l.hands[1].set(1.3, 2.4, 0.4); }
    } },
    // One sled, and someone has to push.
    sled: { lasts: 9, play({ t, b, l, o, span }) {
      o.sled.visible = true; o.flakes.fall(t + 3, 0.8 * smooth(t / 0.5) * smooth((9 - t) / 0.7), span * 1.05); b.quick = l.quick = 20;
      if (t < 2.4) { // the little one arrives, sitting
        const k = 1 - (1 - clamp(t / 1.7)) ** 2, x = mix(span + 1.1, 1.2, k); o.sled.position.set(x, 0, 1.0); o.sled.rotation.set(0, Math.PI, 0); o.sled.scale.setScalar(0.85);
        l.x = x; l.z = 1.0; l.rise = 0.3; l.crouch = 0.8; l.turn = -0.3; l.smile = l.grin = 1; l.hands[0].set(-1.4, 2.4, 0.3); l.hands[1].set(1.4, 2.4, 0.3); l.lean = -0.1 * (1 - k); b.look = [0.8, -0.6]; b.wide = 0.6;
      } else if (t < 4) { // change places
        const k = smooth((t - 2.5) / 0.7); o.sled.position.set(mix(1.2, -0.3, k), 0, 1.0); o.sled.rotation.set(0, 0, 0); o.sled.scale.setScalar(1);
        l.x = mix(1.2, -1.75, k); l.z = mix(1.0, 0.9, k); l.jump = Math.sin(k * Math.PI) * 0.3; l.turn = 0.5; b.x = mix(-0.72, -0.25, smooth((t - 3.1) / 0.5)); b.z = 0.9; b.rise = 0.32 * smooth((t - 3.1) / 0.4); b.jump = bump(t - 3.1, 0.5) * 0.16; b.crouch = 0.75 * smooth((t - 3.05) / 0.35); b.look = [-0.6, -0.5]; b.wide = 0.5;
      } else { // off they go, out on one side and back on the other
        const k = t - 4, run = clamp(k / 4.2), out = span + 2.2, way = smooth(run) * (out * 2 - 0.35), x = way < out ? -0.3 + way : -0.3 + way - (out * 2 - 0.35), wind = bump(k, 4.2), step = Math.sin(t * 22) * (run < 1 ? 1 : 0);
        o.sled.position.set(x, 0, 1.0); o.sled.rotation.set(0, 0, 0); o.sled.scale.setScalar(1); const jump = Math.abs(way - out) < 0.6;
        b.x = x + 0.05; b.z = 0.9; b.rise = 0.32; b.crouch = 0.75; b.lean = wind * 0.12; b.hands[0].set(-1.5, 2.9, 0.2); b.hands[1].set(1.5, 2.9, 0.2); b.wide = run < 0.55 ? 1 : 0; b.smile = 1; b.grin = run > 0.6 ? 1 : 0; b.look = [0.8, 0];
        l.x = x - 1.45; l.z = 0.9; l.turn = 0.6; l.lean = -0.2 * wind; l.feet = [Math.max(0, step), Math.max(0, -step)]; l.world = [V(x - 0.95, 0.75, 1.3), V(x - 0.95, 0.75, 0.8)]; l.effort = 1; if (run >= 1) { l.world = [null, null]; l.grin = l.smile = 1; l.hands[0].set(-1.4, 2.4, 0.3); l.hands[1].set(1.4, 2.4, 0.3); }
        b.snap = l.snap = jump;
      }
    } },
  };

  // The blanket's own winter print.
  function blanket(pen) {
    pen.fillStyle = "#1d4ed8"; pen.fillRect(0, 0, 256, 256); pen.strokeStyle = "#d5e0ff"; pen.lineCap = "round";
    for (const [x, y, r] of [[64, 64, 30], [192, 64, 18], [128, 192, 24], [0, 192, 16], [256, 192, 16]]) for (let i = 0; i < 6; i++) {
      const a = (i * Math.PI) / 3 + 0.2, c = Math.cos(a), s = Math.sin(a), arm = (k, turn) => { pen.lineTo(x + c * r * k + Math.cos(a + turn) * r * 0.3, y + s * r * k + Math.sin(a + turn) * r * 0.3); };
      pen.lineWidth = 5; pen.beginPath(); pen.moveTo(x, y); pen.lineTo(x + c * r, y + s * r); pen.moveTo(x + c * r * 0.6, y + s * r * 0.6); arm(0.6, 0.8); pen.moveTo(x + c * r * 0.6, y + s * r * 0.6); arm(0.6, -0.8); pen.stroke();
    }
  }
  return { ACTS, things, blanket, dress };
};
