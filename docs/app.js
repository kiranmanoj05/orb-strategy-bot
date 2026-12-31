/* Numbers come from data.js, written by `orb site`. No libraries: the two scenes
   are canvases redrawn from the scroll position, so scrolling back rewinds them. */
{
const D = window.ORB, $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches, N = D.dates.length, CUT = D.cut, RED = "#ff4a2e", GREEN = "#35d07f", UP = "#17a55f", DOWN = "#c4281a";
const MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
const cash = (v, d = 0) => (v < 0 ? "-$" : "$") + Math.abs(v).toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d});
const day = s => { const [y, m, d] = s.split("-"); return `${+d} ${MONTHS[m - 1]} ${y}`; };
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v)), mix = (a, b, t) => a + (b - a) * t, pct = v => Math.round(v * 100) + "%";
const span = (p, a, b) => clamp((p - a) / (b - a)), soft = t => t * t * (3 - 2 * t), ease = (p, a, b) => soft(span(p, a, b));
const running = list => { let t = 0; return list.map(v => t += v); };
if (calm) document.documentElement.classList.add("still");

function sized(canvas) {
  const w = canvas.clientWidth, h = canvas.clientHeight, r = Math.min(2, devicePixelRatio || 1), W = Math.round(w * r), H = Math.round(h * r);
  if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
  const c = canvas.getContext("2d"); c.setTransform(r, 0, 0, r, 0, 0); c.clearRect(0, 0, w, h); c.globalAlpha = 1; return {c, w, h, r};
}
function captions(scene, p) {
  for (const el of scene.words) {
    const a = +el.dataset.in, b = +el.dataset.out, enter = ease(p, a, a + .015), leave = ease(p, b, b + .015);
    el.style.opacity = enter * (1 - leave); el.style.transform = `translateY(${(1 - enter) * 70 - leave * 70}px) scale(${1 + leave * .06})`; el.style.visibility = enter * (1 - leave) ? "visible" : "hidden";
  }
}

/* Scene one: a trade, every trade, the total, the sort, the catch */
const film = (() => {
  const price = [50, 53, 49, 55, 52, 56, 53, 51, 54, 52, 55, 60, 62, 59, 63, 67, 65, 70, 74, 72, 77, 75, 81, 85, 83, 88, 86, 92, 96, 94, 99], wick = i => 1.2 + (i * 7 % 5) * .45;
  const trades = D.trades.map(([i]) => ({i, pnl: D.chosen[i], later: i >= CUT})), n = trades.length, bot = running(D.chosen), low = Math.min(...bot), high = Math.max(...bot), big = Math.max(...D.chosen);
  [...trades].sort((a, b) => a.pnl - b.pnl).forEach((t, i) => t.rank = i);
  const later = trades.filter(t => t.later).sort((a, b) => a.pnl - b.pnl), L = later.length; later.forEach((t, i) => { t.place = i; t.best = L - 1 - i; });
  const TOP = 20, star = trades.filter(t => t.i > N * .3 && t.i < N * .6).reduce((a, b) => b.pnl > a.pnl ? b : a);
  const total = later.reduce((s, t) => s + t.pnl, 0), money = $("#money"), when = $("#when"), left = $("#left"), without = $("#without");

  function candles(c, w, h, p, x1, zero, amp) {
    const a = span(p, .02, .25), done = ease(p, .245, .262), fold = ease(p, .285, .335); if (fold === 1) return;
    const at = a < .3 ? mix(4.99, 5, a / .3) : a < .5 ? mix(5, 11.99, (a - .3) / .2) : a < .62 ? mix(11.99, 13, (a - .5) / .12) : mix(13, 30.99, (a - .62) / .38);
    const gap = w / 33, X = i => gap * (i + 1), Y = v => h * .93 - (v - 44) / 57 * h * .62;
    // The camera starts close on the opening range, moves to the breakout, then pulls back.
    const near = 1 - ease(a, .08, .3), brk = ease(a, .3, .48) * (1 - ease(a, .6, .8)), tall = h > w, zoom = 1 + near * (tall ? 4.2 : 2.6) + brk * (tall ? 2.2 : 1.1), fx = mix(mix(w / 2, X(2), near), X(11), brk), fy = mix(mix(h / 2, Y(52), near), Y(57), brk), tx = mix(w / 2, w * .5, near), ty = mix(h / 2, h * .68, Math.max(near, brk));
    c.save(); c.globalAlpha = 1 - ease(fold, .75, 1);
    c.translate(x1, zero); c.scale(mix(1, .004, fold), mix(1, star.pnl / big * amp / (h * .62), fold)); c.translate(mix(0, -w / 2, fold) - x1 * (1 - fold), mix(-zero, -h * .93, fold));
    c.translate(tx, ty); c.scale(zoom, zoom); c.translate(-fx, -fy);
    const top = Y(57.2), base = Y(47.2), line = 1.5 / zoom, open = ease(a, .06, .2);
    c.fillStyle = `rgba(255,255,255,${.13 * open})`; c.fillRect(X(0) - gap / 2, top, gap * 5, base - top);
    c.fillStyle = `rgba(255,255,255,${.45 * open})`; c.fillRect(X(0) - gap / 2, top, w * open, line); c.fillRect(X(0) - gap / 2, base, w * open, line);
    const stop = ease(a, .56, .66); if (stop) { c.fillStyle = RED; c.fillRect(X(12), Y(52.2) - line, (X(Math.max(13, at)) - X(12)) * stop, line * 2); }
    const word = (text, x, y, align) => { c.font = `600 ${(w > 800 ? 18 : 14) / zoom}px Archivo,sans-serif`; c.textAlign = align; c.fillText(text, x, y); };
    if (stop) { c.globalAlpha = stop * (1 - ease(fold, 0, .3)); word("Stop", X(12), Y(52.2) + (w > 800 ? 24 : 19) / zoom, "left"); }
    if (done) {
      const x = X(30) + gap * .75, y = Y(price[30]); c.globalAlpha = done * (1 - ease(fold, 0, .3));
      c.fillStyle = "#fff"; c.fillRect(x - 1, Y(47.2), 2, (Y(103) - Y(47.2)) * done); word("Close", x, Y(103) - 10, "right");
      c.fillStyle = GREEN; c.beginPath(); c.arc(x, y, (w > 800 ? 10 : 7) * done, 0, 7); c.fill();
    }
    c.globalAlpha = 1 - ease(fold, .75, 1);
    for (let i = 0; i <= Math.min(30, Math.floor(at)); i++) {
      const o = i ? price[i - 1] : 51, e = i === Math.floor(at) ? soft(clamp((at - i) * 1.2)) : 1, v = mix(o, price[i], e), hi = Math.max(o, v), lo = Math.min(o, v);
      c.strokeStyle = c.fillStyle = i === 11 ? GREEN : "#fff"; c.lineWidth = 2 / Math.sqrt(zoom);
      c.beginPath(); c.moveTo(X(i), Y(hi + wick(i) * e)); c.lineTo(X(i), Y(lo - wick(i + 2) * e)); c.stroke();
      const y = Y(hi), t = Math.max(1, Y(lo) - y); if (v >= o) { if (i !== 11) c.fillStyle = "#000"; c.fillRect(X(i) - gap * .34, y, gap * .68, t); c.strokeRect(X(i) - gap * .34, y, gap * .68, t); } else c.fillRect(X(i) - gap * .34, y, gap * .68, t);
    }
    c.restore();
  }
  function draw(canvas, p) {
    const {c, w, h} = sized(canvas), small = ease(p, .4, .45) * (1 - ease(p, .66, .71)), sort = ease(p, .67, .75), only = ease(p, .775, .835), take = span(p, .85, .97);
    const zero = mix(h * .86, h * .93, small), amp = mix(h * .56, h * .2, small), q = ease(p, .42, .64), end = q * (N - 1), one = X => X * w;
    const x1 = one(star.i / N); candles(c, w, h, p, x1, zero, amp);
    const ripple = span(p, .3, .4), counting = small * (p < .66 ? 1 : 0);
    if (ripple) for (const t of trades) {
      const date = t.i / N, show = t === star ? ease(p, .315, .335) : soft(clamp(ripple * 2.2 - Math.abs(date - star.i / N) * 1.9)); if (!show) continue;
      let x = mix(date, t.rank / n, sort), wide = w / n, alpha = 1, lift = 0;
      if (t.later) { x = mix(x, t.place / L, only); wide = mix(wide, w / L, only); if (t.best < TOP) { const go = soft(clamp(take * 1.7 - t.best / TOP * .7)); lift = go * h * 1.1; alpha = 1 - go * .6; } } else alpha = 1 - only;
      if (!alpha) continue;
      if (counting && t.i > end) alpha *= 1 - .72 * small;
      c.globalAlpha = alpha; c.fillStyle = t.pnl > 0 ? GREEN : RED; const y = -t.pnl / big * amp * show, body = Math.max(.8, wide * mix(.72, 1.06, sort));
      c.fillRect(x * w, (y < 0 ? zero + y : zero) - lift, body, Math.max(1, Math.abs(y)));
    }
    c.globalAlpha = 1;
    const fade = ease(p, .41, .44) * (1 - ease(p, .655, .685));
    if (fade) {
      const x = i => i / N * w * .97, y = v => h * .68 - (v - low) / (high - low) * h * (w > h ? .5 : .34), last = Math.floor(end), f = end - last, value = mix(bot[last], bot[Math.min(N - 1, last + 1)], f);
      c.globalAlpha = fade; c.beginPath(); for (let i = 0; i <= last; i++) c.lineTo(x(i), y(bot[i])); c.lineTo(x(end), y(value)); c.strokeStyle = "#fff"; c.lineWidth = w > 800 ? 5 : 3.5; c.lineJoin = "round"; c.stroke();
      c.fillStyle = GREEN; c.beginPath(); c.arc(x(end), y(value), w > 800 ? 11 : 8, 0, 7); c.fill(); c.globalAlpha = 1;
      money.textContent = cash(value); when.textContent = day(D.dates[last]);
    }
    const gone = later.filter(t => t.best < TOP && take * 1.7 - t.best / TOP * .7 > .5), sum = total - gone.reduce((s, t) => s + t.pnl, 0);
    left.textContent = cash(sum); left.className = sum < 0 ? "red" : "green"; without.textContent = gone.length ? `After Oct 2024, without its ${gone.length} best trade${gone.length > 1 ? "s" : ""}` : "After Oct 2024";
  }
  return {el: $("#top"), draw, still: .64};
})();

/* Scene two: seven models, then the bot */
const cast = (() => {
  const names = Object.keys(D.curves).filter(m => m !== D.best.model), bot = D.curves[D.best.model], all = [...names.map(m => D.curves[m]), bot], low = Math.min(...all.flat()), high = Math.max(...all.flat()), count = bot.length - 1;
  function draw(canvas, p) {
    const {c, w, h} = sized(canvas), wide = w > 820, size = wide ? 17 : 13, right = wide ? 210 : 140, x = i => i / count * (w - right), top = h * (w > h ? .3 : .36), y = v => h * .93 - (v - low) / (high - low) * (h * .93 - top);
    const a = ease(p, .02, .46), b = ease(p, .54, .9), dim = 1 - .72 * ease(p, .5, .62);
    const line = (list, t) => { const end = t * count, k = Math.floor(end), v = mix(list[k], list[Math.min(count, k + 1)], end - k); c.beginPath(); for (let i = 0; i <= k; i++) c.lineTo(x(i), y(list[i])); c.lineTo(x(end), y(v)); c.stroke(); return [x(end), y(v)]; };
    c.lineJoin = "round"; c.font = `500 ${size}px Archivo,sans-serif`; c.strokeStyle = c.fillStyle = "#fff"; c.globalAlpha = dim; c.lineWidth = wide ? 2 : 1.5;
    const tips = names.map(m => [m, ...line(D.curves[m], a)]).sort((m, k) => m[2] - k[2]); let last = -99;
    for (const t of tips) { t[3] = Math.max(t[2], last + size * 1.35); last = t[3]; }
    const spill = Math.max(0, last - h * .97); for (const [m, tx, , ty] of tips) c.fillText(m[0].toUpperCase() + m.slice(1), tx + 12, ty - spill + size * .35);
    if (b) { c.globalAlpha = 1; c.strokeStyle = c.fillStyle = GREEN; c.lineWidth = wide ? 7 : 5; const [tx, ty] = line(bot, b); c.beginPath(); c.arc(tx, ty, wide ? 11 : 8, 0, 7); c.fill(); }
  }
  return {el: $("#models"), draw, still: 1};
})();

/* Scroll: each scene follows its own progress with a little weight */
{
  const scenes = [film, cast].map(s => ({...s, canvas: s.el.querySelector("canvas"), words: [...s.el.querySelectorAll("[data-in]")], now: null})), board = $("main"), name = $("#name"), about = $("#about"), words = [];
  about.querySelectorAll("p").forEach(p => { p.innerHTML = p.textContent.split(" ").map(w => `<span>${w}</span>`).join(" "); words.push(...p.children); });
  let dirty = true, prior = performance.now();
  const frame = time => {
    const pull = 1 - Math.exp(-(time - prior) / 90); prior = time; let moving = false;
    if (dirty || scenes.some(s => s.busy)) {
      for (const s of scenes) {
        const box = s.el.getBoundingClientRect(), goal = calm ? s.still : clamp(-box.top / (box.height - innerHeight)), before = s.now;
        s.now = before === null || calm || Math.abs(goal - before) < .0002 ? goal : mix(before, goal, pull); s.busy = s.now !== goal; moving ||= s.busy;
        if (box.bottom > 0 && box.top < innerHeight && (s.now !== before || dirty)) { s.draw(s.canvas, s.now); captions(s, s.now); }
      }
      if (!calm) {
        const t = ease(1 - board.getBoundingClientRect().top / innerHeight, 0, 1); board.style.transform = t < 1 ? `scale(${mix(.86, 1, t)})` : ""; board.style.borderRadius = t < 1 ? `${mix(48, 0, t)}px` : "";
        const box = about.getBoundingClientRect(), read = clamp((innerHeight * .8 - box.top) / box.height) * 1.15 * words.length;
        if (box.bottom > 0 && box.top < innerHeight) words.forEach((w, i) => w.style.opacity = mix(.22, 1, clamp((read - i) / 12)));
        const f = ease(1 - $("footer").getBoundingClientRect().top / innerHeight, .1, 1); name.style.transform = `translateX(${mix(38, 0, f)}vw)`;
      }
      dirty = false;
    }
    requestAnimationFrame(frame);
  };
  const wake = () => dirty = true; addEventListener("scroll", wake, {passive: true}); addEventListener("resize", wake); document.fonts?.ready.then(wake); requestAnimationFrame(frame);
}

/* Dashboard */
const WEEK = {all: [1, 2, 3, 4, 5], mwf: [1, 3, 5], tth: [2, 4]}, weekday = D.dates.map(d => new Date(d + "T12:00Z").getUTCDay()), kept = (list, days) => list.map((v, i) => WEEK[days].includes(weekday[i]) ? v : 0);
let refreshChallenge;
const tip = $("#tip"), hide = () => tip.hidden = true; addEventListener("scroll", hide, {passive: true});
const say = (words, x, y) => { tip.textContent = words; tip.hidden = false; tip.style.transform = `translate(${clamp(x + 12, 8, innerWidth - tip.offsetWidth - 8)}px,${Math.max(8, y - 44)}px)`; };
const seen = el => { const o = new IntersectionObserver(e => { if (e[0].isIntersecting) { el.classList.add("seen"); o.disconnect(); } }, {threshold: .2}); o.observe(el); };
const tabs = (id, change) => $$(id + " button").forEach((b, i, all) => b.onclick = () => { all.forEach(o => o.setAttribute("aria-pressed", o === b)); change(b.dataset.v); });
function count(from, to, ms, draw, done) { let id; if (calm || document.hidden) { draw(to); done?.(); return () => {}; } const t0 = performance.now(), step = t => { const k = clamp((t - t0) / ms); draw(mix(from, to, k)); k < 1 ? id = requestAnimationFrame(step) : done?.(); }; id = requestAnimationFrame(step); return () => cancelAnimationFrame(id); }
{
  const rows = [["Simulated profit", s => s.net, cash], ["Trades", s => s.trades, v => Math.round(v)], ["Trades won", s => s.winRate, pct], ["Worst drop", s => s.drop, cash], ["Challenges passed", s => s.passRate, pct]], old = rows.map(() => 0); let part = "later", days = "all";
  $("#strategy").innerHTML = [["Market", D.symbol, "One trade a day"], ["Range", `First ${D.best.range} minutes`, "From 9:30 New York"], ["Entry", "Breakout before 11:00", "Long or short"], ["Filter", "Seven models", "Average expects a profit"], ["Stop", D.best.stop === "midpoint" ? "Middle of range" : "Far side of range", `${cash(D.risk)} at risk`], ["Exit", "5 min before close", "Or at 10R"]].map(r => `<div><dt>${r[0]}</dt><dd>${r[1]}<small>${r[2]}</small></dd></div>`).join("");
  $("#stats").innerHTML = rows.map(r => `<div><dt>${r[0]}</dt><dd></dd></div>`).join("");
  const show = () => { $$("#stats dd").forEach((el, i) => { const to = rows[i][1](D.days[days][part]), a = old[i]; old[i] = to; count(0, 1, 700, t => el.textContent = rows[i][2](mix(a, to, 1 - (1 - t) ** 3))); });
    $("#targets tbody").innerHTML = D.targets.map(t => { const s = t.days[days][part]; return `<tr${t.used ? ' class="used"' : ""}><td>1:${t.target}${t.used ? " (used)" : ""}</td><td>${s.trades}</td><td>${pct(s.winRate)}</td><td class="${s.net < 0 ? "loss" : "gain"}">${cash(s.net)}</td></tr>`; }).join(""); };
  const monthly = list => { const sums = {}; D.dates.forEach((d, i) => { const k = d.slice(0, 7); sums[k] = (sums[k] || 0) + list[i]; }); return sums; }, sums = monthly(D.chosen);
  const sizes = Object.values(sums).map(Math.abs).sort((a, b) => a - b), limit = sizes[Math.floor(sizes.length * .92)], grid = $("#months"); let i = 0;
  grid.innerHTML = `<span class="h"></span>${MONTHS.map(m => `<span class="h">${m[0]}</span>`).join("")}` + [...new Set(D.dates.map(d => d.slice(0, 4)))].map(y => `<span class="y">${y}</span>` + MONTHS.map((m, k) => { return `<span class="m" data-k="${y}-${String(k + 1).padStart(2, "0")}" data-name="${m} ${y}" style="--i:${i++}"></span>`; }).join("")).join("");
  const paint = () => { const sums = monthly(kept(D.chosen, days)); $$("#months .m").forEach(c => { const v = sums[c.dataset.k]; c.dataset.tip = `${c.dataset.name}  ${cash(v)}`; c.style.backgroundColor = v ? `color-mix(in srgb,${v > 0 ? UP : DOWN} ${Math.round(16 + 84 * Math.min(1, Math.abs(v) / limit))}%,#fff)` : "#f1f1f1"; }); };
  grid.onpointermove = grid.onpointerdown = e => { const t = e.target.dataset?.tip; t ? say(t, e.clientX, e.clientY) : hide(); }; grid.onpointerleave = hide;
  seen(grid); tabs("#period", v => { part = v; show(); }); tabs("#week", v => { days = v; show(); paint(); refreshChallenge(v); }); paint(); show();
}
{
  const names = Object.keys(D.models).sort((a, b) => (b === D.best.model) - (a === D.best.model));
  $("#rows").innerHTML = names.map(m => `<div class="row"><span>${m === D.best.model ? "Average of all" : m[0].toUpperCase() + m.slice(1)}</span><div class="plot"><i></i><em></em></div></div>`).join("");
  const show = k => $$("#rows .plot").forEach((el, i) => { const v = D.models[names[i]][k].later, few = v.trades < 50; el.style.setProperty("--v", few ? 0 : clamp(v.average / 70)); el.querySelector("em").textContent = few ? "5 trades" : cash(v.average); });
  tabs("#keep", show); show(0); seen($("#rows"));
  const s = D.stats.chosen.later, best = D.chosen.slice(CUT).sort((a, b) => b - a).slice(0, 20).reduce((a, b) => a + b, 0), was = `Instead of ${cash(s.net)}`;
  $("#doubts").innerHTML = [["Without its 20 best trades", cash(s.net - best), was], ["If trading costs doubled", cash(D.costs[1].later), was], ["Likely range for the average trade", `${cash(Math.round(s.low))} to ${cash(Math.round(s.high))}`, "So it could be making nothing"], ["Days traded live", "0", "Only tested on past prices"]].map(r => `<div><dt>${r[0]}</dt><dd>${r[1]}<small>${r[2]}</small></dd></div>`).join("");
}

/* Prop firm challenge, the same rules as src/orb/challenge.py */
{
  const RULE = {target: 3000, loss: 2000, daily: 1000, best: .55};
  let pnls = D.chosen, worsts = D.worst; const attempt = start => {
    let profit = 0, top = 0, floor = -RULE.loss; const path = [{p: 0, floor, goal: RULE.target}];
    for (let i = start; i < N; i++) {
      let pnl = pnls[i], worst = worsts[i];
      if (worst <= -RULE.daily) pnl = worst = -RULE.daily;
      if (profit + worst <= floor) { path.push({p: floor, floor, goal: path.at(-1).goal}); return {end: "Failed", path}; }
      profit += pnl; top = Math.max(top, pnl); const goal = Math.max(RULE.target, top / RULE.best);
      if (profit >= goal) { path.push({p: profit, floor, goal}); return {end: "Passed", path}; }
      floor = Math.min(0, Math.max(floor, profit - RULE.loss)); path.push({p: profit, floor, goal});
    }
    return {end: "Unfinished", path};
  };
  let all = D.dates.map((_, i) => attempt(i)); const svg = $("#sim"), strip = $("#strip"), input = $("#start"); input.max = N - 1; let at = Math.floor(N * .78), shown = 1, stop;
  const draw = () => {
    const w = svg.clientWidth, h = svg.clientHeight, {path, end} = all[at], top = Math.max(3300, ...path.map(s => Math.max(s.p, s.goal))), y = v => h - 2 - (v + 2200) / (top + 2200) * (h - 26), many = Math.max(1, path.length - 1), x = i => i / many * (w - 10);
    const upto = shown * many, k = Math.floor(upto), pts = path.slice(0, k + 1).map((s, i) => [x(i), y(s.p)]); if (k < many) pts.push([x(upto), y(mix(path[k].p, path[k + 1].p, upto - k))]);
    const stair = key => path.map((s, i) => `${i ? `H${x(i).toFixed(1)}V` : "M0 "}${y(s[key]).toFixed(1)}`).join(""), tail = pts.at(-1);
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`); svg.innerHTML = `<path d="${stair("floor")}V${h}H0Z" fill="${DOWN}" fill-opacity=".14"/><path d="${stair("floor")}" fill="none" stroke="${DOWN}" stroke-width="2"/><path d="${stair("goal")}" fill="none" stroke="#111" stroke-width="1.5"/><g font-size="14" stroke="#fff" stroke-width="4" paint-order="stroke"><text x="0" y="${y(Math.max(...path.map(s => s.goal))) - 7}">Target</text><text x="${w - 10}" y="${h - 8}" text-anchor="end" stroke="none">Loss limit</text></g>
      <path d="${pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join("")}" fill="none" stroke="#111" stroke-width="3.5" stroke-linejoin="round"/><circle cx="${tail[0]}" cy="${tail[1]}" r="7" fill="${end === "Failed" ? DOWN : end === "Passed" ? UP : "#111"}"/>`;
  };
  const band = () => { const {c, w, h} = sized(strip); all.forEach((a, i) => { c.fillStyle = {Passed: UP, Failed: DOWN, Unfinished: "#ccc"}[a.end]; c.fillRect(i / N * w, 0, w / N + .6, h); }); };
  const go = (i, play) => { stop?.(); at = +i; const {end, path} = all[at], days = path.length - 1; $("#result").textContent = end; $("#result").style.color = end === "Failed" ? DOWN : end === "Passed" ? "#0b7d45" : ""; $("#detail").textContent = `${day(D.dates[at])}, ${days} day${days > 1 ? "s" : ""}`;
    if (play) stop = count(0, 1, 1600, v => { shown = v; draw(); }); else { shown = 1; draw(); } };
  refreshChallenge = days => { pnls = kept(D.chosen, days); worsts = kept(D.worst, days); all = D.dates.map((_, i) => attempt(i)); band(); go(at, true); };
  input.value = at; input.oninput = () => go(input.value); new ResizeObserver(() => { draw(); band(); }).observe(svg);
  go(at); const o = new IntersectionObserver(e => { if (e[0].isIntersecting) { o.disconnect(); go(at, true); } }, {threshold: .5}); o.observe(svg);
}
}
