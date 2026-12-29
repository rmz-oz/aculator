// The calculator aculator is named after (#40) and its apprentice. The big one types
// a number on its own keys; the little one repeats it, or shows how much it rose.
//
//   <canvas class="calculator" data-show='{"label": "PO3", "from": "66.0", "text": "74.2", "gain": "+8.2", "tone": "good", "hop": true}'>
//
// canvas.calculator.type({...}) types another number, .act("scan") plays one of ACTS,
// .words("HELLO") says it in words, .act("") ends it, .mood("away") covers the eyes. Everything they show is also written
// on the page, so the canvas is hidden from screen readers, and without WebGL it is
// left out. THREE is vendor/three-0.188.0.subset.min.js: the classes used below,
// bundled from the npm package with esbuild.
"use strict";
{
  const T = window.THREE;
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const comma = document.documentElement.lang.startsWith("tr");
  const FONT = '"Schibsted Grotesk", system-ui, sans-serif';
  const INK = 0x10141f, BLUE = 0x1d4ed8, WHITE = 0xf4f5f8;
  const TONES = { good: "#8fb0ff", low: "#ff8a96", plain: "#e8edfa" };
  const BIG_KEYS = ["789÷", "456×", "123−", `0${comma ? "," : "."}=+`], LITTLE_KEYS = ["789=", `456${comma ? "," : "."}`, "1230"];
  const KEY_EVERY = 0.28, PLAY_AFTER = 8, SLEEP_AFTER = 20, IDLE_AFTER = 38, SMALL = 0.5;

  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const mix = (a, b, k) => a + (b - a) * k;
  const smooth = (k) => { k = clamp(k); return k * k * (3 - 2 * k); };
  const bump = (t, length) => (t >= 0 && t < length ? Math.sin((t / length) * Math.PI) : 0);
  const hold = (t, rise, stay, fall) => (t < 0 ? 0 : t < rise ? smooth(t / rise) : smooth(1 - (t - rise - stay) / fall));
  const ease = (dt, speed) => 1 - Math.exp(-dt * speed);
  const keyOf = (c) => (c === "/" ? "÷" : c);
  const V = (x, y, z) => new T.Vector3(x, y, z);

  let plain = false;  // no graphics card: matte materials, which a processor can draw
  function physical({ color = 0xffffff, map = null, side = T.FrontSide, transparent = false, opacity = 1, ...more }) {
    const basic = { color, map, side, transparent, opacity };
    return plain ? new T.MeshLambertMaterial(basic) : new T.MeshPhysicalMaterial({ ...basic, ...more });
  }
  // For the little screen: the end of a long number, and a word only when all of it fits.
  const brief = (text) => (text.length > 4 && !/\d/.test(text) ? "=" : text.split("/")[0].replace("%", "").slice(-4));
  const material = (color, more) => physical({ color, roughness: 0.38, clearcoat: 0.4, clearcoatRoughness: 0.25, ...more });
  function mesh(geometry, m, x = 0, y = 0, z = 0) {
    const out = new T.Mesh(geometry, m);
    out.castShadow = out.receiveShadow = true;
    out.position.set(x, y, z);
    return out;
  }
  function painted(width, height) {
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const texture = new T.CanvasTexture(canvas);
    texture.colorSpace = T.SRGBColorSpace;
    texture.anisotropy = 8;
    return { texture, pen: canvas.getContext("2d") };
  }

  // A soft cone along a bend: nightcaps, moustaches.
  function droop(points, wide) {
    const way = points.map((p) => V(...p)), long = way.length > 3, bend = long ? new T.CatmullRomCurve3(way) : new T.QuadraticBezierCurve3(...way), rings = long ? 60 : 24, round = 28, at = [], uv = [], index = [];
    for (let i = 0; i <= rings; i++) {
      const k = i / rings, c = bend.getPoint(k), d = bend.getTangent(k), size = wide * (long ? 1 - 0.8 * k ** 0.6 : 1 - k * 0.86);
      for (let j = 0; j <= round; j++) {
        const a = (j / round) * Math.PI * 2;
        uv.push(j / round, k);
        at.push(c.x + d.y * Math.cos(a) * size, c.y - d.x * Math.cos(a) * size, c.z + Math.sin(a) * size * 0.8);
        if (i < rings && j < round) { const n = i * (round + 1) + j, m = n + round + 1; index.push(n, m, m + 1, n, m + 1, n + 1); }
      }
    }
    const out = new T.BufferGeometry();
    out.setAttribute("position", new T.BufferAttribute(new Float32Array(at), 3));
    out.setAttribute("uv", new T.BufferAttribute(new Float32Array(uv), 2));
    out.setIndex(index);
    out.computeVertexNormals();
    return out;
  }

  function display(width, height) {
    const H = 264, W = Math.round((H * width) / height), { texture, pen } = painted(W, H), group = new T.Group();
    const face = new T.Mesh(new T.PlaneGeometry(width, height), new T.MeshBasicMaterial({ map: texture, toneMapped: false }));
    face.position.z = 0.037;
    group.add(mesh(new T.RoundedBoxGeometry(width + 0.12, height + 0.12, 0.06, 6, 0.029), material(0x0a0d14, { roughness: 0.1, clearcoat: 1 })), face);
    let was = "";
    group.show = ({ label = "", text = "", tone, draw, key }) => {
      const now = [label, text, tone, key].join("|");
      if (now === was) return;
      was = now;
      pen.fillStyle = "#0a0d14";
      pen.fillRect(0, 0, W, H);
      if (draw) { draw(pen, W, H); texture.needsUpdate = true; return; }
      pen.fillStyle = TONES[tone] || TONES.plain;
      pen.textBaseline = "middle";
      pen.textAlign = "left";
      pen.font = `700 76px ${FONT}`;
      pen.fillText(label, 34, H / 2 + 14);
      const room = W - 72 - (label ? pen.measureText(label).width + 26 : 0);
      pen.textAlign = "right";
      pen.font = `700 170px ${FONT}`;
      pen.font = `700 ${Math.min(170, (170 * room) / Math.max(1, pen.measureText(text).width))}px ${FONT}`;
      pen.fillText(text, W - 38, H / 2 + 8);
      texture.needsUpdate = true;
    };
    return group;
  }

  function keypad(rows, stepX, stepY, size) {
    const pad = new T.Group(), keys = {};
    const outline = [[0, -0.06], [0.218, -0.06], [0.218, 0], [0.2, 0.06], [0.12, 0.095], [0, 0.1]].map((p) => new T.Vector2(...p));
    const dome = new T.LatheGeometry(new T.SplineCurve(outline).getPoints(20), 40);
    const dark = material(0x14171f, { roughness: 0.35 }), blue = material(BLUE, { roughness: 0.3, clearcoat: 0.8 }), gray = material(0x59617a);
    rows.forEach((row, r) => [...row].forEach((name, c) => {
      const key = new T.Group();
      key.position.set((c - (row.length - 1) / 2) * stepX, ((rows.length - 1) / 2 - r) * stepY, 0);
      key.scale.set(size, size, 1);
      const cap = mesh(dome, name === "=" ? blue : "÷×−+".includes(name) ? gray : dark);
      cap.rotation.x = Math.PI / 2;
      const { texture, pen } = painted(128, 96);
      pen.font = `700 64px ${FONT}`;
      pen.textAlign = "center";
      pen.textBaseline = "middle";
      pen.fillStyle = "#fff";
      pen.fillText(name, 64, 51);
      const print = new T.Mesh(new T.PlaneGeometry(0.413, 0.31), new T.MeshBasicMaterial({ map: texture, transparent: true, depthWrite: false, toneMapped: false }));
      print.position.z = 0.108;
      key.add(cap, print);
      pad.add(key);
      keys[name] = key;
    }));
    pad.keys = keys;
    pad.press = (mind) => {
      Object.values(keys).forEach((key, i) => { key.position.z = bump(mind.tickled - i * 0.035, 0.25) * 0.09; });
      if (mind.typing) mind.job.keys.forEach((name, n) => { if (keys[name]) keys[name].position.z -= bump(mind.job.at - n * KEY_EVERY, KEY_EVERY * 0.9) * 0.06; });
    };
    return pad;
  }

  // Brows never slope down to the middle: that reads as anger. Each returns a shape around x = 0.
  const arc = (r, length, rise, thick, color) => {
    const g = new T.Group(), m = material(color, { roughness: 0.6, clearcoat: 0.1 });
    const a = V(-r * length, 0, 0), b = V(r * length, 0, 0);
    g.add(mesh(new T.TubeGeometry(new T.QuadraticBezierCurve3(a, V(0, r * rise * 2, 0), b), 20, r * thick, 10), m));
    for (const end of [a, b]) g.add(mesh(new T.SphereGeometry(r * thick, 12, 10), m, end.x, end.y, 0));
    return g;
  };
  const BROWS = {
    arc: (r) => arc(r, 0.42, 0.17, 0.062, INK),
    soft: (r) => arc(r, 0.36, 0.13, 0.13, 0x8d97ab),
    dots: (r) => { const g = new T.Group(), dot = mesh(new T.SphereGeometry(r * 0.17, 20, 16), material(INK)); dot.scale.set(1.25, 0.85, 0.7); g.add(dot); return g; },
    felt: (r) => arc(r, 0.4, 0.15, 0.062, INK),
    none: () => new T.Group(),
  };

  // A round patch that lies on the unit ball, `angle` wide from its middle: it can turn with the look and never leaves the eye.
  function patch(angle, height, m) {
    const rings = 7, slices = 36, at = [], uv = [], index = [];
    for (let i = 0; i <= rings; i++) for (let k = 0; k <= slices; k++) {
      const a = (k / slices) * Math.PI * 2;
      uv.push(0.5 + (i / rings) * Math.cos(a) * 0.5, 0.5 + (i / rings) * Math.sin(a) * 0.5);
      at.push(0, 0, 0);
      if (i < rings && k < slices) { const n = i * (slices + 1) + k, below = n + slices + 1; index.push(n, below, below + 1, n, below + 1, n + 1); }
    }
    const geometry = new T.BufferGeometry();
    geometry.setAttribute("position", new T.BufferAttribute(new Float32Array(at), 3));
    geometry.setAttribute("normal", new T.BufferAttribute(new Float32Array(at), 3));
    geometry.setAttribute("uv", new T.BufferAttribute(new Float32Array(uv), 2));
    geometry.setIndex(index);
    const out = new T.Mesh(geometry, m);
    let was = 0;
    out.widen = (size) => {
      if (Math.abs(size - was) < 0.002) return;
      was = size;
      const { position, normal } = geometry.attributes;
      for (let i = 0; i <= rings; i++) for (let k = 0; k <= slices; k++) {
        const t = angle * size * (i / rings), a = (k / slices) * Math.PI * 2, n = i * (slices + 1) + k;
        const x = Math.sin(t) * Math.cos(a), y = Math.sin(t) * Math.sin(a), z = Math.cos(t);
        position.setXYZ(n, x * height, y * height, z * height);
        normal.setXYZ(n, x, y, z);
      }
      position.needsUpdate = normal.needsUpdate = true;
    };
    out.widen(1);
    out.frustumCulled = false;
    return out;
  }
  function iris() {
    const { texture, pen } = painted(256, 256), glow = pen.createRadialGradient(128, 196, 8, 128, 150, 112);
    pen.fillStyle = "#05070c"; pen.fillRect(0, 0, 256, 256);
    glow.addColorStop(0, "#3f6df0"); glow.addColorStop(0.55, "#14286b"); glow.addColorStop(1, "#05070c");
    pen.fillStyle = glow; pen.beginPath(); pen.arc(128, 128, 112, 0, 7); pen.fill();
    pen.fillStyle = "#05070c"; pen.beginPath(); pen.arc(128, 116, 74, 0, 7); pen.fill();
    return texture;
  }

  function eyes(r, dx, brows) {
    const both = new T.Group(), colour = iris();
    const parts = [-1, 1].map((side) => {
      const eye = new T.Group(), ball = new T.Group(), look = new T.Group(), brow = BROWS[brows](r);
      eye.position.x = side * dx;
      ball.scale.set(r, r * 1.12, r * 0.62);
      const black = patch(Math.asin(r > 0.45 ? 0.56 : 0.52), 1.012, physical({ map: colour, roughness: 1, specularIntensity: 0 }));
      const white = () => new T.MeshBasicMaterial({ color: 0xffffff, toneMapped: false });
      const shine = (angle, x, y) => { const holder = new T.Group(), dot = patch(angle, 1.024, white()); holder.rotation.set(-y, x, 0); holder.add(dot); look.add(holder); return dot; };
      look.add(black);
      const bright = shine(0.17, -0.2, 0.24), spark = shine(0.085, 0.2, -0.2);
      ball.add(mesh(new T.SphereGeometry(1, 40, 30), material(0xffffff, { roughness: 0.16, clearcoat: 1 })), look);
      const skin = material(WHITE, { roughness: 0.45, clearcoat: 0.2, side: T.DoubleSide }), line = material(INK);
      const lid = (flip) => {
        const turn = new T.Group(), half = mesh(new T.SphereGeometry(1.06, 40, 16, 0, Math.PI * 2, 0, Math.PI / 2), skin), lash = mesh(new T.TorusGeometry(1.06, 0.05, 10, 60), line);
        if (flip) half.rotation.x = Math.PI;
        lash.rotation.x = Math.PI / 2;
        turn.add(half, lash);
        ball.add(turn);
        return turn;
      };
      const upper = lid(false), lower = lid(true);
      eye.add(ball, brow);
      both.add(eye);
      return { eye, look, black, bright, spark, upper, lower, brow, side };
    });
    let browsOn = true;
    both.brows = (on) => { browsOn = on; };
    let next = 1.5, blink = 9, mark = 0, grin = 0;
    both.pose = (dt, p) => {
      next -= dt; blink += dt;
      if (next < 0) { next = 2 + Math.random() * 3; blink = 0; }
      const shut = Math.max(bump(blink, 0.17), p.close), feeling = Math.max(p.smile, p.worry, p.wide * 0.9);
      mark += ((feeling > 0.25 ? 1 : 0) - mark) * ease(dt, 10);
      grin += ((p.grin > 0.5 && shut < 0.5 ? 1 : 0) - grin) * ease(dt, 22);
      const grow = 1 + Math.max(p.wide, p.smile * 0.55) * 0.3;
      for (const { eye, look, brow, black, bright, spark, upper, lower, side } of parts) {
        // Open, the lids rest behind the ball. Closing comes from above; a grin comes from below and leaves a smiling arc.
        upper.rotation.x = mix(mix(-1.05 + p.worry * 0.18, -1.5, grin), 0.72, shut);
        upper.rotation.z = side * p.worry * -0.26 * (1 - shut);
        lower.rotation.x = mix(1.5, -0.48, grin);
        look.visible = grin < 0.75 && shut < 0.93;
        lower.visible = grin > 0.02;
        black.widen(grow); bright.widen(0.85 + grow * 0.2 + p.smile * 0.25); spark.widen(1 + p.smile * 0.8);
        look.rotation.set(-p.look[1] * 0.46, p.look[0] * 0.5, 0);
        eye.scale.setScalar(side > 0 ? 1 + p.lens * 0.32 : 1);
        brow.position.set(0, r * (1.42 + p.smile * 0.2 + p.wide * 0.22 - p.effort * 0.1), r * 0.2);
        brow.rotation.z = side * -(0.12 + p.worry * 0.38);
        brow.visible = browsOn;
        if (brows === "felt") { brow.scale.setScalar(Math.max(0.001, mark)); brow.visible = browsOn && mark > 0.02; }
      }
    };
    return both;
  }

  // Hands grow along +y from the wrist; `pose` curls the fingers, spreads them, or leaves one out to point.
  function finger(r, length, m) {
    const base = new T.Group(), joint = new T.Group();
    base.add(mesh(new T.CapsuleGeometry(r, length, 6, 14), m, 0, length / 2, 0), joint);
    joint.position.y = length;
    joint.add(mesh(new T.CapsuleGeometry(r * 0.96, length * 0.8, 6, 14), m, 0, length * 0.4, 0));
    base.joint = joint;
    return base;
  }
  function fingers(s, m) {
    const r = 0.066, hand = new T.Group(), palm = mesh(new T.SphereGeometry(0.2, 28, 20), m, 0, 0.02, 0), gap = r * 2.05;
    palm.scale.set(1.08, 1, 0.66);
    const list = [-1, 0, 1].map((n) => { const f = finger(r, 0.13, m); f.position.set(-s * n * gap, 0.15 - Math.abs(n) * 0.025, 0); hand.add(f); return f; });  // the last one is next to the thumb
    const thumb = finger(r * 1.05, 0.11, m);
    thumb.position.set(-s * 0.17, 0.0, 0.03);
    hand.add(palm, thumb);
    const seam = material(0x4a5470, { roughness: 0.6 });  // three seams, as on a cartoon glove: this is the back
    for (const n of [-1, 0, 1]) { const line = mesh(new T.CapsuleGeometry(0.013, 0.1, 4, 8), seam, n * gap * 0.9, 0.045, -0.128 + Math.abs(n) * 0.018); line.rotation.z = -n * 0.12; hand.add(line); }
    const cuff = mesh(new T.TorusGeometry(0.115, 0.05, 12, 28), material(BLUE), 0, -0.19, 0);
    cuff.rotation.x = Math.PI / 2;
    hand.add(cuff);
    hand.scale.setScalar(1.14);
    hand.pose = (curl, spread, sign) => {
      list.forEach((f, n) => {
        const bent = sign === "point" ? (n === 2 ? 0 : 1) : sign === "up" ? 1 : curl;
        f.rotation.set(bent * 1.35, 0, s * (n - 1) * -0.3 * spread * (1 - bent));
        f.joint.rotation.x = bent * 1.75;
      });
      const out = sign === "up" ? 1 : sign === "point" ? 0.1 : 1 - curl * 0.75;
      thumb.rotation.set(0.35 * (1 - out), 0, s * mix(0.12, 0.95, out) * (sign === "up" ? 1.5 : 1));
      thumb.joint.rotation.z = s * (sign === "up" ? 0 : -0.35);
    };
    return hand;
  }
  const SIZES = {
    big: { W: 2.3, H: 3.05, D: 0.46, R: 0.22, screen: [1.8, 0.66, 2.5], pad: [BIG_KEYS, 0.47, 0.44, 0.92, 1.13], eye: [0.38, 0.43, 3.44], lift: 0.72, shoulder: 1.92 },
    little: { W: 2.5, H: 2.3, D: 0.86, R: 0.42, screen: [1.72, 0.6, 1.78], pad: [LITTLE_KEYS, 0.5, 0.4, 0.88, 0.83], eye: [0.51, 0.57, 2.68], lift: 0.5, shoulder: 1.25 },
  };

  // One friend: a body with legs, arms and a face, posed every frame from a plain list of wishes.
  function friend({ W, H, D, R, screen: [sw, sh, sy], pad: [rows, kx, ky, ks, py], eye: [er, ex, ey], lift, shoulder }, brows) {
    const root = new T.Group(), top = new T.Group(), screen = display(sw, sh), pad = keypad(rows, kx, ky, ks), face = eyes(er, ex, brows), ink = material(INK);
    const body = mesh(new T.RoundedBoxGeometry(W, H, D, 8, R), material(WHITE, { roughness: 0.42, clearcoat: 0.25 }), 0, H / 2 + 0.03, 0);
    top.add(body);
    screen.position.set(0, sy, D / 2 - 0.01);
    pad.position.set(0, py, D / 2 + 0.04);
    face.position.set(0, ey, D * 0.24);
    const mouth = new T.Group(), inside = mesh(new T.SphereGeometry(1, 36, 24), material(0x4a1230, { roughness: 0.8, clearcoat: 0 })), tongue = mesh(new T.SphereGeometry(0.66, 28, 18), material(0xe58aae, { roughness: 0.5 }), 0, -0.48, 0.2);  // only for yawning
    inside.scale.z = 0.25; tongue.scale.set(1, 0.6, 0.25);
    mouth.add(inside, tongue);
    mouth.position.set(0, H - 0.06, D / 2 + 0.16);
    top.add(screen, pad, face, mouth);
    root.add(top);
    const limb = () => { const m = mesh(new T.BufferGeometry(), ink); root.add(m); return m; };
    const stretch = (m, a, bend, b, r) => { m.geometry.dispose(); m.geometry = new T.TubeGeometry(new T.QuadraticBezierCurve3(a, bend, b), 16, r, 10); };
    const sides = [-1, 1].map((s) => {
      const hand = fingers(s, ink);
      hand.rotation.order = "ZXY";
      hand.way = V(s * 0.3, -1, 0);
      hand.curl = 0.6;
      hand.spread = 0;
      hand.flip = 0;
      hand.position.set(s * 1.5, 1.4, 0.2);
      const foot = mesh(new T.CapsuleGeometry(0.14, 0.26, 8, 18), ink);
      foot.rotation.x = Math.PI / 2;
      root.add(hand, foot);
      return { s, hand, foot, arm: limb(), leg: limb() };
    });
    const soft = { hand: 1, x: null, z: 0, lean: 0, turn: -0.14, nod: 0, crouch: 0, close: 0, smile: 0, worry: 0, wide: 0, effort: 0, lens: 0, grin: 0, roll: 0, rise: 0, tall: 0, yawn: 0 };
    let stretchy = 0, speed = 0, was = 0;
    const spot = (v) => v.applyEuler(top.rotation).multiply(top.scale).add(top.position);
    return {
      root, top, body, screen, pad, sides, face, eye: { r: er, x: ex, y: ey, z: D * 0.24 }, look: [0, 0], height: H, half: W / 2, front: D / 2,
      wishes(clock) {
        const swing = Math.sin(clock * 2) * 0.03;
        return { hand: 1, x: 0, z: 0, lean: 0, turn: -0.14, nod: 0, crouch: 0, jump: 0, close: 0, smile: 0, worry: 0, wide: 0, effort: 0, lens: 0, grin: 0, spin: 0, roll: 0, rise: 0, tall: 0, yawn: 0, look: null, quick: 11,
          hands: [V(-W / 2 - 0.38, H * 0.33 + swing, 0.22), V(W / 2 + 0.38, H * 0.33 - swing, 0.22)], world: [null, null], palms: [0, 0], signs: ["", ""], feet: [0, 0] };
      },
      pose(dt, p, clock) {
        if (soft.x === null || p.snap) soft.x = p.x;
        const k = ease(dt, 9);
        for (const name of Object.keys(soft)) soft[name] += (p[name] - soft[name]) * (name === "close" || name === "grin" ? ease(dt, 14) : k);
        for (const i of [0, 1]) this.look[i] += (p.look[i] - this.look[i]) * ease(dt, 7);
        // A light spring: they settle softly after every jump.
        const push = (p.jump - was) / Math.max(dt, 0.004);
        was = p.jump;
        speed += (-stretchy * 260 - speed * 11 + (p.jump > 0.02 ? clamp(push * -5, -30, 30) : 0)) * dt;
        stretchy = clamp(stretchy + speed * dt, -0.12, 0.12);
        mouth.visible = soft.yawn > 0.03;
        mouth.scale.set(er * (0.24 + soft.yawn * 0.16), er * (0.06 + soft.yawn * 0.42), er);
        const tall = 1 + soft.tall + stretchy + Math.sin(clock * 2) * 0.004;
        root.position.set(soft.x, soft.rise + p.jump, soft.z);
        root.rotation.set(0, (soft.turn + p.spin) * (1 - Math.abs(soft.roll)), soft.roll * Math.PI / 2);
        top.scale.set(1 / Math.sqrt(tall), tall, 1 / Math.sqrt(tall));
        const up = lift * (1 - soft.crouch);
        top.position.y = up;
        top.rotation.set(-0.05 + soft.nod, 0, soft.lean);
        root.updateMatrixWorld(true);
        for (const { s, hand, foot, arm, leg } of sides) {
          const i = s < 0 ? 0 : 1, goal = p.world[i] ? root.worldToLocal(p.world[i].clone()) : spot(p.hands[i].clone());
          const sign = p.signs[i], point = sign === "point";
          if (point && p.tap) goal.addScaledVector(V(-s * 0.7, 0.35, -0.62), -0.47);  // the fingertip meets the key, not the palm
          hand.position.lerp(goal, ease(dt, p.quick));
          const from = spot(V(s * (W / 2 - 0.05), shoulder, 0.02)), middle = from.clone().lerp(hand.position, 0.5), slack = clamp(1.75 - from.distanceTo(hand.position), 0.15, 1.2);
          const across = clamp((W / 2 + 0.1 - s * hand.position.x) * 0.8);  // the elbow goes out and forward around the body
          middle.x += s * (slack * 0.7 + across * 0.55); middle.y -= slack * 0.3; middle.z += 0.1 + across * (0.2 + D * 0.4);
          stretch(arm, from, middle, hand.position, 0.085);
          // The hand goes on where the arm points; raised hands open, resting ones close softly.
          const way = p.aim?.[i] ? p.aim[i] : point && p.tap ? V(-s * 0.7, 0.35, -0.62) : sign === "up" ? V(s, 0.05, 0.3) : sign === "point" ? V(0, 1, 0.1) : hand.position.clone().sub(middle).normalize();
          hand.way.lerp(way, ease(dt, 14));
          const raised = smooth((hand.position.y - top.position.y - shoulder * 1.1) / 0.4), flat = Math.hypot(hand.way.x, hand.way.y);
          hand.curl += ((p.grip?.[i] ?? mix(0.6, 0.05, raised)) - hand.curl) * ease(dt, 12);
          hand.spread += ((p.fan?.[i] ?? raised) - hand.spread) * ease(dt, 12);
          hand.flip += ((p.back?.[i] ?? 0) - hand.flip) * ease(dt, 12);
          hand.rotation.set(Math.atan2(hand.way.z, flat) * 0.8, Math.PI * Math.max(hand.flip, smooth((-0.1 - hand.way.y) / 0.5)), Math.atan2(-hand.way.x, hand.way.y) + p.palms[i]);
          hand.scale.setScalar(1.14 * soft.hand);
          hand.pose(hand.curl, hand.spread, sign);
          foot.position.set(s * (W * 0.24 + soft.crouch * 0.3), 0.14 + p.feet[i] * 0.22, 0.2 + soft.crouch * 0.6);
          const hip = spot(V(s * W * 0.22, 0.12, 0)), end = V(foot.position.x, foot.position.y + 0.02, foot.position.z - 0.1), knee = hip.clone().lerp(end, 0.5);
          knee.z += 0.12 + soft.crouch * 0.5; knee.x += s * soft.crouch * 0.3;
          stretch(leg, hip, knee, end, 0.095);
        }
        face.pose(dt, { ...soft, look: this.look });
      },
    };
  }

  // What each one is showing and feeling.
  function mind() {
    const now = { label: "", text: "0", tone: "plain" };
    const m = {
      now, shown: now, job: null, typing: false, hopped: 99, saddened: 99, tickled: 99,
      type({ label = "", text, tone = "plain", hop = false }, after = 0) { m.job = { label, text, tone, hop, at: -after, keys: [...[...text].map(keyOf), "="] }; },
      tick(dt) {
        for (const name of ["hopped", "saddened", "tickled"]) m[name] += dt;
        m.shown = now;
        m.ended = false;
        const job = m.job;
        if (job) {
          job.at += dt;
          const count = clamp(Math.floor((job.at - 0.1) / KEY_EVERY) + 1, 0, job.text.length);
          if (job.at > 0 && count) m.shown = { label: job.label, text: job.text.slice(0, count), tone: "plain" };
          if (job.at > (job.text.length + 0.6) * KEY_EVERY) {
            Object.assign(now, { label: job.label, text: job.text, tone: job.tone });
            if (job.hop) m.hopped = -0.12;
            if (job.tone === "low") m.saddened = 0;
            m.shown = now;
            m.job = null;
            m.ended = true;
          }
        }
        m.typing = Boolean(m.job && m.job.at > 0);
        m.joy = hold(m.hopped, 0.15, 1.6, 0.5);
        m.jump = bump(m.hopped, 0.55) + bump(m.hopped - 0.55, 0.4) * 0.5;
      },
    };
    return m;
  }

  // Things they hold.
  function things(scene, season) {
    const add = (o) => { o.visible = false; scene.add(o); return o; };
    const sheet = painted(256, 340);
    sheet.pen.fillStyle = "#fff"; sheet.pen.fillRect(0, 0, 256, 340);
    sheet.pen.fillStyle = "#10141f"; sheet.pen.font = `700 34px ${FONT}`; sheet.pen.fillText("CSE311", 24, 52);
    sheet.pen.fillStyle = "#c9cfdb"; for (const y of [88, 124, 160, 196]) sheet.pen.fillRect(24, y, y % 72 ? 200 : 160, 12);
    sheet.pen.fillStyle = "#1d4ed8"; sheet.pen.font = `700 84px ${FONT}`; sheet.pen.fillText("74", 126, 306);
    const page = physical({ map: sheet.texture, roughness: 0.8, side: T.DoubleSide, emissive: 0xffffff, emissiveMap: sheet.texture, emissiveIntensity: 0.12 });
    const paper = add(mesh(new T.PlaneGeometry(1.3, 1.73), page));
    const phone = add(new T.Group()), glass = new T.MeshBasicMaterial({ color: 0x8fb0ff, toneMapped: false });
    const flash = new T.Mesh(new T.SphereGeometry(0.16, 20, 14), new T.MeshBasicMaterial({ color: 0xffffff, transparent: true, toneMapped: false }));
    flash.position.set(0.1, 0.3, -0.12);
    phone.add(mesh(new T.RoundedBoxGeometry(0.5, 0.92, 0.09, 5, 0.04), material(INK)), new T.Mesh(new T.PlaneGeometry(0.42, 0.8), glass).translateZ(0.05), flash);
    const lens = add(new T.Group()), rim = mesh(new T.TorusGeometry(0.34, 0.05, 12, 44), material(BLUE)), grip = mesh(new T.CapsuleGeometry(0.06, 0.42, 6, 14), material(INK), 0.36, -0.44, 0);
    grip.rotation.z = 0.68;
    lens.add(rim, grip, new T.Mesh(new T.SphereGeometry(0.33, 24, 16), physical({ color: 0xffffff, transparent: true, opacity: 0.16, roughness: 0.05 })).translateZ(-0.02));
    lens.children[2].scale.z = 0.15;
    const lock = add(new T.Group()), bow = mesh(new T.TorusGeometry(0.25, 0.065, 12, 36, Math.PI), material(0xaab3c5, { metalness: 0.85, roughness: 0.25 }), 0, 0.4, 0);
    for (const s of [-1, 1]) bow.add(mesh(new T.CapsuleGeometry(0.065, 0.26, 6, 14), bow.material, s * 0.25, -0.12, 0));
    lock.add(bow, mesh(new T.RoundedBoxGeometry(0.86, 0.72, 0.28, 6, 0.12), material(BLUE)), mesh(new T.CapsuleGeometry(0.05, 0.1, 6, 12), material(INK), 0, -0.02, 0.13));
    const dart = new T.BufferGeometry(), t = [0, 0, 0.62], n = [0, 0, -0.5], k = [0, -0.26, -0.42], l = [-0.46, 0.06, -0.52], r = [0.46, 0.06, -0.52];
    dart.setAttribute("position", new T.BufferAttribute(new Float32Array([...t, ...l, ...n, ...t, ...n, ...r, ...t, ...n, ...k]), 3));
    dart.computeVertexNormals();
    const plane = add(mesh(dart, physical({ color: 0xffffff, roughness: 0.7, side: T.DoubleSide, emissive: 0x9db8ff, emissiveIntensity: 0.25 })));
    const cube = new T.RoundedBoxGeometry(0.42, 0.42, 0.42, 4, 0.07);
    const cubes = [BLUE, 0x5f86ee, BLUE, 0x5f86ee].map((color) => add(mesh(cube, material(color))));
    const pile = add(new T.Group()), leaf = new T.RoundedBoxGeometry(1.15, 0.07, 0.86, 2, 0.02);
    for (let i = 0; i < 7; i++) { const sheet = mesh(leaf, material(i % 3 === 1 ? 0xc9d8ff : 0xffffff, { roughness: 0.8, clearcoat: 0 }), 0, i * 0.105, 0); sheet.rotation.y = Math.sin(i * 5) * 0.12; pile.add(sheet); }
    const signs = ["+", "−", "×", "÷", "=", "%"].map((sign, i) => {
      const { pen, texture } = painted(160, 160);
      pen.fillStyle = "#fff"; pen.font = `700 150px ${FONT}`; pen.textAlign = "center"; pen.textBaseline = "middle"; pen.fillText(sign, 80, 84);
      return add(new T.Mesh(new T.PlaneGeometry(1, 1), new T.MeshBasicMaterial({ map: texture, transparent: true, toneMapped: false, depthWrite: false })));
    });
    const stamp = add(new T.Group());
    stamp.add(mesh(new T.CapsuleGeometry(0.11, 0.3, 8, 16), material(INK), 0, 0.26, 0), mesh(new T.RoundedBoxGeometry(0.5, 0.18, 0.36, 4, 0.06), material(BLUE)));
    const tick = add(new T.Group()), stroke = (x, y, length, turn) => { const m = new T.Mesh(new T.CapsuleGeometry(0.055, length, 6, 12), new T.MeshBasicMaterial({ color: BLUE, toneMapped: false })); m.position.set(x, y, 0); m.rotation.z = turn; m.scale.z = 0.25; tick.add(m); };
    stroke(-0.15, -0.04, 0.2, 0.75); stroke(0.1, 0.06, 0.46, -0.6);
    // For the night: a blanket over both and a nightcap.
    const blanket = add(new T.Group()), across = 60, down = 18, points = [], prints = [], faces = [];
    const edge = (x) => mix(1.62, 0.78, smooth((x - 0.35) / 0.75));  // higher over the big one
    for (let j = 0; j <= down; j++) for (let i = 0; i <= across; i++) {
      const x = mix(-2.25, 2.3, i / across), v = j / down, side = Math.pow(Math.abs(x / 2.3), 6);
      const fold = Math.sin(x * 5.2 + v * 1.4) * 0.13 * v + Math.sin(x * 2.3) * 0.05;
      points.push(x * (1 + v * 0.06), mix(edge(x) - side * 0.35, 0.02, v), 0.62 + Math.sin(v * Math.PI * 0.5) * 0.85 + fold - side * 0.9);
      prints.push(x * 0.62, 1 - v * 1.15 * edge(x) / 1.62);
      if (i < across && j < down) { const n = j * (across + 1) + i, m = n + across + 1; faces.push(n, m, m + 1, n, m + 1, n + 1); }
    }
    const cloth = new T.BufferGeometry();
    cloth.setAttribute("position", new T.BufferAttribute(new Float32Array(points), 3));
    cloth.setAttribute("uv", new T.BufferAttribute(new Float32Array(prints), 2));
    cloth.setIndex(faces);
    cloth.computeVertexNormals();
    const print = painted(256, 256);
    print.pen.fillStyle = "#1d4ed8"; print.pen.fillRect(0, 0, 256, 256);
    print.pen.fillStyle = "#b9ccff"; print.pen.font = `700 62px ${FONT}`; print.pen.textAlign = "center"; print.pen.textBaseline = "middle";
    [["+", 64, 64], ["×", 192, 64], ["÷", 128, 192], ["−", 0, 192], ["−", 256, 192]].forEach((mark) => print.pen.fillText(...mark));
    season?.blanket(print.pen);
    print.texture.wrapS = print.texture.wrapT = T.RepeatWrapping;
    blanket.add(mesh(cloth, material(0xffffff, { map: print.texture, roughness: 0.85, clearcoat: 0, side: T.DoubleSide })));
    const hem = Array.from({ length: across + 1 }, (_, i) => V(points[i * 3], points[i * 3 + 1], points[i * 3 + 2]));
    blanket.add(mesh(new T.TubeGeometry(new T.CatmullRomCurve3(hem), 90, 0.095, 10), material(0xdfe7ff, { roughness: 0.8, clearcoat: 0 })));
    const cap = add(new T.Group()), felt = droop([[0, 0, 0], [0.02, 0.95, 0], [0.95, 0.42, 0.1]], 0.62);
    const band = mesh(new T.TorusGeometry(0.62, 0.11, 14, 40), material(0xffffff, { roughness: 0.9, clearcoat: 0 }));
    band.rotation.x = Math.PI / 2; band.scale.y = 0.8;
    cap.add(mesh(felt, material(BLUE, { roughness: 0.85, clearcoat: 0, side: T.DoubleSide })), band, mesh(new T.SphereGeometry(0.16, 20, 16), band.material, 0.98, 0.36, 0.1));
    return { blanket, cap, paper, phone, flash, lens, lock, bow, plane, cubes, pile, signs, stamp, tick, all: [blanket, cap, paper, phone, lens, lock, plane, pile, stamp, tick, ...cubes, ...signs] };
  }

  // What they do together. t: seconds since it began, b and l: wishes of the big and the little one, o: the things,
  // at(who, x, y, z): a point beside someone's body, in the scene. `lasts` ends it by itself; without it, it goes on.
  const wave = (p, i, t, y, x) => { p.hands[i].set((i ? 1 : -1) * (x + Math.sin(t * 9) * 0.2), y, 0.3); p.palms[i] = Math.sin(t * 9) * 0.4; };
  const ACTS = {
    // Come and talk: a wave, then one hand calls while the other points down to where one writes.
    invite: { lasts: 7, play({ t, b, l }) {
      const calls = smooth((t - 1.9) / 0.4) * (1 - smooth((t - 6.3) / 0.5)), beat = Math.sin(t * 7);
      for (const [p, y] of [[b, 2.75], [l, 1.9]]) {
        if (t < 2) { wave(p, 0, t, y, p === b ? 1.65 : 1.15); p.smile = 0.9; p.grin = t > 0.5 && t < 1.6 ? 1 : 0; p.lean = 0.05; continue; }
        p.hands[0].lerp(V(p === b ? -1.5 : -1.05, y * 0.62 + beat * 0.16, 0.85), calls); p.palms[0] = beat * 0.7 * calls;
        p.hands[1].lerp(V(p === b ? 0.75 : 0.5, 0.25 + Math.abs(beat) * 0.14, 1.15), calls);
        p.nod = 0.16 * calls; p.look = [0.05, -0.75 * calls]; p.smile = 0.9; p.lean = -0.04 * calls; p.wide = 0.15;
      }
    } },
    // A file is over the page: arms wide open, on tiptoe, the eyes on the file (they follow the pointer).
    catch: { play({ t, b, l }) {
      const open = smooth(t / 0.3), beat = Math.sin(t * 6);
      for (const [p, x, y] of [[b, 1.72, 3.05], [l, 1.5, 2.75]]) {
        p.hands[0].lerp(V(-x, y + beat * 0.14, 0.75), open); p.hands[1].lerp(V(x, y - beat * 0.14, 0.75), open);
        p.palms[0] = 0.35 * open; p.palms[1] = -0.35 * open; p.quick = 18; p.smile = 1; p.wide = 0.5; p.jump = Math.abs(beat) * 0.09 * open;
      }
    } },
    greet: { lasts: 7.5, play({ t, b, l }) {
      const other = t > 3.9;  // then with the other hand
      wave(b, other && t < 6 ? 1 : 0, t, other && t < 6 ? 3.0 : 2.75, 1.65); b.lean = other ? -0.05 : 0.05; b.smile = 0.9; b.grin = t > 2.2 && t < 3.2 ? 1 : 0;
      if (t > 0.35) { wave(l, 1, t + 0.3, 2.3, 1.75); if (t > 2.6 && t < 5) wave(l, 0, t, 2.3, 1.75); l.jump = bump((t - 0.35) % 0.7, 0.36) * 0.22; l.smile = 1; l.grin = t > 4.2 && t < 5.4 ? 1 : 0; }
    } },
    // The big one holds up a paper, the little one photographs it with the phone; then the next paper.
    scan: { play({ t, b, l, o, at }) {
      const turn = t % 2.6, away = smooth((turn - 1.75) / 0.35), next = smooth((turn - 2.15) / 0.4), shift = turn < 2.15 ? away * 1.7 : (1 - next) * 1.7;
      b.x = -1.0; b.turn = 0.35; l.x = 1.38; l.z = 1.0; l.turn = -0.75;
      const spot = at("big", 0.72, 1.42 - shift, 0.92);
      o.paper.visible = true; o.paper.position.copy(spot); o.paper.rotation.set(-0.12, 0.42, 0); o.paper.scale.setScalar(turn > 2 && turn < 2.2 ? 0.001 : 0.92);
      b.hands[0].set(0.0, 1.36 - shift * 0.6, 0.95); b.hands[1].set(1.42, 1.32 - shift * 0.6, 0.85); b.quick = 15; b.look = [0.55, -0.7]; b.smile = 0.35;
      const held = at("little", -0.55, 2.0, 1.15);
      o.phone.visible = true; o.phone.position.copy(held); o.phone.rotation.set(0.05, -0.55, 0.04); o.phone.scale.setScalar(0.72);
      l.world[0] = at("little", -0.95, 1.85, 1.1); l.world[1] = at("little", -0.12, 1.85, 1.2); l.look = [-0.6, 0.25]; l.wide = 0.5;
      const shot = bump(turn - 1.15, 0.3);
      o.flash.scale.setScalar(0.001 + shot * 3.4); o.flash.material.opacity = shot * 0.95;
      l.jump = bump(turn - 1.45, 0.3) * 0.18; if (turn > 1.4) l.smile = 1;
    } },
    // Both read the same list, line by line; the little one stretches to see.
    read: { play({ t, b, l, o, at }) {
      const line = (t * 0.9) % 1, row = Math.floor(t * 0.9) % 4;
      o.paper.visible = true; o.paper.position.copy(at("big", 0, 1.08, 1.0)); o.paper.rotation.set(-0.5, 0.08, Math.sin(t * 1.4) * 0.03); o.paper.scale.setScalar(1.12);
      b.turn = 0.08; b.hands[0].set(-0.82, 0.95, 1.05); b.hands[1].set(0.82, 0.95, 1.05); b.nod = 0.1; b.effort = 1;
      b.look = [mix(-0.7, 0.7, line), -0.6 - row * 0.1];
      l.x = 1.22; l.z = 0.85; l.turn = -0.7; l.look = [mix(-0.95, -0.4, line), 0.5]; l.wide = 0.35; l.jump = bump(t % 1.9 - 1.2, 0.34) * 0.3; l.feet = [0, 0];
      l.hands[0].set(-1.5, 1.5, 0.75);
    } },
    // Saved: a high five. The little one has to jump for it.
    five: { lasts: 2.3, play({ t, b, l, at }) {
      const ready = smooth(t / 0.35), hit = t > 0.62, meet = V(0.72, 2.28, 0.95);
      b.x = -0.85; l.x = 1.35; l.z = 0.55; b.turn = 0.28; l.turn = -0.45; b.look = [0.8, -0.3]; l.look = [-0.7, 0.8]; b.quick = l.quick = 20;
      b.lean = -0.06 * ready;
      if (t < 1.0) {
        const back = hit ? 0 : 0.5 * ready;
        b.world[1] = meet.clone().add(V(-back * 0.4, back, 0)); b.palms[1] = -0.2;
        l.world[0] = hit ? meet.clone().add(V(0.12, 0, 0.1)) : at("little", -1.3, 2.1, 0.5);
      } else { b.hands[1].set(1.45, 2.9 + Math.sin(t * 12) * 0.08, 0.3); b.hands[0].set(-1.45, 2.9 - Math.sin(t * 12) * 0.08, 0.3); l.hands[0].set(-1.5, 2.6, 0.3); l.hands[1].set(1.5, 2.6, 0.3); l.jump = bump((t - 1) % 0.42, 0.36) * 0.2; }
      if (t < 1.0) l.jump = bump(t - 0.4, 0.5) * 0.75;
      b.smile = l.smile = smooth((t - 0.5) / 0.2); b.grin = l.grin = t > 0.9 && t < 1.9 ? 1 : 0;
    } },
    // On its way: the little one runs around the big one.
    wait: { play({ t, b, l }) {
      const a = t * 2.5 + 0.35, step = Math.sin(t * 17);
      b.x = -0.25; l.x = -0.25 + Math.cos(a) * 1.75; l.z = 0.1 + Math.sin(a) * 1.45;
      l.turn = 0; l.spin = -a; l.nod = 0.16; l.jump = Math.abs(step) * 0.07; l.feet = [Math.max(0, step), Math.max(0, -step)];
      l.hands[0].set(-1.45, 1.1, step * 0.6); l.hands[1].set(1.45, 1.1, -step * 0.6); l.quick = 22; l.look = [0, 0]; l.smile = 0.6;
      b.look = [Math.cos(a) * 0.95, -0.55 - Math.sin(a) * 0.35]; b.feet = [0, bump(t % 0.7, 0.28) * 0.5]; b.lean = Math.cos(a) * -0.03;
      b.hands[0].set(-1.18, 0.95, 0.42); b.hands[1].set(1.18, 0.95, 0.42);
    } },
    // Weights: the big one is the scale; it comes level when the little one adds the missing piece.
    balance: { lasts: 4.4, play({ t, b, l, o, at }) {
      const throwAt = 1.3, k = clamp((t - throwAt) / 0.55), landed = t > throwAt + 0.55, after = t - throwAt - 0.55;
      const tip = landed ? 0.42 * Math.exp(-after * 3.2) * Math.cos(after * 9) : 0.42 * smooth(t / 0.5);
      b.x = -0.55; b.turn = 0; b.lean = tip * 0.22; b.quick = 16; b.look = [landed ? 0 : -0.7, landed ? 0.1 : -0.3]; b.worry = landed ? 0 : 0.7 * smooth(t / 0.5); b.smile = smooth((after - 0.4) / 0.4);
      const left = at("big", -1.5, 1.95 - tip, 0.5), right = at("big", 1.5, 1.95 + tip, 0.5);
      b.world = [left, right]; b.grip = [0, 0];
      const up = (p, n) => p.clone().add(V(0, 0.4 + n * 0.43, 0));
      [up(left, 0), up(left, 1), up(right, 0)].forEach((p, i) => { o.cubes[i].visible = true; o.cubes[i].scale.setScalar(1); o.cubes[i].position.copy(p); o.cubes[i].rotation.set(0, 0.2, 0); });
      l.x = 1.75; l.z = 0.9; l.turn = -0.4;
      const piece = o.cubes[3], hand = at("little", 0, 2.05, 1.1), to = up(right, 1);
      piece.visible = true;
      if (k <= 0) { piece.position.copy(hand); piece.rotation.set(0, 0.2, 0); l.world = [at("little", -0.52, 1.95, 1.05), at("little", 0.52, 1.95, 1.05)]; l.look = [-0.6, 0.9]; }
      else { piece.position.lerpVectors(hand, to, k); piece.position.y += Math.sin(k * Math.PI) * 0.7; piece.rotation.set(0, 0.2, (1 - k) * 3); l.hands[0].set(-1.3, 2.5, 0.5); l.hands[1].set(1.3, 2.5, 0.5); l.look = [-0.7, 0.9]; l.smile = smooth((after - 0.2) / 0.3); l.jump = after > 0.4 ? bump((after - 0.4) % 0.5, 0.4) * 0.2 : 0; }
      l.quick = 18;
    } },
    // A report leaves as a paper plane.
    send: { lasts: 2.9, play({ t, b, l, o, at }) {
      const go = 0.85, k = (t - go) / 1.25, hand = at("big", mix(-1.35, -1.9, smooth(t / 0.6)), mix(2.3, 2.75, smooth(t / 0.6)), 0.6);
      b.x = -0.7; b.quick = 18; b.turn = 0.35;
      o.plane.visible = k < 1;
      if (k <= 0) { b.world[0] = hand; o.plane.position.copy(hand).add(V(0.12, 0.2, 0.1)); o.plane.rotation.set(-0.15, 1.35, 0.1); b.look = [-0.6, 0.6]; b.effort = 1; }
      else {
        const e = clamp(k), x = mix(-2.2, 3.1, e), y = 3.0 + Math.sin(e * Math.PI * 1.15) * 0.75 + e * 0.9;
        o.plane.position.set(x, y, mix(0.7, 1.4, e)); o.plane.rotation.set(-Math.cos(e * Math.PI * 1.15) * 0.45, 1.4, Math.sin(e * 6) * 0.3); o.plane.scale.setScalar(1 - smooth((e - 0.8) / 0.2) * 0.98);
        b.hands[0].set(-0.35, 2.0, 1.0); if (k > 0.35) b.hands[0].set(-1.4, 1.1, 0.3);
        const eye = clamp((x + 0.7) / 1.4, -1, 1); b.look = [eye, 0.75]; l.look = [clamp((x - 1.4) / 1.2, -1, 1), 0.95]; b.smile = l.smile = smooth((k - 0.2) / 0.3);
        wave(l, 1, t, 2.3, 1.75); l.jump = bump(t % 0.6, 0.34) * 0.16;
      }
      if (k <= 0) { o.plane.scale.setScalar(1); l.look = [-0.8, 0.8]; l.wide = 0.6; }
    } },
    // A closed term: the lock goes on, and they guard it.
    lock: { play({ t, b, l, o, at }) {
      const shut = smooth((t - 0.9) / 0.14), pull = t > 2.2 ? bump((t - 2.2) % 5, 1.3) : 0;
      o.lock.visible = true; o.lock.position.copy(at("big", pull * 0.06 * Math.sin(t * 24), 1.28, 0.95)); o.lock.rotation.set(-0.08, 0, pull * Math.sin(t * 24) * 0.05); o.lock.scale.setScalar(1.18);
      o.bow.position.set(0, mix(0.68, 0.4, shut), 0); o.bow.rotation.y = (1 - shut) * 0.7;
      b.turn = 0; b.hands[0].set(-0.68, 1.18, 0.95); b.hands[1].set(0.68, 1.18, 0.95); b.look = t < 1.3 ? [0, -0.9] : pull ? [0.8, -0.7] : b.look; b.smile = t > 1.1 ? 0.5 : 0; b.effort = t < 1 ? 1 : 0; b.jump = bump(t - 0.95, 0.2) * 0.06;
      l.x = 1.3; l.z = 0.75; l.turn = -0.6; l.look = [-0.8, 0.35];
      if (pull) { l.world[0] = at("big", 0.5, 1.5, 1.15); l.lean = -0.12 * pull; l.effort = 1; l.quick = 16; }
    } },
    // Everything is done.
party: { lasts: 6.4, play({ t, b, l }) {
      const end = smooth((6.4 - t) / 0.4), s = Math.sin(t * 8), c = Math.cos(t * 8), laughing = t % 2.4 > 0.9;
      b.hands[0].set(-1.45 - s * 0.15, 2.9 + c * 0.3 * end, 0.3); b.hands[1].set(1.45 - s * 0.15, 2.9 - c * 0.3 * end, 0.3);
      b.lean = s * 0.09 * end; b.feet = [Math.max(0, s), Math.max(0, -s)]; b.smile = 1; b.look = [0.45, -0.15]; b.grin = laughing && end > 0.9 ? 1 : 0;
      l.jump = Math.abs(Math.sin(t * 5)) * 0.5 * end; l.spin = (smooth((t - 1.25) / 0.65) + smooth((t - 3.1) / 0.65) + smooth((t - 4.9) / 0.65)) * Math.PI * 2;
      l.hands[0].set(-1.4, 2.6 + s * 0.2, 0.3); l.hands[1].set(1.4, 2.6 - s * 0.2, 0.3); l.smile = 1; l.look = [-0.4, 0.4]; l.grin = laughing ? 0 : 1; b.quick = l.quick = 18;
    } },
    // One paper is in: the little one holds it, the big one stamps it.
    stamp: { lasts: 2.6, play({ t, b, l, o, at }) {
      const lift = smooth(t / 0.4), down = smooth((t - 0.6) / 0.12), back = smooth((t - 0.95) / 0.35), hit = t > 0.7, shake = hit ? Math.exp(-(t - 0.7) * 7) * Math.sin(t * 50) * 0.04 : 0;
      const spot = V(0.98, 1.2 + shake, 1.35);
      b.x = -0.95; b.turn = 0.22; l.x = 1.5; l.z = 0.55; l.turn = -0.35; b.quick = l.quick = 22;
      o.paper.visible = true; o.paper.position.copy(spot); o.paper.rotation.set(-0.1, 0, 0.03); o.paper.scale.setScalar(0.72);
      l.world = [spot.clone().add(V(-0.1, -0.6, 0.05)), spot.clone().add(V(0.48, -0.15, 0.05))];
      const high = V(0.75, 2.75, 1.35), press = spot.clone().add(V(0.02, 0.28, 0.32)), tool = V(0.6, 1.9, 1.2).lerp(high, lift).lerp(press, down).lerp(V(0.72, 2.45, 1.3), back);
      o.stamp.visible = t < 2.1; o.stamp.position.copy(tool); o.stamp.rotation.set(down * (1 - back) * 1.1, 0, 0);
      b.world[1] = tool.clone().add(V(0, 0.3 * (1 - down * (1 - back)), 0.12 + down * (1 - back) * 0.3));
      o.tick.visible = hit; o.tick.position.copy(spot).add(V(0, 0.2, 0.06)); o.tick.scale.setScalar(1 + Math.exp(-(t - 0.7) * 9) * 0.7);
      b.look = [0.7, hit ? -0.35 : 0.1]; l.look = [-0.6, hit ? -0.1 : 0.7]; l.wide = hit ? 0 : 0.7; b.effort = hit ? 0 : 1; b.smile = l.smile = hit ? 1 : 0; b.grin = l.grin = t > 1.2 && t < 2.2 ? 1 : 0;
      if (t > 1.15) { b.hands[0].set(-1.4, 2.1, 0.6); b.signs[0] = "up"; }
    } },
    // A whole list arrives at once: the little one brings the pile, swaying, and hands it over.
    stack: { lasts: 4.4, play({ t, b, l, o, at }) {
      const come = smooth(t / 1.5), give = smooth((t - 1.75) / 0.45), step = Math.sin(t * 15) * (t < 1.5 ? 1 : 0), sway = Math.sin(t * 7) * 0.09 * (1 - give);
      b.x = -0.85; b.turn = 0.12; l.x = mix(3.4, 1.35, come); l.z = 0.7; l.turn = -0.75; l.feet = [Math.max(0, step), Math.max(0, -step)]; l.jump = Math.abs(step) * 0.05; l.lean = -sway; l.quick = b.quick = 24;
      const mine = at("little", 0, 1.35, 1.5), yours = at("big", 0, 0.95, 0.95), place = mine.clone().lerp(yours, give);
      place.y += Math.sin(give * Math.PI) * 0.5;
      o.pile.visible = true; o.pile.position.copy(place); o.pile.rotation.set(0.05, mix(-0.75, 0.1, give), sway); o.pile.scale.setScalar(mix(0.62, 1.05, give));
      o.pile.children.forEach((sheet, i) => { sheet.position.x = Math.sin(t * 7 - i * 0.4) * 0.03 * i * (1 - give); });
      if (give < 0.5) { l.world = [at("little", -0.62, 1.25, 1.35), at("little", 0.62, 1.25, 1.35)]; l.effort = 1; l.look = [0, 0.6]; } else { l.hands[0].set(-1.4, 2.4, 0.3); l.hands[1].set(1.4, 2.4, 0.3); l.smile = 1; l.grin = 1; l.jump = bump((t - 2) % 0.5, 0.38) * 0.2; }
      if (t > 1.3) { b.hands[0].set(-0.72, 0.85, 1.0); b.hands[1].set(0.72, 0.85, 1.0); }
      const heavy = bump(t - 2.15, 0.5); b.crouch = heavy * 0.35; b.look = t < 1.9 ? [0.85, -0.6] : [0, -0.8]; b.wide = heavy; b.smile = smooth((t - 2.7) / 0.3);
    } },
    // The signs from their keys float around them.
    signs: { lasts: 9, play({ t, b, l, o, at }) {
      const on = smooth(t / 0.4), night = document.documentElement.classList.contains("dark");
      o.signs.forEach((sign, i) => {
        const a = t * 1.5 + (i / o.signs.length) * Math.PI * 2, grown = smooth((t - i * 0.09) / 0.35), front = Math.sin(a);
        sign.visible = grown > 0.01; sign.material.color.set(night ? 0xdbe6ff : i === 4 ? 0xc21f32 : 0x1d4ed8); sign.position.set(0.3 + Math.cos(a) * 2.5, 4.75 + Math.sin(a * 2) * 0.1 - front * 0.2, front * 1.1); sign.rotation.z = Math.sin(t * 2 + i) * 0.16; sign.scale.setScalar(Math.max(0.001, grown * (0.86 + front * 0.2)));
      });
      const a = t * 1.5; b.look = [Math.cos(a), 0.55]; l.look = [Math.cos(a + 0.6), 0.8]; b.lean = Math.cos(a) * 0.05; l.lean = Math.cos(a) * 0.08; b.wide = l.wide = 0.35 * on; b.smile = l.smile = 0.4;
      b.hands[1].set(0.98, 2.6, 0.7); b.palms[1] = 0.5;
    } },
    // They have it.
    found: { lasts: 1.5, play({ t, b, l }) {
      b.jump = bump(t, 0.4) * 0.26; l.jump = bump(t - 0.12, 0.42) * 0.36; b.smile = l.smile = 1; l.grin = 1; b.wide = 0.5; b.quick = l.quick = 20;
      if (t < 1.15) { b.hands[1].set(1.2, 3.55, 0.4); b.signs[1] = "point"; }
    } },
    // The score is still below: a hug.
    hug: { lasts: 4.6, play({ t, b, l, at }) {
      const near = smooth(t / 0.7), let_go = smooth((t - 3.8) / 0.5), k = near * (1 - let_go), rock = Math.sin(t * 2.2) * 0.04 * k;
      l.x = mix(1.42, 0.68, k); l.z = mix(0.5, 0.62, k); l.turn = -0.95 * k; l.lean = 0.1 * k + rock; b.lean = -0.09 * k + rock; b.turn = 0.3 * k; b.nod = 0.05 * k;
      b.look = [0.7, -0.75]; l.look = [-0.4, 0.8];
      if (k > 0.3) { b.world[1] = at("little", 0.75, 1.9, -0.3); l.world[0] = at("big", 0.3, 1.0, 0.5); l.world[1] = at("big", 1.0, 1.45, 0.42); }
      b.close = l.close = t > 1.1 && t < 3.6 ? 1 : 0; b.smile = l.smile = smooth((t - 3.5) / 0.3); b.worry = 0.35 * (1 - near);
    } },
    // Nobody has done anything for a while: the little one plays.
    juggle: { lasts: 7, play({ t, b, l, o, at }) {
      const end = t > 6.2;
      l.x = 1.5; l.z = 0.7; l.turn = 0; l.quick = 26; l.smile = 0.6; let high = null;
      [0, 1, 2].forEach((i) => {
        const cube = o.cubes[i], turn = t * 1.15 + i / 3, k = turn % 1, way = Math.floor(turn) % 2 ? -1 : 1, x = mix(-0.85, 0.85, k) * way, y = 1.4 + Math.sin(k * Math.PI) * 3.1;
        cube.visible = !end; cube.scale.setScalar(0.5); cube.position.copy(at("little", x, y, 1.0)); cube.rotation.set(t * 3 + i, t * 2, 0);
        if (!high || y > high[1]) high = [x, y];
      });
      if (!end) { l.hands[0].set(-0.9, 1.25 + bump((t * 2.3) % 1, 0.5) * 0.3, 0.95); l.hands[1].set(0.9, 1.25 + bump((t * 2.3 + 0.5) % 1, 0.5) * 0.3, 0.95); l.look = [high[0] * 0.6, 0.9]; b.look = [0.8, mix(-0.9, 0.1, (high[1] - 1.4) / 3.1)]; b.wide = 0.3; }
      else { l.grin = 1; l.hands[0].set(-1.5, 2.3, 0.3); l.hands[1].set(1.5, 2.3, 0.3); const clap = Math.abs(Math.sin(t * 12)) * 0.35; b.hands[0].set(-0.15 - clap, 1.7, 0.85); b.hands[1].set(0.15 + clap, 1.7, 0.85); b.quick = 26; b.smile = 1; b.look = [0.8, -0.6]; }
    } },
    // Not found: one looks far, the other looks close.
    lost: { play({ t, b, l, o, at }) {
      const far = Math.sin(t * 0.9), near = Math.sin(t * 0.7 + 2);
      b.turn = far * 0.5; b.look = [far * 0.95, 0.1]; b.hands[0].set(-0.62, 3.72, 0.55); b.palms[0] = 1.2; b.worry = 0.45; b.wide = 0.2; b.lean = far * -0.04;
      l.x = 1.4 + near * 0.12; l.z = 0.8; l.turn = near * 0.5 - 0.15; l.nod = 0.12; l.look = [near * 0.6, -0.5]; l.lens = 1; l.feet = [Math.max(0, Math.cos(t * 5)) * 0.4, Math.max(0, -Math.cos(t * 5)) * 0.4];
      o.lens.visible = true; o.lens.position.copy(at("little", 0.56, 2.56, 0.98)); o.lens.rotation.set(0, l.turn, 0); o.lens.scale.setScalar(0.9);
      l.world[1] = at("little", 1.02, 1.92, 1.0); l.quick = 24;
    } },
  };

  // Signing in: what they say on their screens comes from the page (data-words), so that it can be translated.
  const word = (text, tone = "plain") => ({
    text, tone, key: "word",
    draw(pen, W, H) {
      const lines = text.length > 8 && text.includes(" ") ? [text.slice(0, text.lastIndexOf(" ")), text.slice(text.lastIndexOf(" ") + 1)] : [text];
      const size = Math.min(lines.length > 1 ? 122 : 170, ...lines.map((line) => { pen.font = `700 100px ${FONT}`; return (100 * (W - 56)) / pen.measureText(line).width; }));
      pen.fillStyle = TONES[tone]; pen.textAlign = "center"; pen.textBaseline = "middle"; pen.font = `700 ${size}px ${FONT}`;
      lines.forEach((line, i) => pen.fillText(line, W / 2, H / 2 + 8 + (i - (lines.length - 1) / 2) * size * 0.98));
    },
  });
  // A curtain before a screen; closed, its two halves read as one word.
  function curtain(width, height, text) {
    const W = width + 0.24, H = height + 0.3, group = new T.Group(), { texture, pen } = painted(1024, Math.round((1024 * H) / W));
    const { width: w, height: h } = pen.canvas;
    pen.fillStyle = "#1d4ed8"; pen.fillRect(0, 0, w, h); pen.fillStyle = "#ffffff"; pen.textAlign = "center"; pen.textBaseline = "middle"; pen.font = `700 100px ${FONT}`;
    pen.font = `700 ${Math.min(h * 0.5, (100 * w * 0.8) / pen.measureText(text).width)}px ${FONT}`; pen.fillText(text, w / 2, h * 0.54);
    const rod = mesh(new T.CapsuleGeometry(0.04, W + 0.1, 8, 16), material(0xc3cbdb, { metalness: 0.7, roughness: 0.3 }), 0, H / 2, 0.05); rod.rotation.z = Math.PI / 2;
    const halves = [-1, 1].map((s) => {
      const g = new T.PlaneGeometry(W / 2, H, 60, 1), at = g.attributes.position, uv = g.attributes.uv;
      for (let i = 0; i < at.count; i++) { const u = uv.getX(i); at.setZ(i, Math.sin(u * Math.PI * 10) * 0.035); at.setX(i, (s < 0 ? u : u - 1) * W / 2); uv.setX(i, s < 0 ? u / 2 : 0.5 + u / 2); }
      g.computeVertexNormals();
      const cloth = mesh(g, material(0xffffff, { map: texture, roughness: 0.9, clearcoat: 0, side: T.DoubleSide })), side = new T.Group();
      side.position.x = s * W / 2; side.add(cloth); group.add(side); return side;
    });
    group.add(rod); group.visible = false;
    group.close = (k) => halves.forEach((side) => { side.scale.x = mix(0.12, 1, k); });
    return group;
  }
  function teaGlass() {
    const g = new T.Group(), wall = [[0.13, 0], [0.19, 0.06], [0.2, 0.16], [0.15, 0.3], [0.16, 0.42], [0.22, 0.56]].map((p) => new T.Vector2(...p)), tea = [[0, 0.02], [0.12, 0.02], [0.17, 0.07], [0.18, 0.16], [0.135, 0.3], [0.15, 0.42], [0.17, 0.47], [0, 0.47]].map((p) => new T.Vector2(...p));
    const glass = mesh(new T.LatheGeometry(wall, 40), material(0xffffff, { transparent: true, opacity: 0.14, roughness: 0.05, side: T.DoubleSide })); glass.castShadow = false;
    g.add(mesh(new T.CylinderGeometry(0.4, 0.26, 0.06, 40), material(WHITE), 0, -0.04, 0), mesh(new T.TorusGeometry(0.36, 0.018, 10, 48).rotateX(Math.PI / 2), material(0xc21f32), 0, -0.005, 0), mesh(new T.LatheGeometry(tea, 40), material(0x6a0a14, { roughness: 0.2, clearcoat: 0 })), glass);
    const steam = [0, 1, 2].map((i) => { const m = new T.Mesh(new T.SphereGeometry(0.07, 14, 10), new T.MeshBasicMaterial({ color: 0x9db8ff, transparent: true, opacity: 0 })); g.add(m); m.n = i; return m; });
    g.steam = (t) => steam.forEach((m) => { const k = (t * 0.45 + m.n / 3) % 1; m.position.set(Math.sin(t * 2 + m.n * 2) * 0.06, 0.6 + k * 0.65, 0); m.scale.setScalar(0.6 + k * 1.1); m.material.opacity = Math.sin(k * Math.PI) * 0.5; });
    return g;
  }
  // t: seconds, b and l: wishes, w: the words, say(big, little, tone).
  const SIGNIN = {
    // A wrong password: it was not me.
    blame: { lasts: 5, play({ t, b, l, w, say }) {
      say(w.wrong, t > 0.9 ? w.not_me : "", "low"); const shake = t < 0.6 ? Math.sin(t * 42) * 0.14 * (1 - t / 0.6) : 0;
      b.x = -1.0; l.x = 1.6; l.z = 0.7; b.lean = shake * 0.5; b.worry = l.worry = 0.6; b.quick = l.quick = 18; const turn = t > 4;
      if (t > 0.7) { const jab = Math.max(0, Math.sin(t * 9)) * 0.14; b.turn = 0.25; l.turn = -0.3; b.look = turn ? [-0.4, 0] : [0.95, -0.7]; b.hands[1].set(1.5 + jab, 1.75, 0.75); b.signs[1] = "point"; b.aim = [null, V(1, -0.25, 0.15)]; }
      if (t > 1.2) { const jab = Math.max(0, Math.sin(t * 9 + 2)) * 0.18; l.look = turn ? [-0.4, 0.3] : [-0.9, 0.9]; l.hands[0].set(-1.65 - jab, 1.9, 0.75); l.signs[0] = "point"; l.aim = [V(-1, 0.45, 0.15), null]; l.jump = bump((t - 1.2) % 0.8, 0.34) * 0.16; }
    } },
    // Wrong again and again: a glass of tea helps.
    tea: { lasts: 7, play({ t, b, l, o, w, say, at }) {
      const come = smooth(t / 0.9), offer = smooth((t - 0.9) / 0.5), step = Math.sin(t * 15) * (t < 0.9 ? 1 : 0);
      say(w.wrong, t > 0.9 ? w.tea : "", "low", "plain"); b.x = -0.95; b.turn = 0.2; b.look = [0.8, -0.7]; b.smile = 0.6 * offer; b.worry = 1 - offer; b.nod = 0.08 * offer;
      l.x = mix(2.4, 1.45, come); l.z = mix(0.5, 1.15, come); l.turn = -0.3; l.feet = [Math.max(0, step), Math.max(0, -step)]; l.quick = 22; l.smile = 1; l.look = [-0.4, 0.3]; l.lean = Math.sin(t * 2) * 0.03;
      const spot = at("little", 0, 0.5 + offer * 0.1, 1.1 + offer * 0.35); o.tea.visible = true; o.tea.position.copy(spot); o.tea.scale.setScalar(0.78); o.tea.steam(t);
      l.world = [spot.clone().add(V(-0.3, -0.06, 0.05)), spot.clone().add(V(0.3, -0.06, 0.05))]; l.grip = [0.3, 0.3];
    } },
    // The right password: the hat comes off.
    welcome: { lasts: 12, play({ t, b, l, w, say, big }) {
      const off = smooth((t - 0.15) / 0.4), bow = smooth((t - 0.45) / 0.35) * (1 - smooth((t - 1.5) / 0.4)), hand = V(mix(1.0, 1.75, off), mix(3.75, 2.35, off) + Math.sin(off * Math.PI) * 0.7, mix(0.3, 0.9, off));
      say(w.welcome, w.welcome, "good"); b.quick = 30; b.turn = 0; b.hands[1].copy(hand); b.nod = 0.3 * bow; b.look = [-0.2, 0]; b.smile = l.smile = 1; b.grin = bow > 0.6 ? 1 : 0;
      if (big.hat) { b.grip = [0.6, 0.8]; const { piece } = big.hat; piece.position.lerp(hand.clone().add(V(0.35, -0.1, 0.1)), off); piece.rotation.z -= off * 0.9; } else { b.hands[1].lerp(V(0.2, 1.9, 0.9), off); }
      b.hands[0].lerp(V(-0.15, 1.75, 0.9), bow); l.jump = bump(t % 0.6, 0.38) * 0.22; wave(l, 1, t, 2.3, 1.75); l.look = [-0.5, 0.3]; l.grin = 1;
    } },
    // Somebody has signed out: they wave, the big one with its hat.
    bye: { lasts: 6, play({ t, b, l, w, say, big }) {
      const off = smooth((t - 0.2) / 0.4) * (1 - smooth((t - 4.6) / 0.5)), swing = Math.sin(t * 6) * 0.28 * off, hand = V(mix(1.0, 1.55, off) + swing, mix(3.75, 4.2, off), mix(0.3, 0.6, off));
      say(w.bye, w.bye); b.quick = 26; b.turn = 0; b.smile = l.smile = 1; b.look = l.look = [-0.3, 0.1]; b.grin = t > 1.4 && t < 3 ? 1 : 0; l.grin = t > 2 && t < 4 ? 1 : 0; b.lean = swing * 0.12;
      if (big.hat) { b.hands[1].copy(hand); b.grip = [0.6, 0.8]; const { piece } = big.hat; piece.position.lerp(hand.clone().add(V(0.1, 0.25, 0.1)), off); piece.rotation.z -= off * (0.5 + swing); } else wave(b, 1, t, 2.75, 1.65);
      wave(l, 0, t + 0.2, 2.3, 1.75); wave(l, 1, t, 2.3, 1.75); l.jump = bump(t % 0.8, 0.36) * 0.2;
    } },
    // Nothing typed for a while.
    forgot: { lasts: 4.4, play({ t, b, l, w, say }) {
      say(w.forgot, t > 1 ? "?" : ""); const up = hold(t - 1, 0.25, 0.75, 0.25) + hold(t - 2.6, 0.25, 0.75, 0.25);
      b.look = t > 0.9 ? [0.85, -0.7] : [-0.7, 0]; b.turn = t > 0.9 ? 0.25 : -0.2; b.hands[0].set(-1.2, 3.55, 0.45); b.worry = 0.4; b.lean = -0.04;
      l.look = [-0.6, 0.5]; l.quick = 20; l.tall = 0.05 * up; l.lean = 0.08 * up; l.worry = up; l.hands[0].set(-1.35 - up * 0.3, 0.9 + up * 0.95, 0.7); l.hands[1].set(1.35 + up * 0.3, 0.9 + up * 0.95, 0.7); l.aim = up > 0.2 ? [V(-1, 0.25, 0.5), V(1, 0.25, 0.5)] : null; l.fan = [up, up];
    } },
  };
  // While a password is typed, one of these; each time another. All of them keep their eyes shut, or nearly.
  const GAGS = {
    // The little one lifts its hat a little; the big one pushes it down again, without looking.
    peek({ t, b, l, w, say, at, lift }) {
      const k = t % 6.5, up = smooth((k - 1.8) / 0.4) * (1 - smooth((k - 3.55) / 0.12)), reach = hold(k - 2.75, 0.45, 0.75, 0.4);
      say(w.not_looking, w.me_neither); lift(up * 0.75);
      if (up > 0.3) { l.close = 0; l.look = [-0.9, 0.1]; l.lean = 0.05; }
      if (reach > 0.02) { const top = at("little", 0, mix(4.5, 3.75, smooth((k - 3.4) / 0.2)), 0.35); b.world[1] = b.world[1] || at("big", 1.3, 3.2, 0.4).lerp(top, reach); b.grip = [0.8, 0.1]; b.fan = [0, 0.5]; b.lean = -0.05 * reach; b.aim = [null, V(0.6, -0.6, 0.4)]; b.quick = 20; }
      l.crouch = 0.35 * bump(k - 3.5, 0.5);
    },
    // "Third letter?" The big one turns to it. "Just kidding."
    ask({ t, b, l, w, say }) {
      const k = t % 8, asks = k > 1.8 && k < 4.4, joke = k >= 4.4 && k < 6.4, stare = smooth((k - 2.7) / 0.35) * (1 - smooth((k - 5) / 0.4));
      say(w.saw_nothing, asks ? w.third : joke ? w.joke : w.me_neither); b.turn = 0.75 * stare; b.lean = -0.09 * stare; b.jump = bump(k - 2.7, 0.3) * 0.08;
      if (asks) { l.turn = -0.45; l.lean = 0.1; }
      if (joke) { l.jump = bump((k - 4.4) % 0.45, 0.34) * 0.2; l.grin = l.smile = 1; l.lean = Math.sin(k * 20) * 0.05; }
    },
    // They draw the curtains. The little one opens its own for a moment.
    curtain({ t, b, l, w, say, big, little }) {
      say(w.secret, w.top_secret);
      for (const [p, who, late] of [[b, big, 0.9], [l, little, 1.15]]) {
        const shut = smooth((t - late) / 0.7), gap = who === little ? bump((t - 3.6) % 5, 0.7) * 0.4 * (t > 3.6 ? 1 : 0) : 0, { x, y, z } = who.screen.position;
        who.curtain.visible = t > late - 0.35; who.curtain.close(shut * (1 - gap));
        if (t > late - 0.4 && t < late + 0.95) { p.hands = [-1, 1].map((s) => V(x + s * mix(1.05, 0.2, shut), y, z + 0.45)); p.grip = [0.9, 0.9]; p.quick = 26; }
      }
    },
  };

  // Nobody is here: they fall asleep. The first second is the drowsy one.
  const breathe = (t) => Math.sin(t * 1.7);
  const sit = (p, k, t, much = 0.72) => { p.crouch = k * much; p.nod = k * (0.05 + breathe(t) * 0.02); p.close = k > 0.6 ? 1 : 0.45; };
  // A blanket for two and a nightcap; the toes stay out.
  // On the screens while they sleep: letters z rise, grow and fade.
  const snore = (t) => ({
    key: `z${Math.floor(t * 20)}`,
    draw(pen, W, H) {
      pen.fillStyle = TONES.plain; pen.textAlign = "center"; pen.textBaseline = "middle";
      for (let i = 0; i < 3; i++) {
        const k = (t / 3.6 + i / 3) % 1;
        pen.globalAlpha = Math.sin(k * Math.PI); pen.font = `700 ${60 + k * 110}px ${FONT}`;
        pen.fillText("z", W * (0.2 + k * 0.62), H * (0.76 - k * 0.42));
      }
      pen.globalAlpha = 1;
    },
  });
  function sleep({ t, b, l, o, at }) {
    const k = smooth(t / 1.1), pull = smooth((t - 0.8) / 1.0), air = breathe(t) * 0.02;
    sit(b, k, t); sit(l, k, t + 0.8, 0.7); b.close = t > 2.3 ? 1 : 0.4; l.close = t > 1.9 && !(t > 4.4 && t < 5.3) ? 1 : 0; l.look = [-0.8, 0.8];
    b.x = -0.85; b.turn = 0.04; l.x = 1.35; l.z = 0.3; l.turn = -0.1; l.lean = 0.12 * pull; b.lean = -0.04 * pull;
    o.blanket.visible = t > 0.7; o.blanket.position.set(0, mix(-1.7, 0, pull) + air, 0); o.blanket.scale.set(1, 1 + air, 1 + air);
    b.world = [V(-1.55, 1.68 + air, 1.0), V(-0.25, 1.68 + air, 1.05)]; l.world = [V(1.02, 0.88 + air, 1.05), V(1.75, 0.82 + air, 0.98)]; b.grip = l.grip = [0.95, 0.95];
    if (pull < 0.5) { b.world = [null, null]; l.world = [null, null]; }
    const on = smooth((t - 0.3) / 0.4); o.cap.visible = on > 0; o.cap.scale.setScalar(Math.max(0.001, on)); o.cap.position.copy(at("big", 0, 3.88 + (1 - on) * 0.6, -0.26)); o.cap.rotation.set(0, 0, b.lean - 0.05 + air);
  }
  // Someone types a password: both pull their hats down over their eyes. Without a hat, large hands do it.
  function cover({ t, b, l, big, little }) {
    for (const [p, who, late] of [[b, big, 0], [l, little, 0.1]]) {
      const { r, x, y, z } = who.eye, now = t - late, down = smooth((now - 0.25) / 0.35);
      p.turn = 0; p.smile = 0.3; p.lean = Math.sin(t * 1.5 + late * 9) * 0.035; p.close = now > 0.2 ? 1 : 0;
      if (now < 0) continue;
      p.quick = 16;
      for (const i of [0, 1]) {
        const s = i ? 1 : -1;
        if (who.hat) p.hands[i].set(s * (x + r * 1.35), mix(y + r * 1.4, y - r * 0.3, down), 0.35);
        else { p.hands[i].set(s * x * 1.12, y - r * 0.45, z + r * 1.35); p.palms[i] = -s * 0.62; }
      }
      if (who.hat) p.grip = [0.8, 0.8];
      else { p.back = [1, 1]; p.grip = [0, 0]; p.fan = [0.1, 0.1]; p.hand = who === big ? 1.6 : 2.1; }
    }
  }
  // Capital letters are loud: hands over the ears.
  function deaf({ t, b, l, big, little }) {
    for (const [p, who] of [[b, big], [l, little]]) {
      const { r, x, y } = who.eye, far = x + r * 1.7, ring = Math.sin(t * 30) * 0.02 * Math.max(0, 1 - t);
      p.hands[0].set(-far, y - r * 0.2, 0.3); p.hands[1].set(far, y - r * 0.2, 0.3); p.aim = [V(0.25, 1, 0), V(-0.25, 1, 0)]; p.grip = [0.1, 0.1]; p.fan = [0, 0]; p.back = [0, 0]; p.quick = 22; p.turn = 0; p.close = 1; p.lean = ring + Math.sin(t * 2.4) * 0.03; p.crouch = 0.15;
    }
  }
  function pullHat({ hat: { piece, y, z, size }, eye, face }, k) {
    face.scale.y = mix(1, 0.66, k); face.brows(k < 0.4 && !piece.brim);
    piece.position.set(0, mix(y, eye.y - eye.r * (piece.brim ? 1.12 : 0.8), k), mix(z, eye.z + eye.r * 0.16, k));
    piece.scale.setScalar(size * mix(1, 1.46, k));
  }

  // Built in small steps, so that the page can answer in between.
  const pause = () => new Promise((done) => setTimeout(done));
  async function start(canvas) {
    const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true });
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = T.PCFShadowMap;
    renderer.toneMapping = T.NeutralToneMapping;
    renderer.toneMappingExposure = 1.05;
    // Drawn by the processor, as in a virtual machine: start light.
    const gl = renderer.getContext(), maker = gl.getExtension("WEBGL_debug_renderer_info");
    let light = plain = /swiftshader|llvmpipe|software|basic render/i.test(maker ? gl.getParameter(maker.UNMASKED_RENDERER_WEBGL) : "");
    const scene = new T.Scene();
    if (plain) scene.add(new T.HemisphereLight(0xffffff, 0xc9cfdf, 2.2));
    else scene.environment = new T.PMREMGenerator(renderer).fromScene(new T.RoomEnvironment(), 0.03).texture;
    scene.environmentIntensity = 0.7;
    const sun = new T.DirectionalLight(0xffffff, 2.1);
    sun.position.set(-4, 9, 8);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024, 1024);
    sun.shadow.radius = 5;
    sun.shadow.normalBias = 0.02;
    await pause();
    Object.assign(sun.shadow.camera, { left: -4.5, right: 4.5, top: 6, bottom: -3.5, far: 26 });
    const floor = new T.Mesh(new T.PlaneGeometry(40, 40), new T.ShadowMaterial({ opacity: 0.12 }));
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    scene.add(sun, floor);

    const brows = canvas.dataset.brows || "arc";
    const big = friend(SIZES.big, brows);
    await pause();
    const little = friend(SIZES.little, brows), one = mind(), two = mind();
    await pause();
    // For a few weeks a year newyear.js dresses them and brings its own acts; not where a processor draws them.
    const wanted = canvas.dataset.dress, season = plain || wanted === "none" ? null : window.calculatorSeason?.({ T, V, FONT, INK, BLUE, mesh, material, physical, painted, droop, clamp, mix, smooth, bump, hold, wave }, Boolean(wanted));
    const o = things(scene, season), words = JSON.parse(canvas.dataset.words || "null"), acts = { ...ACTS, ...season?.ACTS, ...(words && SIGNIN) }, sway = season?.dress(big, little);
    await pause();
    if (season) { const { more, ...extra } = season.things(scene); Object.assign(o, extra); o.all.push(...more); await pause(); }
    if (words) {
      o.tea = teaGlass(); o.all.push(o.tea); scene.add(o.tea);
      for (const [who, { screen: [sw, sh] }, text] of [[big, SIZES.big, words.secret], [little, SIZES.little, words.top_secret]]) { who.curtain = curtain(sw, sh, text); who.curtain.position.copy(who.screen.position).add(V(0, 0, 0.14)); who.top.add(who.curtain); o.all.push(who.curtain); }
      await pause();
    }
    const idleActs = season ? Object.keys(season.ACTS) : ["juggle"];
    little.root.scale.setScalar(SMALL);
    // data-solo="big" or "little": one of them alone, in the middle and as large as the other.
    const solo = canvas.dataset.solo;
    if (solo) {
      const left = new T.Group(), right = new T.Group();
      left.add(big.root); right.add(little.root); scene.add(left, right);
      left.position.x = 0.72; right.scale.setScalar(1.8); right.position.set(-1.42 * 1.8, 0, -0.9);
      left.visible = solo === "big"; right.visible = solo === "little";
    } else scene.add(big.root, little.root);
    const camera = new T.PerspectiveCamera(24, 1, 0.1, 100);
    const at = (who, x, y, z) => { const f = who === "big" ? big : little; return f.root.localToWorld(V(x, y, z).applyEuler(f.top.rotation).add(f.top.position)); };
    const pointer = [0, 0];
    let mood = "", moodFor = 0, gag = "", lifted = 0, turned = 0, said = null, act = "", acted = 0, gain = "";
    if (light) renderer.shadowMap.enabled = floor.visible = false;
    let poster = null, played = false, slow = 0, still = calm, clock = 0, idle = 0, nap = false, napped = 0, woke = 9, pulled = 0, counted = "", dive = -1, visible = false, frame = 0, queue = [], after = "", quiet = 0, span = 2.7, last = 0, distance = 12;

    function place() {
      const k = dive < 0 ? 0 : clamp(dive) ** 2;
      camera.position.set(mix(0, -0.6, k), (season ? 2.68 : 2.3) + 0.75 * (1 - k), distance + (1.6 - distance) * k);
      camera.lookAt(mix(0, -0.6, k), season ? 2.68 : 2.3, 0);
      canvas.style.opacity = 1 - clamp((dive - 0.5) / 0.5);
    }
    // Everyday life: typing, joy, looking away, being tickled, falling asleep.
    function living(b, l) {
      b.hands[1].set(1.36, 0.8, 0.24);  // beside the little one, not over its eyes
      const typing = one.typing;
      if (typing) {
        const n = clamp(Math.floor(one.job.at / KEY_EVERY), 0, one.job.keys.length - 1), key = big.pad.keys[one.job.keys[n]], p = one.job.at / KEY_EVERY - n;
        b.signs[1] = "point"; b.tap = true;
        if (key) b.hands[1].set(key.position.x + 0.05, 1.13 + key.position.y, 0.42 + 0.2 * Math.abs(Math.cos(clamp(p) * Math.PI)));
        b.hands[0].set(-1.2, 0.85, 0.36); b.quick = 26; b.effort = 1; b.look = [0, -0.9]; l.look = [-0.85, 0.75];
      }
      if (two.typing) {
        const n = clamp(Math.floor(two.job.at / KEY_EVERY), 0, two.job.keys.length - 1), key = little.pad.keys[two.job.keys[n]];
        l.signs[1] = "point"; l.tap = true;
        if (key) l.hands[1].set(key.position.x + 0.05, 0.83 + key.position.y, 0.62);
        l.quick = 24; l.effort = 1; l.look = [0, -0.9]; b.look = [0.85, -0.85]; b.turn = 0.12; b.smile = 0.5;
      }
      for (const [who, p, f] of [[one, b, big], [two, l, little]]) {
        const s = Math.sin(who.hopped * 10);
        p.jump += who.jump * (f === big ? 0.5 : 0.42);
        if (who.joy > 0.05) {
          const y = f.height - 0.15;
          p.hands[0].set(-f.half - 0.35, y + s * 0.18, 0.3); p.hands[1].set(f.half + 0.35, y - s * 0.18, 0.3); p.quick = 16;
          if (who.jump < 0.02) { p.lean = s * 0.08 * who.joy; p.feet = [Math.max(0, s) * who.joy, Math.max(0, -s) * who.joy]; }
          p.smile = who.joy; p.grin = who.jump < 0.02 && who.joy > 0.9 ? 1 : 0;
        }
        const down = hold(who.saddened, 0.2, 2.2, 0.6);
        if (down > 0.05) { p.worry = down; p.hands[0].set(-f.half * 0.75, f.height - 0.05, 0.5); p.hands[1].set(f.half * 0.75, f.height - 0.05, 0.5); }
        if (who.tickled < 1) { const laugh = Math.sin(who.tickled * 30) * (1 - who.tickled); p.lean = laugh * 0.07; p.smile = 1; p.grin = 1; p.quick = 18; p.hands[0].set(-0.6, 1.2 + laugh * 0.08, 0.62); p.hands[1].set(0.6, 1.2 - laugh * 0.08, 0.62); }
      }
      const t = Math.max(0, moodFor);
      if (mood === "away") { cover({ t, b, l, big, little }); if (words) GAGS[gag]?.({ t, b, l, w: words, say, at, big, little, lift: (k) => { lifted = k; } }); }
      if (mood === "caps") { deaf({ t, b, l, big, little }); say(words.loud, words.loud, "low"); }
      if (mood === "back") {  // what they type is on show: they turn around
        say(words.oh_no, words.run); const fright = 1 - smooth((t - 0.75) / 0.2);
        for (const [p, f] of [[b, big], [l, little]]) { p.wide = fright; p.quick = 22; p.jump = bump(t, 0.4) * 0.25 + bump(t - 0.7, 0.45) * 0.2; if (fright > 0.1) { p.hands[0].set(-f.half - 0.25, f.height, 0.35); p.hands[1].set(f.half + 0.25, f.height, 0.35); } else { p.lean = Math.sin(t * 2.2) * 0.04; p.close = 1; } }
      }
      if (woke < 5 && !typing && !mood) { waken(b, big, woke); waken(l, little, woke - 0.7); }  // yawning is catching
    }
    // Waking up: a heavy blink, a long yawn with a stretch, an eye rubbed, and there it is.
    function waken(p, { half, height }, t) {
      const up = hold(t - 0.6, 0.7, 1.1, 0.5), yawn = hold(t - 0.75, 0.6, 0.85, 0.45), rub = hold(t - 2.95, 0.2, 0.65, 0.2), eye = half * 0.37;
      if (t > 4.1) { p.wide = 1 - smooth((t - 4.4) / 0.4); p.smile = 1 - smooth((t - 4.7) / 0.3); p.jump = bump(t - 4.1, 0.35) * 0.16; return; }
      p.close = t < 0.25 ? 1 : t < 0.7 ? 0.62 : yawn > 0.1 || rub > 0.3 ? 1 : 0.5;
      p.crouch = 0.45 * (1 - smooth(t / 1.0)); p.look = [0, -0.4]; p.yawn = yawn; p.tall = 0.075 * up; p.nod = -0.13 * yawn; p.lean = Math.sin((t - 0.6) * 2.4) * 0.09 * up; p.quick = 10;
      p.grip = [up > 0.05 ? 1 : 0.6, up > 0.05 || rub > 0 ? 1 : 0.6];
      p.hands[0].set(-half - 0.3 - up * 0.1, mix(height * 0.33, height + 0.75, up), 0.25); p.hands[1].set(half + 0.3 + up * 0.1, mix(height * 0.33, height + 0.55, up), 0.25);
      if (rub > 0) { p.hands[1].lerp(V(eye + Math.cos(t * 16) * 0.09, height + 0.26 + Math.sin(t * 16) * 0.07, 0.72), rub); p.back = [0, 1]; p.nod = 0.04; p.quick = 18; }
    }
    const say = (text, other = "", tone = "plain", otherTone = tone) => { said = [text && word(text, tone), other && word(other, otherTone)]; };
    function draw(dt, seen = true) {
      clock += dt; idle += dt; moodFor += dt; acted += dt; napped += dt; woke += dt; quiet = act || mood || one.job || two.job ? 0 : quiet + dt;
      if (act && acts[act].lasts && acted > acts[act].lasts) act = "";
      if (idle > SLEEP_AFTER) played = false;
      else if (!solo && idle > PLAY_AFTER && !queue.length && !played && !act && !mood && !one.job && !two.job) { played = true; act = idleActs[Math.floor(Math.random() * idleActs.length)]; acted = 0; }
      one.tick(dt);
      // The little one repeats the last figure it heard, or shows how much the score rose.
      if (one.ended) two.type({ label: "", text: gain || brief(one.now.text), tone: one.now.tone, hop: one.now.tone !== "low" && one.hopped < 1 }, one.hopped < 1 ? 0.75 : 0.15);
      two.tick(dt);
      // A programme goes on by itself, and waits while somebody types.
      if (queue.length && quiet > (after ? 0.35 : 2.5)) { act = after = queue.shift(); acted = 0; idle = 0; canvas.dispatchEvent(new CustomEvent("act", { detail: act })); if (act === "nap") { act = after = ""; idle = SLEEP_AFTER + 0.01; } }
      const tired = !solo && idle > SLEEP_AFTER && !act && !mood;
      if (tired && !nap) { nap = true; napped = 0; }
      if (!tired && nap) { if (napped > 1.5 && !act && !mood && !one.job) woke = 0; nap = false; }
      const b = big.wishes(clock), l = little.wishes(clock + 1);
      Object.assign(b, { x: -0.72, turn: pointer[0] * 0.24 - 0.02, look: [...pointer] });
      Object.assign(l, { x: 1.42, z: 0.5, turn: pointer[0] * 0.3 - 0.16, look: [clamp(pointer[0] - 0.25, -1, 1), clamp(pointer[1] + 0.25, -1, 1)] });
      for (const thing of o.all) thing.visible = false;
      pulled = clamp(pulled + (mood === "away" && moodFor > 0.12 ? dt : -dt) / 0.45);
      turned = clamp(turned + (mood === "back" && moodFor > 0.75 ? dt : -dt) / 0.45);
      counted = ""; said = null; const lift = lifted; lifted = 0;
      sway?.(clock);
      for (const who of [big, little]) if (who.hat) pullHat(who, smooth(pulled) * (who === little ? 1 - lift : 1));
      living(b, l);
      b.spin += smooth(turned) * Math.PI; l.spin -= smooth(turned) * Math.PI;
      if (act && acted >= 0) acts[act].play({ t: acted, b, l, o, at, span, w: words, say, big, little, show: (text) => { counted = text; } });
      else if (nap) sleep({ t: napped, b, l, o, at });
      if (season) o.cap.visible = false;  // they have hats already
      const asleep = nap && napped > 2.2 && !act;
      big.screen.show(asleep ? snore(napped) : said ? said[0] || {} : poster || (counted ? { text: counted, tone: "plain" } : one.shown));
      little.screen.show(asleep ? snore(napped + 1.4) : said ? said[1] || {} : solo && poster || two.shown);
      big.pad.press(one); little.pad.press(two);
      big.pose(dt, b, clock); little.pose(dt, l, clock + 1);
      if (dive >= 0) {
        dive += dt / 0.5;
        place();
        if (dive >= 1) { dive = -1; location.href = canvas.closest("a").href; }
      }
      if (seen) renderer.render(scene, camera);
    }
    // It runs while in view and something happened lately, not all day on an open page.
    // A computer without a graphics card gets fewer pixels and no shadow, then a still picture.
    function loop(time) {
      frame = 0;
      slow = time - last > 90 ? slow + 1 : Math.max(0, slow - 0.2);
      if (slow > 5) {
        slow = 0;
        if (light) { still = true; act = ""; settle(9); return; }
        light = true;
        renderer.shadowMap.enabled = floor.visible = false;
        scene.traverse((thing) => { if (thing.material) thing.material.needsUpdate = true; });
        renderer.setPixelRatio(1);
      }
      draw(Math.min(0.04, Math.max(0, time - last) / 1000 || 0.016));  // after a stall the frame can be older than wake()
      last = time;
      if (!still && visible && idle < IDLE_AFTER) frame = requestAnimationFrame(loop);
    }
    function wake(from = 0) {
      idle = from;
      if (still) return;
      if (!frame) { last = performance.now(); frame = requestAnimationFrame(loop); }
    }
    const settle = (seconds) => { for (let t = 0; t < seconds; t += 0.04) draw(0.04, false); draw(0); idle = 0; };
    function type(show, after = 0) {
      gain = show.gain || ""; poster = null;
      if (still) {
        Object.assign(one.now, { label: "", tone: "plain" }, { label: show.label || "", text: show.text, tone: show.tone || "plain" });
        Object.assign(two.now, { text: gain || brief(show.text), tone: one.now.tone });
        settle(0.6);
        return;
      }
      if (solo === "little") two.type({ ...show, label: "", text: brief(show.text) }, after);
      else one.type(show, after);
      wake();
    }
    function perform(name, delay = 0) {
      act = acts[name] ? name : "";
      acted = -delay;
      idle = 0;
      if (still) { acted = 0; settle(1.2); act = act && acts[act].lasts ? "" : act; return; }
      wake();
    }

    // The colours of everything, also of what comes later, are prepared before the first picture.
    for (const thing of o.all) thing.visible = false;
    if (!plain) await renderer.compileAsync(scene, camera);
    const fit = () => {
      const w = canvas.clientWidth, h = canvas.clientHeight;
      if (!w || !h) return;
      renderer.setPixelRatio(light ? 1 : 2);  // small canvas: smooth edges on any screen
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      const tan = Math.tan((12 * Math.PI) / 180);
      const aim = w > h * 1.3 ? Number(canvas.dataset.shift || 0) : 0;
      distance = 1 + Math.max((season ? 3.15 : 2.72) / tan, (season ? 2.7 : 2.6) / tan / Math.min(1, camera.aspect));
      span = Math.max(2.7, tan * distance * camera.aspect);
      camera.setViewOffset(w, h, -aim * w, 0, w, h);  // a wide stage, with them off the middle
      place();
      draw(0);
    };
    fit();
    new ResizeObserver(fit).observe(canvas);
    new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; if (visible) wake(); }).observe(canvas);
    addEventListener("pointermove", (event) => {
      if (still) return;
      const box = canvas.getBoundingClientRect();
      pointer[0] = clamp((event.clientX - box.x - box.width / 2) / 400, -1, 1);
      pointer[1] = clamp(-(event.clientY - box.y - box.height * 0.2) / 400, -1, 1);
      if (visible) wake();
    });
    // The browser carries the calculator to the next page by itself; where it cannot,
    // a click leans into the screen, then goes. Keyboard and new-tab clicks go at once.
    const link = canvas.closest("a");
    link?.addEventListener("click", (event) => {
      if (still || "onpagereveal" in window || !event.detail || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      if (dive < 0) { dive = 0; visible = true; wake(); }
    });
    if (!link) canvas.addEventListener("click", () => { if (still) return; one.tickled = 0; two.tickled = -0.25; wake(); });
    addEventListener("pageshow", (event) => { dive = -1; if (event.persisted) act = ""; place(); if (visible) wake(); });

    const first = JSON.parse(canvas.dataset.show || "{}");
    if (first.from !== undefined) {
      Object.assign(one.now, { label: first.label || "", text: first.from, tone: first.from_tone || "plain" });
      if (solo === "little") Object.assign(two.now, { text: brief(first.from), tone: first.from_tone || "plain" });
      type(first, 1.2);
    } else if (first.text !== undefined) {
      Object.assign(one.now, { label: first.label || "", text: first.text, tone: first.tone || "plain" });
      two.now.text = first.text.split("/")[0].slice(-4);
      if (first.hop && !still) { one.hopped = -0.6; two.hopped = -0.9; }
    }
    if (first.mood) { mood = first.mood; moodFor = -0.5; }
    canvas.calculator = {
      type, act: perform,
      // One or two words that stay on the display of the one that stands alone.
      words(text, tone) { poster = word(text, tone); if (still) settle(0.2); else wake(); },
      // One after the other; "nap" ends the evening.
      play(names) { if (still) return; queue = names.filter((name) => acts[name] || name === "nap"); after = "first"; quiet = 1; wake(); },
      // Puts what is being typed on the display at once.
      echo(text) { Object.assign(one.now, { label: "", text: text || "0", tone: "plain" }); nap = false; act = after = ""; idle = quiet = 0; if (still) settle(0.2); else wake(); }, now: solo === "little" ? two.now : one.now, busy: () => Boolean(one.job || two.job),
      mood(next, joke = "") { if (mood === next) return; if (next) act = after = ""; mood = next; gag = joke; moodFor = 0; wake(); if (still) settle(0.6); },
      nap() { act = mood = ""; nap = true; napped = 0; idle = SLEEP_AFTER + 0.01; wake(idle); },
      picture() { draw(0); return canvas.toDataURL(); },
    };
    settle(0.4);
    if (first.act) perform(first.act, first.from === undefined ? 0.5 : 4.6);  // after the typing
    canvas.style.backgroundImage = "none";
    canvas.dispatchEvent(new Event("ready"));
  }

  const fonts = Promise.race([document.fonts.load(`700 60px ${FONT}`), new Promise((done) => setTimeout(done, 1500))]).catch(() => {});
  fonts.then(() => document.querySelectorAll("canvas.calculator").forEach((canvas) => {
    start(canvas).catch(() => { canvas.hidden = true; });  // no WebGL: the page says the same in words
  }));
}
