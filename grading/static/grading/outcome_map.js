// The head's map: courses on the left, program outcomes on the right, one line per measured mean.
(() => {
  const host = document.getElementById("outcome-map");
  const source = document.getElementById("outcome-map-data");
  if (!host || !source || !window.d3) return;
  const terms = JSON.parse(source.textContent);
  const buttons = [...document.querySelectorAll("[data-map-term]")];
  const number = new Intl.NumberFormat(document.documentElement.lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const speed = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 600;
  const W = 1056, LEFT = 210, RIGHT = 806, ROW = 44, TOP = 20;
  const codes = [...new Set(terms.flatMap((t) => t.courses.map((c) => c.code)))].sort();
  const outcomes = terms[0].outcomes;
  const H = TOP * 2 + ROW * Math.max(codes.length, outcomes.length);
  const place = (list) => { const gap = (H - TOP * 2) / list.length; return (i) => TOP + gap * (i + 0.5); };
  const courseY = place(codes), outcomeY = place(outcomes);
  const svg = d3.select(host).append("svg").attr("viewBox", `0 0 ${W} ${H}`)
    .attr("role", "group").attr("aria-label", host.dataset.label);
  const lines = svg.append("g").attr("class", "map-lines");
  const marks = svg.append("g").attr("class", "map-marks");
  let current = [], chosen = null;

  const course = svg.append("g").selectAll("a").data(codes).join("a").attr("class", "map-course")
    .attr("transform", (d, i) => `translate(0,${courseY(i)})`);
  course.append("rect").attr("x", 0).attr("y", -20).attr("width", LEFT).attr("height", 40).attr("fill", "transparent");
  course.append("text").attr("class", "map-code").attr("y", 0);
  course.append("text").attr("class", "map-name").attr("y", 16);
  const outcome = svg.append("g").selectAll("g").data(outcomes).join("g").attr("class", "map-outcome")
    .attr("tabindex", 0).attr("role", "img").attr("aria-label", (d) => d.code).attr("transform", (d, i) => `translate(${RIGHT + 14},${outcomeY(i)})`);
  outcome.append("rect").attr("x", -14).attr("y", -20).attr("width", W - RIGHT).attr("height", 40).attr("fill", "transparent");
  outcome.append("text").attr("class", "map-code").attr("y", 0).text((d) => d.code);
  outcome.append("text").attr("class", "map-name").attr("y", 16).text((d) => (d.name === d.code ? "" : d.name));
  outcome.append("text").attr("class", "map-mean").attr("x", 74).attr("y", 1);

  // Lines of the chosen course or outcome stay; the rest step back, and the scores show at the far end.
  const highlight = () => {
    const on = (d) => !chosen || d.course === chosen || d.po === chosen;
    lines.selectAll("path").classed("off", (d) => !on(d));
    lines.selectAll("path").filter((d) => chosen && on(d)).raise();
    course.classed("off", (d) => chosen && d !== chosen && !current.some((l) => l.po === chosen && l.course === d));
    outcome.classed("off", (d) => chosen && d.code !== chosen && !current.some((l) => l.course === chosen && l.po === d.code));
    marks.selectAll("text").data(chosen ? current.filter(on) : [], (d) => d.key).join("text")
      .attr("class", (d) => (d.below ? "below" : null))
      .attr("text-anchor", (d) => (d.course === chosen ? "end" : "start"))
      .attr("x", (d) => (d.course === chosen ? RIGHT - 6 : LEFT + 6))
      .attr("y", (d) => (d.course === chosen ? outcomeY(d.b) : courseY(d.a)) - 5)
      .text((d) => number.format(d.score));
  };
  const listen = (selection, key) => selection
    .on("mouseenter focus", (event, d) => { chosen = key(d); highlight(); })
    .on("mouseleave blur", () => { chosen = null; highlight(); });
  listen(course, (d) => d); listen(outcome, (d) => d.code);

  const show = (index) => {
    const term = terms[index];
    buttons.forEach((b, i) => b.setAttribute("aria-pressed", String(i === index)));
    const byCode = new Map(term.courses.map((c) => [c.code, c]));
    current = codes.flatMap((code, a) => (byCode.get(code)?.scores ?? []).flatMap((score, b) => (score === null ? [] : [{
      key: `${code} ${outcomes[b].code}`, course: code, po: outcomes[b].code, a, b, score, below: score < term.target,
    }])));
    const path = (d) => {
      const middle = (LEFT + RIGHT) / 2;
      return `M${LEFT},${courseY(d.a)}C${middle},${courseY(d.a)} ${middle},${outcomeY(d.b)} ${RIGHT},${outcomeY(d.b)}`;
    };
    lines.selectAll("path").data(current, (d) => d.key).join(
      (enter) => enter.append("path").attr("d", path).attr("pathLength", 1).attr("stroke-dasharray", 1)
        .attr("stroke-dashoffset", 1).call((e) => e.transition().duration(speed).delay((d) => (speed ? d.a * 45 : 0)).attr("stroke-dashoffset", 0)),
      (update) => update, (exit) => exit.transition().duration(speed / 2).style("opacity", 0).remove(),
    ).classed("below", (d) => d.below);
    course.classed("absent", (d) => !byCode.has(d))
      .attr("href", (d) => byCode.get(d)?.url ?? null);
    course.select(".map-code").text((d) => d);
    course.select(".map-name").text((d) => byCode.get(d)?.name ?? "");
    outcome.data(term.outcomes).classed("below", (d) => d.mean !== null && d.mean < term.target)
      .classed("absent", (d) => d.mean === null)
      .attr("aria-label", (d) => `${d.code} ${d.name}, ${d.mean === null ? host.dataset.none : number.format(d.mean)}`);
    outcome.select(".map-mean").transition().duration(speed).tween("text", function tween(d) {
      const node = this, from = node.shown ?? d.mean; node.shown = d.mean;
      const between = d3.interpolateNumber(from ?? 0, d.mean ?? 0);
      return (t) => { node.textContent = d.mean === null ? "" : number.format(t === 1 ? d.mean : between(t)); };
    });
    highlight();
  };
  buttons.forEach((b, i) => b.addEventListener("click", () => show(i)));
  // Start when the map comes into view, so the lines are seen being drawn.
  const start = Number(host.dataset.start);
  const seen = new IntersectionObserver((entries) => { if (entries.some((e) => e.isIntersecting)) { seen.disconnect(); show(start); } }, { threshold: 0.15 });
  seen.observe(host);
})();
