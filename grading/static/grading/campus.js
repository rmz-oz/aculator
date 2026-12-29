// The campus behind the sign-in page. The tower clock tells the time, and when somebody chooses the
// night the lights come on one after another, the one under the flag last. Without this file the
// pictures simply change.
"use strict";
{
  const backdrop = document.querySelector(".backdrop"), root = document.documentElement;
  const hands = backdrop.querySelectorAll(".tower-clock g");
  const tick = () => {
    const now = new Date(), minutes = now.getHours() * 60 + now.getMinutes();
    hands[0].style.rotate = `${(minutes % 720) / 2}deg`;
    hands[1].style.rotate = `${(minutes % 60) * 6}deg`;
    setTimeout(tick, 60100 - (now.getSeconds() * 1000 + now.getMilliseconds()));
  };
  tick();
  document.addEventListener("visibilitychange", () => { if (!document.hidden) tick(); });

  // Windows, signs and lamps in the picture, from the door upwards: [left, top, right, bottom] or four corners.
  const LIGHTS = [[1132,1237,1364,1453],[1364,1237,1643,1453],[1716,1284,1820,1388],[1622,1231,1911,1254],[853,1104,1311,1137],[900,1190,1000,1275],[-78,1276,226,1403],[226,1276,517,1403],[517,1276,821,1403],[-78,1140,175,1213],[175,1140,429,1213],[429,1140,697,1213],[-78,1020,175,1086],[175,1020,429,1086],[429,1020,697,1086],[1060,982,1172,1063],[1161,982,1331,1063],[1319,982,1489,1063],[1475,982,1553,1063],[1079,903,1162,975],[1165,903,1331,975],[1332,903,1413,975],[781,824,866,895],[861,824,1023,895],[1015,824,1179,895],[1342,824,1470,895],[1475,824,1553,895],[644,757,723,816],[861,757,935,816],[1095,757,1179,816],[1164,757,1246,816],[1471,757,1553,816],[771,674,864,749],[1005,674,1179,749],[1395,674,1489,749],[1126,603,1716,671],[1716,1218,1881,1373],[1716,1066,1881,1218],[1716,914,1881,1066],[1716,762,1881,914],[1716,607,1881,762],[2020,1150,2119,1180],[2020,1043,2119,1079],[2020,933,2119,965],[2020,832,2119,866],[2020,775,2119,806],[1878,1041,2005,1081],[1878,832,2005,882],[1878,769,2005,805],[2321,1170,2321,1100,2237,1130,2237,1192],[2217,1118,2217,1058,2140,1098,2140,1149],[2336,971,2336,899,2249,957,2249,1020],[2252,933,2252,870,2175,932,2175,987],[2186,904,2186,848,2117,914,2117,962],[2306,710,2306,641,2157,805,2157,858],[2252,678,2252,615,2194,687,2194,744],[2426,1190,2628,1259],[2236,1345,2755,1368],[2639,435,2786,582]];
  const FADE = 220, STEP = 65;
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const picture = (url) => { const image = new Image(); image.src = url; return image.decode().then(() => image); };
  let pictures, turn = 0;
  const load = () => (pictures ??= Promise.all([picture(backdrop.dataset.unlit), picture(backdrop.dataset.night)]).catch(() => { pictures = undefined; return null; }));
  const button = document.querySelector(".theme-key");
  for (const type of ["pointerenter", "focus"]) button.addEventListener(type, load, { once: true });

  async function lightUp() {
    const mine = ++turn, canvas = Object.assign(document.createElement("canvas"), { className: "lights" }), pen = canvas.getContext("2d");
    backdrop.querySelector(".lights")?.remove();
    backdrop.classList.add("waking");
    const both = await load();
    if (mine !== turn) return;
    if (!both) { backdrop.classList.remove("waking"); return; }
    const [unlit, lit] = both;
    canvas.width = unlit.naturalWidth; canvas.height = unlit.naturalHeight;
    pen.drawImage(unlit, 0, 0);
    backdrop.querySelector(".frame").insertBefore(canvas, backdrop.querySelector(".beam"));
    await canvas.animate({ opacity: [0, 1] }, 450).finished;
    const from = performance.now();
    const frame = (time) => {
      if (mine !== turn) return;
      const at = time - from;
      LIGHTS.forEach((zone, i) => {
        const k = (at - i * STEP) / FADE;
        if (k <= 0 || zone.done) return;
        zone.done = k >= 1;
        const [a, b, c, d] = zone;
        pen.save(); pen.beginPath();
        if (zone.length === 4) pen.rect(a, b, c - a, d - b); else { for (let n = 0; n < 8; n += 2) pen.lineTo(zone[n], zone[n + 1]); pen.closePath(); }
        pen.clip(); pen.globalAlpha = zone.done ? 1 : 0.3; pen.drawImage(lit, 0, 0); pen.restore();
      });
      if (at < LIGHTS.length * STEP + FADE) { requestAnimationFrame(frame); return; }
      backdrop.classList.remove("waking");  // the whole night picture, with the light on the snow
      canvas.animate({ opacity: [1, 0] }, { duration: 500, fill: "forwards" }).finished.then(() => canvas.remove());
    };
    LIGHTS.forEach((zone) => { zone.done = false; });
    requestAnimationFrame(frame);
  }
  addEventListener("theme", () => {
    if (root.classList.contains("dark") && !still.matches) { lightUp(); return; }
    turn++;
    backdrop.classList.remove("waking");
    backdrop.querySelector(".lights")?.remove();
  });

  // The flag, in the proportions of the Turkish Flag Law (no. 2893); G is its height. The cloth is drawn
  // once, then in thin upright slices that ride the wave, lighter or darker as they turn.
  const G = 400, L = 1.5 * G, W = 250, H = W / 1.5, ROOM = 60, FINE = 2;
  const cloth = Object.assign(document.createElement("canvas"), { width: L, height: G });
  {
    const pen = cloth.getContext("2d");
    const disc = (x, r, colour) => { pen.fillStyle = colour; pen.beginPath(); pen.arc(x * G, G / 2, r * G, 0, 2 * Math.PI); pen.fill(); };
    pen.fillStyle = "#E30A17"; pen.fillRect(0, 0, L, G);
    disc(0.5, 0.25, "#FFFFFF"); disc(0.5625, 0.2, "#E30A17");
    pen.fillStyle = "#FFFFFF"; pen.beginPath();
    for (let k = 0; k < 10; k++) { const a = Math.PI + k * Math.PI / 5, r = 0.125 * G * (k % 2 ? 0.381966 : 1); pen.lineTo(0.8208 * G + r * Math.cos(a), G / 2 + r * Math.sin(a)); }
    pen.fill();
  }
  const flag = backdrop.querySelector(".flag"), beam = backdrop.querySelector(".beam-light"), pole = backdrop.querySelector(".pole"), pen = flag.getContext("2d");
  flag.width = (W + 2 * ROOM) * FINE; flag.height = (H + 2 * ROOM) * FINE;
  const night = () => root.classList.contains("dark"), lampOn = () => night() && !backdrop.classList.contains("waking");
  let lamp = lampOn() ? 1 : 0;
  function drawFlag(t) {
    const count = Math.round(W * 0.97 * FINE), step = 1 / FINE;
    pen.setTransform(FINE, 0, 0, FINE, ROOM * FINE, ROOM * FINE);
    pen.clearRect(-ROOM, -ROOM, W + 2 * ROOM, H + 2 * ROOM);
    for (let i = 0; i < count; i++) {
      const u = i / count, loose = u ** 0.7, a = u * 8.2 - t * 2.6, b = u * 3.4 - t * 1.3;
      const height = H * (1 - 0.03 * loose * Math.sin(a)), turned = (Math.cos(a) * 0.75 + Math.cos(b) * 0.3) * Math.min(1, loose * 1.3);
      const y = H * (0.075 * loose * (Math.sin(a) + 0.8 * Math.sin(b)) + 0.07 * u * u) + (H - height) / 2;
      pen.drawImage(cloth, u * L, 0, L / count, G, i * step, y, step, height);
      pen.fillStyle = turned > 0 ? `rgba(255, 255, 255, ${0.17 * turned})` : `rgba(45, 0, 25, ${-0.32 * turned})`;
      pen.fillRect(i * step, y, step, height);
    }
    if (night()) {  // dark blue air; the lamp at the foot of the pole takes it away, from below
      const air = pen.createLinearGradient(0, -20, 0, H + 20);
      air.addColorStop(0, `rgba(16, 26, 70, ${0.5 - 0.22 * lamp})`);
      air.addColorStop(1, `rgba(16, 26, 70, ${0.5 - 0.5 * lamp})`);
      pen.globalCompositeOperation = "source-atop";
      pen.fillStyle = air; pen.fillRect(-ROOM, -ROOM, W + 2 * ROOM, H + 2 * ROOM);
      pen.globalCompositeOperation = "source-over";
    }
    beam.style.opacity = lamp.toFixed(2);
    pole.style.filter = night() ? `brightness(${(0.4 + 0.45 * lamp).toFixed(2)})` : "";
  }
  if (still.matches) {
    drawFlag(1.2);
    addEventListener("theme", () => { lamp = lampOn() ? 1 : 0; drawFlag(1.2); });
  } else {
    let last = 0;
    const wave = (time) => {
      if (time - last > 30) { last = time; lamp = night() ? lamp + ((lampOn() ? 1 : 0) - lamp) * 0.1 : 0; drawFlag(time / 1000); }
      requestAnimationFrame(wave);
    };
    requestAnimationFrame(wave);
  }
}
