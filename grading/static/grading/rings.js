// Rings next to each PO on the student profile (#41, decision 0006).
// ECharts sunburst: courses inside, assessments outside, the rest of 100 left empty.
(() => {
  if (!window.echarts) return;
  // toFixed() always uses a dot; Intl follows the page's own language (#49).
  const number = new Intl.NumberFormat(document.documentElement.lang, {
    minimumFractionDigits: 1, maximumFractionDigits: 1,
  });
  document.querySelectorAll("[data-ring]").forEach((el) => {
    const source = document.getElementById(el.dataset.ring);
    if (!source) return;
    const nodes = JSON.parse(source.textContent), chart = echarts.init(el, null, { renderer: "svg" });
    const draw = () => {
      const [BLUE, EMPTY, INK, PAPER] = ["blue", "empty", "ink", "paper"].map(themeColor);
      const data = nodes.map((node) => node.empty
        ? { ...node, itemStyle: { color: EMPTY }, emphasis: { disabled: true }, tooltip: { show: false } }
        : {
            ...node,
            itemStyle: { color: BLUE, opacity: 0.55 }, emphasis: { itemStyle: { color: INK, opacity: 1 } },
            children: node.children.map((child) => ({ ...child, itemStyle: { color: BLUE }, emphasis: { itemStyle: { color: INK } } })),
          });
      chart.setOption({
        animation: false,
        tooltip: {
          trigger: "item",
          // Under the ring and outside it: the slice being pointed at stays in sight.
          position: (point, params, dom, rect, size) => {
            const left = el.getBoundingClientRect().left, x = (size.viewSize[0] - size.contentSize[0]) / 2;
            return [Math.max(8 - left, Math.min(x, innerWidth - 24 - left - size.contentSize[0])), size.viewSize[1] + 6];
          },
          formatter: (p) => p.data.label || `${p.name}: ${number.format(p.value)}`,
          textStyle: { fontFamily: "Schibsted Grotesk, system-ui, sans-serif", color: INK },
          borderWidth: 0,
          extraCssText: `box-shadow: none; background: ${PAPER};`,
        },
        series: [{
          type: "sunburst",
          data,
          sort: null,
          radius: ["38%", "100%"],
          startAngle: 90,
          nodeClick: false,
          label: { show: false },
          itemStyle: { borderColor: PAPER, borderWidth: 1.5 },
          levels: [{}, { r0: "38%", r: "64%" }, { r0: "66%", r: "100%" }],
        }],
      });
    };
    draw();
    window.addEventListener("theme", draw);
    window.addEventListener("resize", () => chart.resize());
  });
})();
