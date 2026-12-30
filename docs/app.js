/* All numbers come from data.js, written by `orb site`. Charts are plain SVG
   and canvas; Motion (motion.dev) runs the animation. Without it, or with
   reduced motion on, everything is drawn finished. */
{
const D = window.ORB, M = window.Motion, $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const calm = !M || matchMedia("(prefers-reduced-motion: reduce)").matches;
const cash = (v, d = 0) => (v < 0 ? "-$" : "$") + Math.abs(v).toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d});
const MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" "), N = D.dates.length, CUT = D.cut;
const day = s => { const [y, m, d] = s.split("-"); return `${+d} ${MONTHS[m - 1]} ${y}`; };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), pct = v => Math.round(v * 100) + "%", smooth = [0.22, 1, 0.36, 1];
const colour = (el, name) => { el.style.outlineColor = `var(${name})`; const c = getComputedStyle(el).outlineColor; el.style.outlineColor = ""; return c; };

function tween(from, to, seconds, draw, ease = smooth, done) {
  if (calm || document.hidden) { draw(to); done?.(); return {stop() {}}; }
  return M.animate(from, to, {duration: seconds, ease, onUpdate: draw, onComplete: done});
}
function whenSeen(el, run) {
  const watch = new IntersectionObserver(found => { if (found.some(e => e.isIntersecting)) { watch.disconnect(); run(); } }, {threshold: 0.35});
  watch.observe(el);
}
const onSize = (el, draw) => new ResizeObserver(() => el.clientWidth && draw()).observe(el);
const running = values => { let t = 0; return values.map(v => t += v); };
const text = (x, y, words, more = "") => `<text x="${x}" y="${y}" font-size="15" fill="currentColor" ${more}>${words}</text>`;
const choose = (buttons, change) => buttons.forEach(b => b.onclick = () => { buttons.forEach(o => o.setAttribute("aria-pressed", o === b)); change(b.dataset); });
const tip = $("#tip"), hideTip = () => tip.hidden = true;
function showTip(words, x, y) { tip.textContent = words; tip.hidden = false; tip.style.transform = `translate(${clamp(x + 14, 8, innerWidth - tip.offsetWidth - 8)}px,${Math.max(8, y - tip.offsetHeight - 12)}px)`; }
addEventListener("scroll", hideTip, {passive: true});

/* The opening chart: the running total above, each trade below, one shared timeline */
{
  const svg = $("#hero"), bot = running(D.chosen), plain = running(D.everything), low = Math.min(...bot, ...plain), high = Math.max(...bot), big = Math.max(...D.chosen);
  const taken = D.trades.map(t => t[0]);
  let streak = [], now = []; for (const i of taken) { if (D.chosen[i] < 0) { now.push(i); if (now.length > streak.length) streak = [...now]; } else now = []; }
  let at = N - 1, play;
  const draw = () => {
    const w = svg.clientWidth, h = svg.clientHeight, wide = w > 760, end = Math.round(at), left = wide ? 0 : 0, right = wide ? w * .1 : 16;
    const x = i => left + i / (N - 1) * (w - right - left), split = h * .7, y = v => split - (v - low) / (high - low) * (split - 104), zero = h - 64, z = v => zero - v / big * (h * .2);
    const path = line => { let d = ""; for (let i = 0; i <= end; i++) d += `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(line[i]).toFixed(1)}`; return d; };
    let won = "", lost = ""; for (const i of taken) { if (i > end) break; const age = clamp((end - i) / 14, .05, 1), s = `M${x(i).toFixed(1)} ${zero}V${z(D.chosen[i] * (at === N - 1 ? 1 : age)).toFixed(1)}`; D.chosen[i] > 0 ? won += s : lost += s; }
    const px = x(end), py = y(bot[end]), thick = Math.max(1, w / N * 1.1), a = x(streak[0]), b = x(streak.at(-1)), flip = px > w * .5, side = `text-anchor="${flip ? "end" : "start"}"`, tx = clamp(px + (flip ? -16 : 16), 18, w - 14);
    let years = "", seen = ""; for (let i = 1; i < N; i++) { const yr = D.dates[i].slice(0, 4); if (yr !== D.dates[i - 1].slice(0, 4) && (wide || yr % 2 === 0)) years += text(x(i), h - 4, yr, 'fill-opacity=".65"'); }
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svg.innerHTML = `${years}<rect x="${x(CUT)}" y="0" width="${w - x(CUT)}" height="${zero + 12}" fill="currentColor" fill-opacity=".055"/>${text(wide ? x(CUT) + 12 : w - 12, split - 16, wide ? "Later days, never used to choose" : "Later days", wide ? "" : 'text-anchor="end"')}
      <path d="${path(plain)}" fill="none" stroke="var(--mid)" stroke-width="1.5"/>
      <path d="${won}" stroke="currentColor" stroke-width="${thick}"/><path d="${lost}" stroke="var(--red)" stroke-width="${thick}"/>
      <path d="${path(bot)}" fill="none" stroke="currentColor" stroke-width="${wide ? 4 : 3}" stroke-linejoin="round"/><circle cx="${px}" cy="${py}" r="7" fill="var(--red)"/>
      ${end >= streak.at(-1) && wide ? `<path d="M${a} ${zero + 16}V${zero + 21}H${b}V${zero + 16}" fill="none" stroke="var(--red)" stroke-width="2"/>${text(b + 8, zero + 25, `${streak.length} losses in a row`, 'style="fill:var(--red)" paint-order="stroke" stroke="var(--bg)" stroke-width="5"')}` : ""}
      <text x="${tx}" y="${py - 14}" ${side} font-size="${wide ? 56 : 38}" font-weight="750" style="font-stretch:75%" fill="currentColor">${cash(bot[end])}</text>
      ${text(tx, py - (wide ? 66 : 50), day(D.dates[end]), side)}
      ${end > N - 5 ? text(px - 4, y(plain[end]) + 44, `Taking every breakout: ${cash(plain[end])}`, 'text-anchor="end" paint-order="stroke" stroke="var(--shade)" stroke-width="6"') : ""}`;
  };
  const replay = () => { play?.stop(); play = tween(0, N - 1, 7, v => { at = v; draw(); }, [0.35, 0, 0.4, 1], () => { at = N - 1; draw(); }); };
  onSize(svg, draw); replay(); $("#replay").onclick = replay;
  svg.onpointermove = e => { play?.stop(); const w = svg.clientWidth; at = Math.round(clamp(e.offsetX / (w - (w > 760 ? w * .1 : 16)), 0, 1) * (N - 1)); draw(); };
  svg.onpointerleave = () => { at = N - 1; draw(); };
}

/* One drawn trade */
{
  const shapes = {
    win: [50, 53, 49, 55, 52, 56, 53, 51, 54, 52, 55, 60, 62, 59, 63, 67, 65, 70, 74, 72, 77, 75, 81, 85, 83, 88, 86, 92, 96, 94, 99],
    loss: [50, 53, 49, 55, 52, 56, 53, 51, 54, 52, 55, 60, 61, 58, 59, 55, 56, 52, 49, 47, 48, 45, 46, 43, 44, 41, 42, 40, 41, 39, 40]};
  const first = [["Watch five minutes", "Mark the high and low after the 09:30 open."], ["Wait for a breakout", "Price closes outside that range. The models decide whether to take it."], ["Get in, set a stop", "The stop goes halfway down the range, so a loss is about $250 at most."]];
  const last = {win: ["Hold to the close", "The bot sells five minutes before the close, or at ten times its risk."], loss: ["Get stopped out", "Price falls back to the stop and the trade closes. 717 of 966 trades lost money."]};
  const ends = [5, 11, 13, 30], svg = $("#example"), wobble = i => 1.2 + (i * 7 % 5) * .45; let kind = "win", step = 3, at = 30, play, timer;
  const draw = () => {
    const w = svg.clientWidth, h = svg.clientHeight, p = shapes[kind], bottom = kind === "win" ? 44 : 34, top = kind === "win" ? 103 : 68, y = v => h - 8 - (v - bottom) / (top - bottom) * (h - 34), gap = w / 31, x = i => i * gap + gap / 2;
    const high = 57.2, low = 47.2, mid = (high + low) / 2, out = kind === "loss" ? p.findIndex((v, i) => i > 12 && v < mid) : 30;
    let s = "";
    if (at >= 4) s += `<rect x="0" y="${y(high)}" width="${gap * 5}" height="${y(low) - y(high)}" fill="currentColor" fill-opacity=".1"/><path d="M0 ${y(high)}H${w}M0 ${y(low)}H${w}" stroke="var(--mid)"/>${text(w, y(high) - 8, "High", 'text-anchor="end"')}${text(w, y(low) + 20, "Low", 'text-anchor="end"')}`;
    if (at >= 12) s += `<path d="M${x(12)} ${y(mid)}H${x(Math.min(at, out))}" stroke="var(--red)" stroke-width="3"/>${text(x(13), y(mid) + 21, "Stop", 'style="fill:var(--red)" font-weight="650"')}`;
    for (let i = 0; i <= Math.min(30, Math.floor(at)); i++) {
      const open = i ? p[i - 1] : 51, close = i + 1 > at ? open + (p[i] - open) * (at - i || 1) : p[i], t = Math.max(open, close), b = Math.min(open, close);
      s += `<g opacity="${i > out ? .22 : 1}"><path d="M${x(i)} ${y(t + wobble(i))}V${y(b - wobble(i + 2))}" stroke="currentColor" stroke-width="1.5"/><rect x="${x(i) - gap * .34}" y="${y(t)}" width="${gap * .68}" height="${Math.max(2, y(b) - y(t))}" fill="${close >= open ? "var(--bg)" : "currentColor"}" stroke="currentColor" stroke-width="2"/></g>`;
    }
    if (at >= 11) s += text(x(11), y(63) - 12, "Breakout", 'text-anchor="middle" font-weight="650"') + `<path d="M${x(11)} ${y(63) - 6}V${y(61.8)}" stroke="currentColor" stroke-width="2"/>`;
    if (at >= out) s += kind === "win" ? `<circle cx="${x(30)}" cy="${y(99)}" r="8" fill="var(--red)"/>${text(x(30) - 18, y(99) + 5, "Sold at the close", 'text-anchor="end" font-weight="650"')}` : `<circle cx="${x(out)}" cy="${y(mid)}" r="8" fill="var(--red)"/>${text(x(out) + 14, y(mid) - 12, "Stopped out", 'font-weight="650"')}`;
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`); svg.innerHTML = s;
  };
  const mark = () => $$("#steps button").forEach((b, i) => b.setAttribute("aria-current", i === step ? "step" : "false"));
  const go = (n, on) => { play?.stop(); clearTimeout(timer); step = n; mark();
    play = tween(n ? Math.min(at, ends[n - 1]) : 0, ends[n], n === 3 ? 2.4 : 1, v => { at = v; draw(); }, "linear", () => { if (on && n < 3) timer = setTimeout(() => go(n + 1, true), 700); }); };
  const start = () => { if (calm) { at = 30; step = 3; mark(); draw(); } else go(0, true); };
  const list = () => { $("#steps").innerHTML = [...first, last[kind]].map(s => `<li><button type="button"><b>${s[0]}</b><span>${s[1]}</span></button></li>`).join(""); $$("#steps button").forEach((b, i) => b.onclick = () => go(i)); mark(); };
  choose($$("[data-kind]"), d => { kind = d.kind; list(); start(); }); list(); onSize(svg, draw); whenSeen(svg, start);
}

/* Results */
{
  const {chosen: c, everything: e} = D.stats, rows = [["Profit", s => cash(s.net)], ["Trades", s => s.trades.toLocaleString("en-US")], ["Average trade", s => cash(s.average, 2)], ["Worst drop", s => cash(s.drop)], ["Months that made money", s => `${s.monthsUp} of ${s.months}`], ["Challenges passed", s => pct(s.passRate)]];
  $("#table tbody").innerHTML = rows.map(([n, f]) => `<tr><th>${n}</th>${[e.early, c.early, e.later, c.later].map(s => `<td>${f(s)}</td>`).join("")}</tr>`).join("");
  const totals = {}; D.dates.forEach((d, i) => { const k = d.slice(0, 7); totals[k] = (totals[k] || 0) + D.chosen[i]; });
  const sizes = Object.values(totals).map(Math.abs).sort((a, b) => a - b), limit = sizes[Math.floor(sizes.length * .92)], from = D.dates[CUT].slice(0, 7), grid = $("#months");
  grid.innerHTML = `<span class="h"></span>${MONTHS.map(m => `<span class="h">${innerWidth < 760 ? m[0] : m}</span>`).join("")}<span class="h t">Year</span>` + [...new Set(D.dates.map(d => d.slice(0, 4)))].map(y => {
    let sum = 0; const cells = MONTHS.map((m, i) => { const k = `${y}-${String(i + 1).padStart(2, "0")}`, v = totals[k]; sum += v; const share = Math.round(6 + 94 * Math.min(1, Math.abs(v) / limit));
      return `<span class="m${k >= from ? " post" : ""}" data-tip="${m} ${y}\n${cash(v)}" style="background:color-mix(in srgb,var(${v > 0 ? "--ink" : "--red"}) ${share}%,var(--bg));color:var(${share > 52 ? "--bg" : "--ink"})">${cash(v)}</span>`; });
    return `<span class="y">${y}</span>${cells.join("")}<span class="t">${cash(sum)}</span>`; }).join("");
  grid.onpointermove = grid.onpointerdown = e => { const t = e.target.dataset?.tip; t ? showTip(t, e.clientX, e.clientY) : hideTip(); }; grid.onpointerleave = hideTip;
  whenSeen(grid, () => { if (!calm) M.animate($$("#months .m"), {clipPath: ["inset(100% 0 0 0)", "inset(0% 0 0 0)"]}, {delay: M.stagger(.012), duration: .4, ease: smooth}); });
}

/* Every trade, sorting itself */
{
  const canvas = $("#bars"), all = D.trades.map(([i, side]) => ({i, side, pnl: D.chosen[i]})), n = all.length, rank = [];
  [...all.keys()].sort((a, b) => all[a].pnl - all[b].pnl).forEach((k, i) => rank[k] = i);
  const best = later => all.filter(t => t.i >= CUT === later).sort((a, b) => b.pnl - a.pnl), tops = [best(false), best(true)], high = Math.max(...all.map(t => t.pnl)), low = Math.min(...all.map(t => t.pnl));
  let mix = 1, gone = new Set(), hover = -1;
  const draw = () => {
    const w = canvas.clientWidth, h = canvas.clientHeight, r = devicePixelRatio || 1, c = canvas.getContext("2d"), y = v => 4 + (high - v) / (high - low) * (h - 8), thick = w / n;
    canvas.width = Math.round(w * r); canvas.height = Math.round(h * r); c.scale(r, r);
    const ink = colour(canvas, "--ink"), red = colour(canvas, "--red");
    all.forEach((t, k) => { const x = (k * (1 - mix) + rank[k] * mix) * thick, a = y(0), b = y(t.pnl); c.globalAlpha = gone.has(t) ? .14 : k === hover ? .5 : 1; c.fillStyle = t.pnl > 0 ? ink : red; c.fillRect(x, Math.min(a, b), thick + (mix === 1 ? .4 : 0), Math.max(1, Math.abs(a - b))); });
    c.globalAlpha = 1; c.fillStyle = ink; c.font = "15px Archivo,sans-serif"; if (mix === 1) { c.fillText("717 losses", 0, y(0) - 10); c.textAlign = "right"; c.fillText("249 wins", w * .74 - 12, y(0) - 10); }
  };
  onSize(canvas, draw); document.fonts?.ready.then(draw); matchMedia("(prefers-color-scheme: dark)").addEventListener("change", draw);
  whenSeen(canvas, () => { if (!calm) { mix = 0; draw(); setTimeout(() => tween(0, 1, 2.4, v => { mix = v; draw(); }, [.6, 0, .2, 1]), 500); } });
  canvas.onpointermove = e => { hover = rank.indexOf(clamp(Math.floor(e.offsetX / canvas.clientWidth * n), 0, n - 1)); const t = all[hover]; draw(); showTip(`${day(D.dates[t.i])}\n${t.side > 0 ? "Long" : "Short"}, ${cash(t.pnl)}`, e.clientX, e.clientY); };
  canvas.onpointerleave = () => { hover = -1; hideTip(); draw(); };
  const less = () => { const k = +$("#cut").value; gone = new Set(tops.flatMap(t => t.slice(0, k))); $("#cutN").textContent = k;
    tops.forEach((t, i) => { const v = t.slice(k).reduce((s, x) => s + x.pnl, 0), el = $(i ? "#cutLater" : "#cutEarly"); el.textContent = cash(v); el.className = v < 0 ? "loss" : ""; }); draw(); };
  $("#cut").oninput = less; less();
}

/* Models */
{
  const about = {"average of all": ["The bot", "The average of the seven below.", ""], "linear": ["Linear", "Adds up the facts, each with its own weight.", "RidgeCV"], "boosted trees": ["Boosted trees", "Small trees, each fixing the last one's mistakes.", "HistGradientBoostingRegressor"],
    "random forest": ["Random forest", "200 trees, each shown a different slice of the past.", "RandomForestRegressor"], "extra trees": ["Extra trees", "A forest that also splits at random.", "ExtraTreesRegressor"], "nearest neighbours": ["Nearest neighbours", "Finds the 100 most similar past breakouts.", "KNeighborsRegressor"],
    "support vectors": ["Support vectors", "Took about five trades in six years. Its low predictions pull the average down, so the bot skips more days.", "SVR"], "neural network": ["Neural network", "Eight tiny networks, averaged.", "MLPRegressor"]};
  const names = Object.keys(D.models).sort((a, b) => (b === D.best.model) - (a === D.best.model)), scale = v => clamp(v / 80 * 100, 0, 100), old = {};
  $("#rows").innerHTML = names.map((m, i) => `<div class="row${i ? "" : " first"}"><p><b>${about[m][0]}</b>${about[m][1]} <code>${about[m][2]}</code></p><div class="plot" data-m="${m}"></div></div>`).join("");
  const show = (k, fresh) => $$(".plot").forEach(el => {
    const {early, later} = D.models[el.dataset.m][k];
    if (early.trades < 50) { el.innerHTML = "<u>Too few trades to judge</u>"; return; }
    el.innerHTML = "<i></i><em></em><em></em><span></span>"; const [line, a, b, label] = el.children, from = fresh ? [0, 0] : old[el.dataset.m] || [0, 0], to = [early.average, later.average]; old[el.dataset.m] = to;
    label.textContent = cash(to[1], 2); label.title = `${later.trades} later trades`;
    const near = Math.abs(scale(to[0]) - scale(to[1])) < 4;
    tween(0, 1, 1.1, t => { const [p, q] = [0, 1].map(i => scale(from[i] + (to[i] - from[i]) * t)); a.style.left = p + "%"; b.style.left = q + "%"; label.style.left = q + "%"; line.style.left = Math.min(p, q) + "%"; line.style.width = Math.abs(p - q) + "%"; a.style.zIndex = near ? 0 : 1; });
  });
  choose($$("#keep button"), d => show(+d.v)); show(0); whenSeen($("#rows"), () => show($$("#keep button").findIndex(b => b.getAttribute("aria-pressed") === "true"), true));
}

/* Prop firm challenge, the same rules as src/orb/challenge.py */
{
  const RULE = {target: 3000, loss: 2000, daily: 1000, best: .55};
  const attempt = start => {
    let profit = 0, top = 0, floor = -RULE.loss; const path = [{p: 0, floor, goal: RULE.target}];
    for (let i = start; i < N; i++) {
      let pnl = D.chosen[i], worst = D.worst[i];
      if (worst <= -RULE.daily) pnl = worst = -RULE.daily;
      if (profit + worst <= floor) { path.push({p: floor, floor, goal: path.at(-1).goal}); return {end: "Failed", path}; }
      profit += pnl; top = Math.max(top, pnl); const goal = Math.max(RULE.target, top / RULE.best);
      if (profit >= goal) { path.push({p: profit, floor, goal}); return {end: "Passed", path}; }
      floor = Math.min(0, Math.max(floor, profit - RULE.loss)); path.push({p: profit, floor, goal});
    }
    return {end: "Unfinished", path};
  };
  const all = D.dates.map((_, i) => attempt(i)), svg = $("#sim"), strip = $("#strip"), input = $("#start"); input.max = N - 1;
  let at = Math.floor(N * .62), shown = 1, play;
  const draw = () => {
    const w = svg.clientWidth, h = svg.clientHeight, {path, end} = all[at], top = Math.max(3300, ...path.map(s => Math.max(s.p, s.goal))) * 1.08, y = v => h - 4 - (v + 2300) / (top + 2300) * (h - 8);
    const count = Math.max(1, path.length - 1), x = i => i / count * (w - 12), upto = shown * count, whole = Math.floor(upto), pts = path.slice(0, whole + 1).map((s, i) => [x(i), y(s.p)]);
    if (whole < count) { const a = path[whole], b = path[whole + 1]; pts.push([x(upto), y(a.p + (b.p - a.p) * (upto - whole))]); }
    const stair = key => path.map((s, i) => `${i ? `H${x(i).toFixed(1)}V` : "M0 "}${y(s[key]).toFixed(1)}`).join(""), tail = pts.at(-1);
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svg.innerHTML = `<path d="${stair("floor")}V${h}H0Z" fill="var(--red)" fill-opacity=".28"/><path d="${stair("floor")}" fill="none" stroke="var(--red)" stroke-width="2"/><path d="${stair("goal")}" fill="none" stroke="#fff" stroke-width="2"/><line x1="0" x2="${w}" y1="${y(0)}" y2="${y(0)}" stroke="var(--faint)"/>
      ${text(0, y(path[0].goal) - 10, "Target, $3,000")}${text(6, h - 10, "Loss limit, follows your best balance")}
      <path d="${pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join("")}" fill="none" stroke="#fff" stroke-width="4" stroke-linejoin="round"/><circle cx="${tail[0]}" cy="${tail[1]}" r="8" fill="${shown === 1 && end === "Failed" ? "var(--red)" : "#fff"}"/>`;
  };
  const band = () => { const c = strip.getContext("2d"), r = devicePixelRatio || 1, w = strip.clientWidth, h = strip.clientHeight; strip.width = w * r; strip.height = h * r; c.scale(r, r); all.forEach((a, i) => { c.fillStyle = {Passed: "#fff", Failed: "#ff4a2e", Unfinished: "#555"}[a.end]; c.fillRect(i / N * w, 0, w / N + .6, h); }); };
  const words = done => { const {end, path} = all[at], days = path.length - 1, many = `${days} trading day${days > 1 ? "s" : ""}`; $("#simDate").textContent = `Started ${day(D.dates[at])}`; $("#simResult").textContent = done ? end : "…"; $("#simResult").className = done && end === "Failed" ? "loss" : "";
    $("#simText").textContent = !done ? "" : {Passed: `Made ${cash(path.at(-1).p)} in ${many}.`, Failed: `Hit the loss limit after ${many}.`, Unfinished: "The data runs out before it finishes."}[end]; };
  const go = (i, move) => { play?.stop(); at = i; input.value = i; if (!move) { shown = 1; words(true); draw(); return; } shown = 0; words(false); play = tween(0, 1, 2.4, v => { shown = v; draw(); }, "linear", () => { shown = 1; words(true); draw(); }); };
  input.oninput = () => go(+input.value); strip.onclick = e => go(clamp(Math.floor(e.offsetX / strip.clientWidth * N), 0, N - 1), true); $("#random").onclick = () => go(Math.floor(Math.random() * N), true);
  $("#tally").textContent = `${pct(D.stats.chosen.early.passRate)} of finished attempts passed on the days used to choose, and ${pct(D.stats.chosen.later.passRate)} on the later days.`;
  go(at); onSize(svg, draw); onSize(strip, band); whenSeen(svg, () => go(at, true));
}

$("#costs").textContent = `At ${D.costs[1].cents} cents, the $${D.costs[0].later.toLocaleString("en-US")} from the later days becomes ${cash(D.costs[1].later)}.`;
$("#luck").textContent = (D.luck * 100).toFixed(1) + "%"; $("#chance").textContent = (D.random * 100).toFixed(1) + "%";
$("#tools tbody").innerHTML = [["scikit-learn", "All seven models. Made for small tables of data like this."], ["NumPy", "Averaging the models and the luck checks."], ["Alpaca API", "Free price history and paper trading."], ["exchange-calendars", "Holidays and early closes."], ["pytest", "Tests, including a fake broker."], ["Motion", "The animation on this page. The charts are hand-written SVG and canvas."]].map(r => `<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join("");
}
