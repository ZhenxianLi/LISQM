/* LISQM: the comparison charts of a metric's results page (validation/<metric>.html).
   Plain SVG drawn from the numbers in <script type="application/json" id="run-data">; the tables further down the
   page hold the same numbers, so nothing here is needed to read them. No library, no request, no cookie.

   Two views, chosen above the chart:
   - one implementation (or the median of all) against all the others: one row per other implementation, a dot
     per sound sample at its difference in per cent;
   - one implementation against another: their values plotted against each other (the line is y = x), and the
     difference of the second from the first, sample by sample.
   Dots are coloured and shaped by the class of the sample: what it is, not where it comes from. Text is set with textContent only. */
(function () {
  'use strict';
  var source = document.getElementById('run-data');
  var box = document.getElementById('compare-chart');
  var form = document.querySelector('.compare-controls');
  if (!source || !box || !form || !window.JSON || !document.createElementNS) return;

  var data = JSON.parse(source.textContent);
  var NS = 'http://www.w3.org/2000/svg';
  var MEDIAN = '';
  var SHAPES = ['circle', 'diamond', 'triangle', 'square'];
  var groupIndex = {};
  data.groups.forEach(function (g, n) { groupIndex[g.id] = n; });
  var runner = {};
  data.runners.forEach(function (r) { runner[r.id] = r; });
  var quantity = {};
  data.quantities.forEach(function (q) { quantity[q.id] = q; });

  var selQ = form.querySelector('[name=q]');
  var selX = form.querySelector('[name=x]');
  var selY = form.querySelector('[name=y]');
  var summary = document.getElementById('compare-summary');
  var tip = document.createElement('div');
  tip.className = 'chart-tip';
  tip.hidden = true;
  box.appendChild(tip);
  form.hidden = false;
  box.hidden = false;
  var legend = document.querySelector('.chart-legend');
  if (legend) legend.hidden = false;
  var bandKey = document.querySelector('.chart-legend .band-key');
  var GAP = 28;  // between the two charts of a pair, as in style.css

  // ------------------------------------------------------------------------------------------ numbers

  function median(values) {
    var v = values.slice().sort(function (a, b) { return a - b; });
    var n = v.length;
    return n % 2 ? v[(n - 1) / 2] : (v[n / 2 - 1] + v[n / 2]) / 2;
  }

  // The value of one implementation (or of the median of all) for a sample, or null.
  function value(q, sample, who) {
    var row = (data.values[q] || {})[sample];
    if (!row) return null;
    if (who === MEDIAN) {
      var all = Object.keys(row).map(function (k) { return row[k]; });
      return all.length ? median(all) : null;
    }
    return row.hasOwnProperty(who) ? row[who] : null;
  }

  function name(who) {
    return who === MEDIAN ? 'the median of all' : runner[who].name + ' ' + runner[who].version;
  }

  function fmtValue(x) {
    if (x === 0) return '0';
    var digits = Math.max(0, 3 - Math.floor(Math.log10(Math.abs(x))));
    return x.toFixed(digits);
  }

  function fmtDiff(d) {
    if (Math.abs(d) < 0.005) return '0.00 %';
    return (d > 0 ? '+' : '−') + Math.abs(d).toFixed(2) + ' %';
  }

  function fmtTick(t, step) {
    var digits = step >= 1 ? 0 : step >= 0.1 ? 1 : 2;
    if (Math.abs(t) < step / 1000) return '0';
    return (t > 0 ? '+' : '−') + Math.abs(t).toFixed(digits);
  }

  // ------------------------------------------------------------------------------------------ scales

  // A symmetric range around 0 for differences, with round ticks (at most `perSide` on each side of 0).
  function diffScale(maxAbs, perSide) {
    var steps = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100];
    var want = Math.max(maxAbs * 1.1, 0.05);
    var step = steps[steps.length - 1];
    for (var i = 0; i < steps.length; i++) {
      if (want / steps[i] <= (perSide || 4)) { step = steps[i]; break; }
    }
    var top = step * Math.ceil(want / step);
    var ticks = [];
    for (var t = -top; t <= top + step / 2; t += step) ticks.push(Math.round(t / step) * step);
    return { lo: -top, hi: top, ticks: ticks, step: step };
  }

  // A range for values: logarithmic when they span more than a factor of 4, with ticks at 1, 2 and 5 per decade.
  function valueScale(values) {
    var lo = Math.min.apply(null, values), hi = Math.max.apply(null, values);
    var log = lo > 0 && hi / lo > 4;
    var ticks = [];
    if (log) {
      lo /= 1.15; hi *= 1.15;
      for (var e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++) {
        [1, 2, 5].forEach(function (m) {
          var t = m * Math.pow(10, e);
          if (t >= lo && t <= hi) ticks.push(t);
        });
      }
    } else {
      var pad = (hi - lo) * 0.08 || Math.abs(hi) * 0.1 || 1;
      lo -= pad; hi += pad;
      var raw = (hi - lo) / 5, mag = Math.pow(10, Math.floor(Math.log10(raw)));
      var step = [1, 2, 5, 10].map(function (m) { return m * mag; }).filter(function (s) { return s >= raw; })[0];
      for (var t = Math.ceil(lo / step) * step; t <= hi; t += step) ticks.push(Math.round(t / step) * step);
    }
    return { lo: lo, hi: hi, log: log, ticks: ticks };
  }

  function mapper(scale, a, b) {
    if (scale.log) {
      var l0 = Math.log(scale.lo), l1 = Math.log(scale.hi);
      return function (v) { return a + (Math.log(v) - l0) / (l1 - l0) * (b - a); };
    }
    return function (v) { return a + (v - scale.lo) / (scale.hi - scale.lo) * (b - a); };
  }

  // ------------------------------------------------------------------------------------------ drawing

  function el(tag, attrs, parent) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) if (attrs.hasOwnProperty(k)) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  function text(parent, x, y, content, cls, anchor) {
    var t = el('text', { x: x, y: y, 'class': cls || '', 'text-anchor': anchor || 'start' }, parent);
    t.textContent = content;
    return t;
  }

  // A sample's mark: its group's colour and shape, with a ring of the page colour so that overlapping marks stay
  // apart (at least 9 px across).
  function mark(parent, x, y, group) {
    var n = groupIndex.hasOwnProperty(group) ? Math.min(groupIndex[group], 3) : 3;
    var shape = SHAPES[n] || 'square';
    var cls = 'pt g' + (n + 1);
    if (shape === 'circle') return el('circle', { cx: x, cy: y, r: 4.6, 'class': cls }, parent);
    if (shape === 'diamond') {
      return el('path', { d: 'M' + x + ' ' + (y - 6) + 'l6 6l-6 6l-6-6z', 'class': cls }, parent);
    }
    if (shape === 'triangle') {
      return el('path', { d: 'M' + x + ' ' + (y - 6) + 'l5.6 10h-11.2z', 'class': cls }, parent);
    }
    return el('rect', { x: x - 4.5, y: y - 4.5, width: 9, height: 9, 'class': cls }, parent);
  }

  function svg(width, height, label) {
    var s = el('svg', { width: width, height: height, viewBox: '0 0 ' + width + ' ' + height, role: 'img',
                        'aria-label': label, 'class': 'chart' });
    return s;
  }

  // Points that the pointer can reach: the nearest within 14 px shows its tooltip.
  function hover(s, points) {
    var ring = null;
    function show(evt) {
      var r = s.getBoundingClientRect();
      var px = evt.clientX - r.left, py = evt.clientY - r.top;
      var best = null, bestD = 14 * 14;
      points.forEach(function (p) {
        var d = (p.x - px) * (p.x - px) + (p.y - py) * (p.y - py);
        if (d <= bestD) { best = p; bestD = d; }
      });
      if (ring) { ring.remove(); ring = null; }
      if (!best) { tip.hidden = true; return; }
      ring = el('circle', { cx: best.x, cy: best.y, r: 9, 'class': 'pt-ring' }, s);
      tip.textContent = '';
      best.lines.forEach(function (line, n) {
        var div = document.createElement('div');
        div.textContent = line;
        if (n === 0) div.className = 'tip-head';
        tip.appendChild(div);
      });
      tip.hidden = false;
      var b = box.getBoundingClientRect();
      var left = r.left - b.left + best.x + 14, top = r.top - b.top + best.y - 12;
      var w = tip.offsetWidth;
      if (left + w > box.clientWidth) left = Math.max(0, r.left - b.left + best.x - 14 - w);
      tip.style.left = left + 'px';
      tip.style.top = Math.max(0, top) + 'px';
    }
    s.addEventListener('pointermove', show);
    s.addEventListener('pointerdown', show);
    s.addEventListener('pointerleave', function () {
      tip.hidden = true;
      if (ring) { ring.remove(); ring = null; }
    });
  }

  function xAxis(s, scale, map, y, x0, x1, title, fmt) {
    var g = el('g', { 'class': 'axis' }, s);
    el('line', { x1: x0, x2: x1, y1: y, y2: y, 'class': 'axis-line' }, g);
    scale.ticks.forEach(function (t) {
      var x = map(t);
      el('line', { x1: x, x2: x, y1: y, y2: y + 4, 'class': 'axis-line' }, g);
      text(g, x, y + 17, fmt(t), 'tick', 'middle');
    });
    text(g, (x0 + x1) / 2, y + 36, title, 'axis-title', 'middle');
  }

  function yAxis(s, scale, map, x, y0, y1, title, fmt) {
    var g = el('g', { 'class': 'axis' }, s);
    el('line', { x1: x, x2: x, y1: y0, y2: y1, 'class': 'axis-line' }, g);
    scale.ticks.forEach(function (t) {
      var y = map(t);
      el('line', { x1: x - 4, x2: x, y1: y, y2: y, 'class': 'axis-line' }, g);
      text(g, x - 7, y + 4, fmt(t), 'tick', 'end');
    });
    var t = text(g, 0, 0, title, 'axis-title', 'middle');
    t.setAttribute('transform', 'translate(' + (x - 44) + ',' + ((y0 + y1) / 2) + ') rotate(-90)');
  }

  // One implementation (or the median) against every other: a row per other implementation.
  function strip(q, x) {
    var unit = quantity[q].unit;
    var others = data.runners.map(function (r) { return r.id; }).filter(function (k) { return k !== x; });
    var rows = [], maxAbs = 0;
    others.forEach(function (k) {
      var dots = [];
      data.samples.forEach(function (s) {
        var a = value(q, s.id, x), b = value(q, s.id, k);
        if (a === null || b === null || a === 0) return;
        var d = 100 * (b - a) / a;
        maxAbs = Math.max(maxAbs, Math.abs(d));
        dots.push({ s: s, a: a, b: b, d: d });
      });
      rows.push({ k: k, dots: dots });
    });
    var W = Math.max(280, box.clientWidth), rowH = 56, top = 8, left = 8, right = 14;
    var scale = diffScale(maxAbs, W < 560 ? 2 : 4);
    var H = top + rows.length * rowH + 48;
    var s = svg(W, H, 'Differences of ' + quantity[q].name + ' from ' + name(x) + ', by implementation');
    var map = mapper(scale, left, W - right);
    var gGrid = el('g', { 'class': 'grid' }, s);
    if (scale.hi > 1) {  // the band within 1 %
      el('rect', { x: map(-1), y: top, width: map(1) - map(-1), height: rows.length * rowH, 'class': 'band' }, gGrid);
      banded = true;
    }
    scale.ticks.forEach(function (t) {
      el('line', { x1: map(t), x2: map(t), y1: top, y2: top + rows.length * rowH,
                   'class': Math.abs(t) < scale.step / 1000 ? 'zero' : 'gridline' }, gGrid);
    });
    var points = [];
    var offsets = [-10, -3.5, 3.5, 10];
    rows.forEach(function (row, n) {
      var y0 = top + n * rowH;
      if (n) el('line', { x1: left, x2: W - right, y1: y0, y2: y0, 'class': 'row-rule' }, s);
      text(s, left, y0 + 15, name(row.k), 'row-label');
      if (!row.dots.length) text(s, left, y0 + 38, 'no value', 'row-none');
      row.dots.forEach(function (p) {
        var gi = groupIndex.hasOwnProperty(p.s.group) ? groupIndex[p.s.group] : 1;
        var px = map(p.d), py = y0 + 36 + (offsets[gi] || 0);
        mark(s, px, py, p.s.group);
        points.push({ x: px, y: py, lines: [
          p.s.title,
          p.s.category,
          name(row.k) + ': ' + fmtValue(p.b) + ' ' + unit,
          (x === MEDIAN ? 'Median of all' : name(x)) + ': ' + fmtValue(p.a) + ' ' + unit,
          'Difference: ' + fmtDiff(p.d)
        ] });
      });
    });
    xAxis(s, scale, map, top + rows.length * rowH, left, W - right,
          'Difference from ' + name(x) + ' (%)', function (t) { return fmtTick(t, scale.step); });
    hover(s, points);
    var worst = null;
    rows.forEach(function (row) {
      row.dots.forEach(function (p) {
        if (!worst || Math.abs(p.d) > Math.abs(worst.d)) worst = { d: p.d, k: row.k, s: p.s };
      });
    });
    summary.textContent = quantity[q].name + ' (' + unit + '): each dot is one sound sample, placed at the '
      + 'difference of an implementation’s value from ' + name(x) + '.'
      + (worst ? ' Largest: ' + name(worst.k) + ', ' + fmtDiff(worst.d) + ' (' + worst.s.title + ').' : '');
    return [s];
  }

  // One implementation against another: values against values, and the difference sample by sample.
  function pair(q, x, y) {
    var unit = quantity[q].unit;
    var pts = [];
    data.samples.forEach(function (s) {
      var a = value(q, s.id, x), b = value(q, s.id, y);
      if (a === null || b === null || a === 0) return;
      pts.push({ s: s, a: a, b: b, d: 100 * (b - a) / a });
    });
    if (!pts.length) {
      summary.textContent = 'No sample has a value from both.';
      return [];
    }
    // The values in a square on the left, the differences to its right, as tall (one under the other when the
    // page is narrow).
    var W = Math.max(280, box.clientWidth);
    var wide = W >= 640;
    var m = { l: 62, r: 12, t: 10, b: 50 };
    var size = Math.min(wide ? Math.floor((W - GAP) * 0.42) : W, 400);
    var side2 = wide ? W - size - GAP - 1 : W;
    var vs = valueScale(pts.map(function (p) { return p.a; }).concat(pts.map(function (p) { return p.b; })));
    var fmtV = function (t) { return vs.log ? String(+t.toPrecision(2)) : fmtValue(t); };
    var lines = function (p) {
      return [p.s.title, p.s.category, name(x) + ': ' + fmtValue(p.a) + ' ' + unit, name(y) + ': ' + fmtValue(p.b) + ' ' + unit,
              'Difference: ' + fmtDiff(p.d)];
    };

    // Values against values, with the line y = x.
    var plot = size - m.l - m.r;
    var s1 = svg(size, plot + m.t + m.b, name(y) + ' against ' + name(x) + ', ' + quantity[q].name);
    var mx = mapper(vs, m.l, m.l + plot), my = mapper(vs, m.t + plot, m.t);
    var g1 = el('g', { 'class': 'grid' }, s1);
    vs.ticks.forEach(function (t) {
      el('line', { x1: mx(t), x2: mx(t), y1: m.t, y2: m.t + plot, 'class': 'gridline' }, g1);
      el('line', { x1: m.l, x2: m.l + plot, y1: my(t), y2: my(t), 'class': 'gridline' }, g1);
    });
    el('line', { x1: mx(vs.lo), y1: my(vs.lo), x2: mx(vs.hi), y2: my(vs.hi), 'class': 'diagonal' }, s1);
    var p1 = [];
    pts.forEach(function (p) {
      var px = mx(p.a), py = my(p.b);
      mark(s1, px, py, p.s.group);
      p1.push({ x: px, y: py, lines: lines(p) });
    });
    xAxis(s1, vs, mx, m.t + plot, m.l, m.l + plot, name(x) + ' (' + unit + ')', fmtV);
    yAxis(s1, vs, my, m.l, m.t, m.t + plot, name(y) + ' (' + unit + ')', fmtV);
    hover(s1, p1);

    // The difference of y from x, against the value of x.
    var maxAbs = Math.max.apply(null, pts.map(function (p) { return Math.abs(p.d); }));
    var ds = diffScale(maxAbs);
    var s2 = svg(side2, plot + m.t + m.b, 'Difference of ' + name(y) + ' from ' + name(x) + ', ' + quantity[q].name);
    var w2 = side2 - m.l - m.r;
    var nx = mapper(vs, m.l, m.l + w2), ny = mapper({ lo: ds.lo, hi: ds.hi }, m.t + plot, m.t);
    var g2 = el('g', { 'class': 'grid' }, s2);
    if (ds.hi > 1) {
      el('rect', { x: m.l, y: ny(1), width: w2, height: ny(-1) - ny(1), 'class': 'band' }, g2);
      banded = true;
    }
    ds.ticks.forEach(function (t) {
      el('line', { x1: m.l, x2: m.l + w2, y1: ny(t), y2: ny(t),
                   'class': Math.abs(t) < ds.step / 1000 ? 'zero' : 'gridline' }, g2);
    });
    var p2 = [];
    pts.forEach(function (p) {
      var px = nx(p.a), py = ny(p.d);
      mark(s2, px, py, p.s.group);
      p2.push({ x: px, y: py, lines: lines(p) });
    });
    xAxis(s2, vs, nx, m.t + plot, m.l, m.l + w2, name(x) + ' (' + unit + ')', fmtV);
    yAxis(s2, ds, ny, m.l, m.t, m.t + plot, 'Difference (%)', function (t) { return fmtTick(t, ds.step); });
    hover(s2, p2);

    var abs = pts.map(function (p) { return Math.abs(p.d); });
    var worst = pts.reduce(function (w, p) { return Math.abs(p.d) > Math.abs(w.d) ? p : w; });
    summary.textContent = quantity[q].name + ' (' + unit + '), ' + pts.length + ' sound samples: ' + name(y)
      + ' differs from ' + name(x) + ' by ' + fmtDiff(median(abs)).replace('+', '') + ' in the median, '
      + 'at most ' + fmtDiff(worst.d) + ' (' + worst.s.title + '). Left: the values, with the line where they '
      + 'would be equal. Right: the difference, sample by sample.';
    return [s1, s2];
  }

  // ------------------------------------------------------------------------------------------ controls

  function fillY() {
    var x = selX.value, keep = selY.value;
    selY.textContent = '';
    var all = document.createElement('option');
    all.value = 'all';
    all.textContent = x === MEDIAN ? 'every implementation' : 'every other implementation';
    selY.appendChild(all);
    data.runners.forEach(function (r) {
      if (r.id === x) return;
      var o = document.createElement('option');
      o.value = r.id;
      o.textContent = r.name + ' ' + r.version;
      selY.appendChild(o);
    });
    selY.value = keep;
    if (selY.value !== keep) selY.value = 'all';
  }

  var banded = false;

  function draw() {
    tip.hidden = true;
    banded = false;
    Array.prototype.slice.call(box.querySelectorAll('svg')).forEach(function (s) { s.remove(); });
    var charts = selY.value === 'all' ? strip(selQ.value, selX.value) : pair(selQ.value, selX.value, selY.value);
    box.classList.toggle('pair', selY.value !== 'all');
    charts.forEach(function (c) { box.insertBefore(c, tip); });
    if (bandKey) bandKey.hidden = !banded;
  }

  // A difference in the summary tables opens its pair here.
  Array.prototype.slice.call(document.querySelectorAll('table.pairs a[data-x]')).forEach(function (a) {
    a.addEventListener('click', function (evt) {
      evt.preventDefault();
      selQ.value = a.getAttribute('data-q');
      selX.value = a.getAttribute('data-x');
      fillY();
      selY.value = a.getAttribute('data-y');
      draw();
      document.getElementById('compare').scrollIntoView({ block: 'start' });
    });
  });

  selX.addEventListener('change', function () { fillY(); draw(); });
  selY.addEventListener('change', draw);
  selQ.addEventListener('change', draw);
  var width = box.clientWidth;
  window.addEventListener('resize', function () {
    if (box.clientWidth !== width) { width = box.clientWidth; draw(); }
  });
  fillY();
  draw();
})();
