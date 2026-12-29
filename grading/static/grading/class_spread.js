// One dot per student on every outcome; moving the line recounts who is at or above it.
(() => {
  const host = document.getElementById("spread");
  const source = document.getElementById("spread-data");
  const slider = document.getElementById("spread-threshold");
  if (!host || !source || !slider || !window.d3) return;
  const data = JSON.parse(source.textContent);
  const number = new Intl.NumberFormat(document.documentElement.lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const output = document.querySelector("output[for=spread-threshold]");
  const W = 500, X0 = 54, X1 = 420, BASE = 54, BIN = 2;
  const x = d3.scaleLinear([0, 100], [X0, X1]);
  const strips = [];

  for (const key of ["lo", "po"]) {
    for (const [row, item] of data[key].filter((o) => o.scores.length).entries()) {
      const strip = host.appendChild(document.createElement("div")), title = strip.appendChild(document.createElement("p"));
      strip.className = `strip ${key}`;
      strip.style.setProperty("--row", row + 1);
      title.append(Object.assign(document.createElement("strong"), { textContent: item.code }), ` ${item.name}`);
      const stack = new Map();
      const dots = item.scores.map((score) => {
        const bin = Math.min(Math.floor(score / BIN), 100 / BIN - 1), level = stack.get(bin) ?? 0;
        stack.set(bin, level + 1);
        return { score, bin, level };
      });
      const step = Math.min(6, 44 / Math.max(...stack.values()));
      const svg = d3.select(strip).append("svg").attr("viewBox", `0 0 ${W} 74`).attr("role", "img");
      const circles = svg.append("g").selectAll("circle").data(dots).join("circle").attr("r", Math.min(2.6, step * 0.48 + 0.3))
        .attr("cx", (d) => x((d.bin + 0.5) * BIN)).attr("cy", (d) => BASE - 3 - d.level * step);
      const mean = d3.mean(item.scores);
      svg.append("path").attr("class", "spread-mean").attr("d", `M${x(mean)},${BASE + 4}l4,7h-8z`);
      svg.append("text").attr("class", "spread-note").attr("text-anchor", "middle").attr("x", x(mean)).attr("y", BASE + 20).text(number.format(mean));
      const line = svg.append("line").attr("class", "spread-line").attr("y1", 2).attr("y2", BASE + 4);
      const share = svg.append("text").attr("class", "spread-share").attr("x", W).attr("y", BASE).attr("text-anchor", "end");
      strips.push({ svg, circles, line, share, item, mean });
    }
  }

  const move = () => {
    const at = Number(slider.value);
    output.value = at;
    for (const { svg, circles, line, share, item, mean } of strips) {
      const percent = Math.round(100 * item.scores.filter((s) => s >= at).length / item.scores.length);
      circles.classed("below", (d) => d.score < at);
      line.attr("x1", x(at)).attr("x2", x(at));
      share.text(`${percent}%`);
      svg.attr("aria-label", host.dataset.label.replace("CODE", `${item.code} ${item.name}`).replace("MEAN", number.format(mean)).replace("SHARE", percent).replace("LINE", at));
    }
  };
  slider.addEventListener("input", move);
  move();
})();
