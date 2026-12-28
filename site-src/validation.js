/* LISQM: the comparison charts of a metric's results page (validation/<metric>.html), and the filter of its tables
   of values. Plain SVG drawn from the numbers in <script type="application/json" id="run-data">; the tables on the
   page hold the same numbers, so nothing here is needed to read them. No library, no request, no cookie.

   Two views, chosen above the chart:
   - the median of all (or one implementation) against every implementation: one row per implementation, a mark
     per sound sample at its difference in per cent (of the median, or of the mean of the two values);
   - one implementation against another: the difference of the second from the first sample by sample, in per cent
     of their mean, and their values plotted against each other (the line is y = x).
   Levels (quantities in dB) are compared by their difference in dB instead, on linear axes.
   Marks are coloured and shaped by the class of the sample: what it is, not where it comes from. A sound that is
   not stationary is drawn hollow for a stationary quantity; a sample outside the range of the method is named in
   its tooltip and in the tables. Text is set with textContent only. */
(function () {
  'use strict';

  // ------------------------------------------------------------------------------------------ the tables of values

  // Every value, one quantity at a time: a link to a row or to a quantity opens its box; the filter keeps the rows
  // whose sample matches the text (and, if asked, those with a marked difference), with the headings of their
  // classes and categories.
  function openTarget() {
    var id = decodeURIComponent(location.hash.slice(1));
    var target = id && document.getElementById(id);
    var box = target && target.closest ? target.closest('details') : null;
    if (box && !box.open) {
      box.open = true;
      target.scrollIntoView({ block: 'start' });
    }
  }
  window.addEventListener('hashchange', openTarget);
  openTarget();

  var filter = document.querySelector('.values-filter');
  if (filter) {
    var needle = filter.querySelector('[name=text]');
    var only = filter.querySelector('[name=marked]');
    var apply = function () {
      var want = needle.value.trim().toLowerCase();
      Array.prototype.slice.call(document.querySelectorAll('details.values tbody')).forEach(function (body) {
        var classRow = null, catRow = null, classShown = false, catShown = false;
        var close = function (row, shown) { if (row) row.classList.toggle('filtered-out', !shown); };
        Array.prototype.slice.call(body.rows).forEach(function (row) {
          if (row.classList.contains('class-row')) {
            close(catRow, catShown); close(classRow, classShown);
            classRow = row; catRow = null; classShown = catShown = false;
            return;
          }
          if (row.classList.contains('group-row')) {
            close(catRow, catShown);
            catRow = row; catShown = false;
            return;
          }
          var show = (!want || row.cells[0].textContent.toLowerCase().indexOf(want) >= 0)
            && (!only || !only.checked || row.hasAttribute('data-marked'));
          row.classList.toggle('filtered-out', !show);
          if (show) classShown = catShown = true;
        });
        close(catRow, catShown); close(classRow, classShown);
      });
    };
    needle.addEventListener('input', apply);
    if (only) only.addEventListener('change', apply);
    filter.hidden = false;
  }

  // ------------------------------------------------------------------------------------------ the charts

  var source = document.getElementById('run-data');
  var box = document.getElementById('compare-chart');
  var form = document.querySelector('.compare-controls');
  if (!source || !box || !form || !window.JSON || !document.createElementNS) return;

  var data = JSON.parse(source.textContent);
  var NS = 'http://www.w3.org/2000/svg';
  var MEDIAN = '';
  var MARKS = data.marks || [1, 5], FLOORS = data.floors || [0.01, 0.1], DB_MARKS = data.db || [0.1, 1];
  var groupIndex = {}, groupMark = {};  // the lane of a class of samples on this page, and its mark on every page
  data.groups.forEach(function (g, n) { groupIndex[g.id] = n; groupMark[g.id] = g.mark; });
  var lanes = Math.max(1, Math.min(4, data.groups.length));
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
  var flagKey = document.querySelector('.chart-legend .flag-key');
  var GAP = 28;  // between the two charts of a pair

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
      return all.length > 1 ? median(all) : null;
    }
    return row.hasOwnProperty(who) ? row[who] : null;
  }

  // The unit of the differences of a quantity: per cent or, for a level, that of the quantity.
  function unitOf(q) {
    return quantity[q].level ? quantity[q].unit : '%';
  }

  // The difference of b from a: in per cent of the median when a is the median, else of the mean of the two (so
  // that a pair has one difference, whichever way round), as on the rest of the page. Equal values: 0, also two
  // zeros. Another value than 0 against a median (or a mean) of 0: infinite, counted and marked but not drawn. Of
  // a level, the difference in its unit.
  function difference(a, b, x, unit) {
    if (a === b) return 0;
    if (unit !== '%') return b - a;
    var of = x === MEDIAN ? a : (a + b) / 2;
    return of ? 100 * (b - a) / of : (b > a ? Infinity : -Infinity);
  }

  // The sentence that says how many differences are not drawn (empty for none).
  function notDrawn(n, x) {
    if (!n) return '';
    return ' Not drawn: ' + n + (n === 1 ? ' value' : ' values') + ' where the '
      + (x === MEDIAN ? 'median' : 'mean of the two') + ' is 0.';
  }

  // The sentence that says how many differences are drawn past the end of the axis (empty for none).
  function beyond(n) {
    return n ? ' ' + n + (n === 1 ? ' value' : ' values') + ' above +' + TOP + '\u00a0%, past the dashed line.' : '';
  }

  // How strongly a difference is marked: 0, 1 or 2 (from MARKS and FLOORS in the unit, as the tables; an infinite
  // difference by FLOORS alone); of a level from DB_MARKS, compared to 9 decimals.
  function level(d, gap, unit) {
    var g = Math.abs(gap), a = Math.abs(d);
    if (unit !== '%') {
      a = Math.round(a * 1e9) / 1e9;
      return a >= DB_MARKS[1] ? 2 : a >= DB_MARKS[0] ? 1 : 0;
    }
    return a >= MARKS[1] && g >= FLOORS[1] ? 2 : a >= MARKS[0] && g >= FLOORS[0] ? 1 : 0;
  }

  function flagged(s, q) {
    return !!(quantity[q].stationary && s.moving);
  }

  function name(who) {
    return who === MEDIAN ? 'the median of all' : runner[who].name + ' ' + runner[who].version;
  }

  // A value to four significant digits, as in the tables (fmt_value in scripts/pmi/describe.py): rounded in decimal
  // from the number to 10 significant digits, a final 5 to the even digit. A level has two decimals.
  function fmtValue(x, isLevel) {
    if (isLevel) return (x <= -0.005 ? '−' : '') + Math.abs(x).toFixed(2);
    if (x === 0) return '0';
    var parts = Math.abs(x).toExponential(9).split('e');
    var all = parts[0].replace('.', ''), e = +parts[1];
    var decimals = Math.max(0, 3 - e), keep = decimals + e + 1;
    while (all.length <= keep) all += '0';
    var rest = +('0.' + all.slice(keep)), n = +all.slice(0, keep);
    if (rest > 0.5 || (rest === 0.5 && n % 2)) n += 1;
    if (decimals && n === 10000) { n = 1000; decimals -= 1; }  // 0.99996 to 1.000, not 1.0000
    var text = String(n);
    while (text.length <= decimals) text = '0' + text;
    var point = text.length - decimals;
    return (x < 0 ? '-' : '') + text.slice(0, point) + (decimals ? '.' + text.slice(point) : '');
  }

  function fmtDiff(d, sign, unit) {
    if (!isFinite(d)) return '—';
    if (unit && unit !== '%') {
      return (sign === false || Math.abs(d) < 0.005 ? '' : d > 0 ? '+' : '−')
        + Math.abs(d).toFixed(2) + '\u00a0' + unit;
    }
    if (Math.abs(d) < 0.005) return '0.00\u00a0%';
    var size = Math.abs(d).toFixed(2), before = sign === false ? '' : d > 0 ? '+' : '−';
    if (Math.abs(d) > 10000) return 'over ' + before + '10,000\u00a0%';
    // From 100 % without decimals, and with a comma between the thousands.
    return before + (+size >= 100 ? Math.abs(d).toFixed(0).replace(/\B(?=\d{3}$)/, ',') : size) + '\u00a0%';
  }

  // The largest of these differences ({s: sample, a and b: the values, d: difference}, in the order of the samples),
  // as the tables take it (summed in scripts/pmi/validation.py): those from 1 % that are not marked, between values
  // too close in the unit, are left out unless there are no others (`close`). Sizes are compared to 9 decimals; of
  // the largest size the one farthest apart in the unit counts, else the first, with the number of samples of that
  // size (`ties`) and whether they lie on both sides (`both`).
  function largest(list, unit) {
    var told = list.filter(function (p) {
      return unit !== '%' || Math.abs(p.d) < MARKS[0] || level(p.d, p.b - p.a, unit) > 0;
    });
    var close = !told.length, best = null, size = -1, up = false, down = false;
    (close ? list : told).forEach(function (p) {
      var a = Math.round(Math.abs(p.d) * 1e9);
      if (a < size) return;
      if (a > size) { size = a; best = { p: p, ties: 0, close: close }; up = down = false; }
      if (Math.abs(p.b - p.a) > Math.abs(best.p.b - best.p.a)) best.p = p;
      best.ties += 1;
      up = up || p.d > 0;
      down = down || p.d < 0;
    });
    if (best) best.both = up && down;
    return best;
  }

  function fmtLargest(w, unit) {
    return w.both && Math.abs(w.p.d) >= 0.005 ? '±' + fmtDiff(w.p.d, false, unit) : fmtDiff(w.p.d, true, unit);
  }

  // Who found nothing in a sample ("no tone"), and the frequency of the tone that a value belongs to.
  function nothing(q, sample, who) {
    return (((data.absent || {})[q] || {})[sample] || []).indexOf(who) >= 0;
  }

  function told(q, sample, who, x) {
    var f = (((data.frequency || {})[q] || {})[sample] || {})[who];
    return name(who).replace(/^the m/, 'M') + ': ' + fmtValue(x, quantity[q].level)
      + (quantity[q].unit ? ' ' + quantity[q].unit : '') + (f === undefined ? '' : ' at ' + f.toFixed(0) + ' Hz');
  }

  // The sentence that says in how many samples only one of the two finds a tone (empty for none).
  function oneSided(n, q) {
    if (!n) return '';
    var thing = quantity[q].none.replace(/^no /, '');
    return ' In ' + n + (n === 1 ? ' more sample' : ' more samples') + ' only one of the two finds '
      + (/^[aeiou]/.test(thing) ? 'an ' : 'a ') + thing + '.';
  }

  function largestSample(w) {
    var more = w.ties - 1;
    return w.p.s.title + (more ? ' and ' + more + (more === 1 ? ' more sample' : ' more samples') : '');
  }

  function fmtTick(t, step) {
    var digits = 0;  // as many decimals as the step has (5, 2.5, 0.05)
    while (digits < 3 && Math.abs(step * Math.pow(10, digits) - Math.round(step * Math.pow(10, digits))) > 1e-6) digits++;
    if (Math.abs(t) < step / 1000) return '0';
    return (t > 0 ? '+' : '−') + Math.abs(t).toFixed(digits);
  }

  function why(s, q) {
    if (s.outside) return 'Outside the range of the method';
    if (quantity[q].stationary && s.moving) return 'Not a stationary sound';
    return '';
  }

  // ------------------------------------------------------------------------------------------ scales

  // A range for differences fitted to the data, never narrower than twice the band (±2 % or ±0.2 dB) so that the band
  // shows on every quantity, with round ticks (about one per `room` pixels).
  function diffScale(lo, hi, length, room, near) {
    lo = Math.min(lo, -2 * near);
    hi = Math.max(hi, 2 * near);
    var want = Math.max(3, Math.floor(length / (room || 80)));
    // Steps of 1, 2, 2.5 and 5 in every decade, from half the band on: the first that gives no more ticks than there
    // is room for.
    var step = 0.5 * near;
    for (var e = near < 1 ? -2 : -1; (hi - lo) / step > want; e++) {
      for (var i = 0; i < 4 && (hi - lo) / step > want; i++) {
        var next = [1, 2, 2.5, 5][i] * Math.pow(10, e);
        if (next > step) step = next;
      }
    }
    lo = step * Math.floor(lo / step - 1e-9);
    hi = step * Math.ceil(hi / step + 1e-9);
    var ticks = [];
    for (var t = lo; t <= hi + step / 2; t += step) ticks.push(Math.round(t / step) * step);
    return { lo: lo, hi: hi, ticks: ticks, step: step };
  }

  // A range for values: logarithmic when they span more than a factor of 4, with ticks at 1, 2 and 5 per decade; of
  // levels always linear.
  function valueScale(values, isLevel) {
    var lo = Math.min.apply(null, values), hi = Math.max.apply(null, values);
    var log = !isLevel && lo > 0 && hi / lo > 4;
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
    return { lo: lo, hi: hi, log: log, ticks: ticks, step: step };
  }

  // Differences from the median have no upper end (a value of ten times the median is at +900 %), and one of them would
  // press all the others together: the axis ends at +100 %, and the larger ones are drawn past its end, in a strip of
  // their own from a to b, in the order of their sizes (`past`: their place there). Returns how many they are.
  var TOP = 100;
  function past(points, a, b) {
    var far = points.filter(function (p) { return p.d > TOP; }).sort(function (p, q) { return p.d - q.d; });
    far.forEach(function (p, n) { p.past = far.length > 1 ? a + (b - a) * n / (far.length - 1) : (a + b) / 2; });
    return far.length;
  }

  // The ticks of a logarithmic axis whose labels fit side by side on `length` pixels (about 7 px a character): at 1, 2
  // and 5 of every decade, else at 1 of every decade, of every second one, and so on.
  function logTicks(scale, length, fmt) {
    if (!scale.log) return scale.ticks;
    var map = mapper(scale, 0, length), found = scale.ticks;
    var clear = function (ticks) {
      return ticks.every(function (t, n) {
        return !n || map(t) - map(ticks[n - 1]) >= 3.5 * (fmt(t).length + fmt(ticks[n - 1]).length) + 2;
      });
    };
    for (var every = 1; !clear(found) && every < 9; every++) {
      var next = scale.ticks.filter(function (t) {
        var e = Math.round(Math.log10(t));
        return Math.abs(t / Math.pow(10, e) - 1) < 1e-9 && e % every === 0;
      });
      if (next.length < 2) break;
      found = next;
    }
    return found;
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

  // A sample's mark: its class's colour and shape (hollow when flagged).
  function mark(parent, x, y, s, q) {
    var n = groupMark.hasOwnProperty(s.group) ? groupMark[s.group] : 3;
    var cls = 'pt g' + (n + 1) + (flagged(s, q) ? ' flagged' : '');
    if (n === 0) return el('circle', { cx: x, cy: y, r: 3.6, 'class': cls }, parent);
    if (n === 1) return el('path', { d: 'M' + x + ' ' + (y - 4.6) + 'l4.6 4.6l-4.6 4.6l-4.6-4.6z', 'class': cls }, parent);
    if (n === 2) return el('path', { d: 'M' + x + ' ' + (y - 4.6) + 'l4.4 7.8h-8.8z', 'class': cls }, parent);
    return el('rect', { x: x - 3.3, y: y - 3.3, width: 6.6, height: 6.6, 'class': cls }, parent);
  }

  function svg(width, height, label) {
    return el('svg', { width: width, height: height, viewBox: '0 0 ' + width + ' ' + height, role: 'img',
                       'aria-label': label, 'class': 'chart' });
  }

  // The tooltip: the nearest mark within 14 px of the pointer. A mouse shows it on hover; a touch shows it until
  // the next touch elsewhere.
  var ring = null;
  function hide() {
    tip.hidden = true;
    if (ring) { ring.remove(); ring = null; }
  }
  document.addEventListener('pointerdown', function (evt) {
    if (!box.contains(evt.target)) hide();
  });

  function hover(s, points) {
    function show(evt) {
      var r = s.getBoundingClientRect();
      var px = evt.clientX - r.left, py = evt.clientY - r.top;
      var best = null, bestD = 14 * 14;
      points.forEach(function (p) {
        var d = (p.x - px) * (p.x - px) + (p.y - py) * (p.y - py);
        if (d <= bestD) { best = p; bestD = d; }
      });
      if (!best) { hide(); return; }
      if (ring) ring.remove();
      ring = el('circle', { cx: best.x, cy: best.y, r: 8, 'class': 'pt-ring' }, s);
      tip.textContent = '';
      best.lines.forEach(function (line, n) {
        if (!line) return;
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
    s.addEventListener('pointermove', function (evt) { if (evt.pointerType !== 'touch') show(evt); });
    s.addEventListener('pointerdown', show);
    s.addEventListener('pointerleave', function (evt) { if (evt.pointerType !== 'touch') hide(); });
  }

  function xAxis(s, scale, map, y, x0, x1, title, fmt) {
    var g = el('g', { 'class': 'axis' }, s);
    el('line', { x1: x0, x2: x1, y1: y, y2: y, 'class': 'axis-line' }, g);
    logTicks(scale, x1 - x0, fmt).forEach(function (t) {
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

  // The band within 1 % or 0.1 dB (grey: it is no tolerance), with its edges, across [y0, y1] or, `across`, [x0, x1].
  function band(s, map, a, b, near, across) {
    var g = el('g', { 'class': 'grid' }, s);
    var p = map(-near), q = map(near);
    if (across) {
      el('rect', { x: a, y: Math.min(p, q), width: b - a, height: Math.abs(p - q), 'class': 'band' }, g);
      [p, q].forEach(function (v) { el('line', { x1: a, x2: b, y1: v, y2: v, 'class': 'band-edge' }, g); });
    } else {
      el('rect', { x: Math.min(p, q), y: a, width: Math.abs(q - p), height: b - a, 'class': 'band' }, g);
      [p, q].forEach(function (v) { el('line', { x1: v, x2: v, y1: a, y2: b, 'class': 'band-edge' }, g); });
    }
    return g;
  }

  // ------------------------------------------------------------------------------------------ the views

  // The median (or one implementation) against every implementation: a row per implementation, a lane per class
  // of samples, the names in a gutter on the left and the number of marked samples on the right.
  function strip(q, x) {
    var unit = quantity[q].unit, by = unitOf(q), near = by === '%' ? MARKS[0] : DB_MARKS[0];
    var rows = [], lo = 0, hi = 0, worst = null, flags = 0, left0 = 0;
    data.runners.forEach(function (r) {
      if (r.id === x) return;
      var dots = [], count = 0, n = 0;
      data.samples.forEach(function (s) {
        var a = value(q, s.id, x), b = value(q, s.id, r.id);
        if (a === null || b === null) return;
        var d = difference(a, b, x, by);
        var lv = level(d, b - a, by);
        n += 1;
        count += lv > 0;
        if (!isFinite(d)) { left0 += 1; return; }
        lo = Math.min(lo, d); hi = Math.max(hi, d);
        flags += flagged(s, q);
        var p = { s: s, a: a, b: b, d: d, k: r.id };
        dots.push(p);
      });
      var w = largest(dots, by);
      if (w && (!worst || worst.close && !w.close
                || worst.close === w.close && Math.abs(w.p.d) - Math.abs(worst.p.d) > 1e-9)) worst = w;
      rows.push({ k: r.id, dots: dots, count: count, n: n });
    });
    // The gutter is as wide as the longest name of an implementation (about 7.4 px a character), up to 0.28 of the
    // width; a name that needs more takes the line above the marks, as every name does on a narrow screen.
    var LETTER = 7.4, W = Math.max(280, box.clientWidth), left = 8;
    var longest = rows.reduce(function (m, row) { return Math.max(m, runner[row.k].name.length); }, 0);
    var need = Math.ceil(longest * LETTER) + 14;
    var wide = W >= 640 && need <= Math.max(0.28 * W, Math.min(190, 0.22 * W));
    // The labels of the ticks need more room where the differences have many digits: between the ticks, and on a
    // narrow screen at the right edge, where the last label ends.
    var over = 0;
    if (x === MEDIAN && by === '%' && hi > TOP) {
      rows.forEach(function (row) { over += past(row.dots, 0, 0); });
      hi = TOP * 0.9999;
    }
    if (x === MEDIAN && by === '%') lo = Math.max(lo, -TOP * 0.9999);  // no value lies more than 100 % below the median
    var digits = String(Math.round(Math.max(-lo, hi))).length;
    var gutter = wide ? Math.max(Math.min(190, Math.round(W * 0.22)), need) : 0;
    var end = over ? (wide ? 44 : 32) : 0;  // the strip for the differences above the end of the axis
    var right = (wide ? 120 : Math.max(14, 4 * digits + 6)) + end;
    var counted = function (row) {
      return row.n ? (row.count ? row.count + ' of ' + row.n + ' marked' : 'none marked') : '';
    };
    // The lines of a row's name: with the version where it fits; on a narrow screen with the count, or above it.
    var fits = function (s, room) { return s.length * LETTER <= room; };
    var labels = function (row) {
      var full = name(row.k), short = runner[row.k].name;
      if (wide) return fits(full, gutter - 4) ? [full] : [short, runner[row.k].version];
      var one = full + (counted(row) ? ' · ' + counted(row) : '');
      return fits(one, W - left) ? [one] : [fits(full, W - left) ? full : short, counted(row)];
    };
    var two = !wide && rows.some(function (row) { return labels(row).length > 1; });
    var lane = 11, head = wide ? 0 : two ? 36 : 20, rowH = head + 12 + lanes * lane + 6, top = 18;
    var x0 = left + gutter, x1 = W - right;
    var scale = diffScale(lo, hi, x1 - x0, Math.max(wide ? 80 : 60, 8 * (digits + 1) + 16), near);
    var H = top + rows.length * rowH + 44;
    var s = svg(W, H, 'Differences of ' + quantity[q].name + ' from ' + name(x) + ', by implementation');
    var map = mapper(scale, x0, x1);
    band(s, map, top, top + rows.length * rowH, near);
    text(s, (map(-near) + map(near)) / 2, top - 6, '±' + near + ' ' + by
         + (x === MEDIAN ? (by === '%' ? ' of the median' : '') + ' (not a tolerance)' : ''), 'band-label', 'middle');
    var gGrid = el('g', { 'class': 'grid' }, s);
    scale.ticks.forEach(function (t) {
      if (Math.abs(Math.abs(t) - near) < 1e-9) return;
      el('line', { x1: map(t), x2: map(t), y1: top, y2: top + rows.length * rowH,
                   'class': Math.abs(t) < scale.step / 1000 ? 'zero' : 'gridline' }, gGrid);
    });
    if (over) {
      el('line', { x1: x1 + 4, x2: x1 + 4, y1: top, y2: top + rows.length * rowH, 'class': 'past-line' }, gGrid);
      text(s, x1 + 4 + end / 2, top - 6, 'over +' + TOP + '\u00a0%', 'band-label', 'middle');
    }
    var points = [];
    rows.forEach(function (row, n) {
      var y0 = top + n * rowH;
      if (n) el('line', { x1: left, x2: W - 8, y1: y0, y2: y0, 'class': 'row-rule' }, s);
      var label = labels(row), mid = y0 + 12 + (lanes * lane) / 2 + 4;
      label.forEach(function (line, k) {
        var y = wide ? mid + (label.length > 1 ? 16 * k - 8 : 0) : y0 + head - 5 - 16 * (label.length - 1 - k);
        text(s, left, y, line, k ? 'row-count' : 'row-label');
      });
      if (wide && counted(row)) text(s, W - 8, mid, counted(row), 'row-count', 'end');
      if (!row.dots.length) text(s, x0 + 4, y0 + head + 12 + lane, row.n ? 'not drawn' : 'no value', 'row-none');
      if (over) past(row.dots, x1 + 12, x1 + end - 4);
      row.dots.forEach(function (p) {
        var gi = groupIndex.hasOwnProperty(p.s.group) ? Math.min(groupIndex[p.s.group], lanes - 1) : lanes - 1;
        var px = p.past || map(p.d), py = y0 + head + 12 + gi * lane + lane / 2;
        p.x = px; p.y = py;
        mark(s, px, py, p.s, q);
        points.push({ x: px, y: py, lines: [
          p.s.title,
          p.s.category,
          why(p.s, q),
          told(q, p.s.id, row.k, p.b),
          x === MEDIAN ? 'Median of all: ' + fmtValue(p.a, quantity[q].level) + ' ' + unit : told(q, p.s.id, x, p.a),
          'Difference: ' + fmtDiff(p.d, true, by)
        ] });
      });
    });
    // The largest difference, named on the chart when it reaches the stronger mark in per cent: with its sample above the
    // mark or, on a narrow screen and past the end of the axis, only the difference beside it. `fit` keeps the first
    // of these labels that covers no mark, or none: the text above the chart says the same.
    if (worst && Math.abs(worst.p.d) >= (by === '%' ? MARKS : DB_MARKS)[1]) {
      var at = worst.p, toLeft = at.x > (x0 + x1) / 2, anchor = toLeft ? 'end' : 'start';
      if (wide && !at.past) {
        var lx = at.x + (toLeft ? -10 : 10), ly = at.y - 14, named = el('g', { 'class': 'largest' }, s);
        el('line', { x1: at.x + (toLeft ? -4 : 4), y1: at.y - 3, x2: lx, y2: ly + 3, 'class': 'extreme-line' }, named);
        text(named, lx + (toLeft ? -3 : 3), ly, largestSample(worst) + ': ' + fmtLargest(worst, by), 'extreme', anchor);
      }
      text(el('g', { 'class': 'largest' }, s), (at.past ? x1 + 4 : at.x) + (toLeft ? -7 : 7), at.y + 4,
           fmtLargest(worst, by), 'extreme', anchor);
    }
    s.marks = points;
    xAxis(s, scale, map, top + rows.length * rowH, x0, x1,
          'Difference from ' + name(x)
          + (by !== '%' ? ' (' + by + ')' : x === MEDIAN ? ' (%)' : ' (% of the mean of the two)'),
          function (t) { return fmtTick(t, scale.step); });
    hover(s, points);
    if (flagKey) flagKey.hidden = !flags;
    summary.textContent = quantity[q].name + (unit ? ' (' + unit + ')' : '') + ': each mark is one sound sample, at the '
      + 'difference of an implementation’s value from ' + name(x)
      + (by !== '%' ? '.' : x === MEDIAN ? ', in per cent of the median.' : ', in per cent of the mean of the two values.')
      + (worst ? ' Largest: ' + name(worst.p.k) + ', ' + fmtLargest(worst, by) + ' (' + largestSample(worst) + ').'
         : '')
      + beyond(over) + notDrawn(left0, x);
    return [s];
  }

  // One implementation against another: the difference sample by sample (in per cent of the mean of the two
  // values) first, then the values against each other.
  function pair(q, x, y) {
    var unit = quantity[q].unit, by = unitOf(q), near = by === '%' ? MARKS[0] : DB_MARKS[0];
    var pts = [], all = [], flags = 0, marked = 0, one = 0;
    data.samples.forEach(function (s) {
      var a = value(q, s.id, x), b = value(q, s.id, y);
      one += a !== null && nothing(q, s.id, y) || b !== null && nothing(q, s.id, x) ? 1 : 0;
      if (a === null || b === null) return;
      var d = difference(a, b, x, by);
      all.push(d);
      marked += level(d, b - a, by) > 0;
      if (!isFinite(d)) return;
      flags += flagged(s, q);
      pts.push({ s: s, a: a, b: b, d: d, mean: (a + b) / 2 });
    });
    if (flagKey) flagKey.hidden = !flags;
    if (!pts.length) {
      summary.textContent = (all.length ? 'No difference to draw.' + notDrawn(all.length, x)
                                        : 'No sample has a value from both.') + (x === MEDIAN ? '' : oneSided(one, q));
      return [];
    }
    var W = Math.max(280, box.clientWidth);
    var wide = W >= 640;
    var m = { l: 62, r: 12, t: 26, b: 50 };
    var side = Math.min(wide ? Math.floor((W - GAP) * 0.36) : W, 360);
    var main = wide ? W - side - GAP - 1 : W;
    var plot = side - m.l - m.r, plotH = plot;
    var per = by !== '%' ? 'in ' + (by || 'its unit')
      : x === MEDIAN ? 'in per cent of the median' : 'in per cent of the mean of the two';
    var lines = function (p) {
      return [p.s.title, p.s.category, why(p.s, q), told(q, p.s.id, x, p.a), told(q, p.s.id, y, p.b),
              'Difference: ' + fmtDiff(p.d, true, by)];
    };
    // Two zeros have no place on a logarithmic axis: they are counted, and drawn only where the axes are linear.
    var scaleOf = function (list) {
      return valueScale(list.map(function (p) { return p.a; }).concat(list.map(function (p) { return p.b; })),
                        quantity[q].level);
    };
    var positive = pts.filter(function (p) { return p.a !== 0 || p.b !== 0; });
    var vs = scaleOf(positive.length ? positive : pts);
    if (!vs.log) vs = scaleOf(pts);
    var drawn = vs.log ? positive : pts, zeros = pts.length - drawn.length;
    // Tick labels: two digits on a logarithmic axis, else as many decimals as the step has (0, 0.5, 1).
    var fmtV = function (t) {
      return vs.log ? String(+t.toPrecision(2))
                    : String(+t.toFixed(Math.max(0, -Math.floor(Math.log10(vs.step) + 1e-9))));
    };

    // The difference of y from x, against the mean of the two values.
    var lo = Math.min.apply(null, pts.map(function (p) { return p.d; }));
    var hi = Math.max.apply(null, pts.map(function (p) { return p.d; }));
    var over = x === MEDIAN && by === '%' ? past(pts, 0, 0) : 0;
    var end = over ? 34 : 0;
    if (x === MEDIAN && by === '%') lo = Math.max(lo, -TOP * 0.9999);
    var ds = diffScale(lo, over ? TOP * 0.9999 : hi, plotH - end, 40, near);
    var s1 = svg(main, plotH + m.t + m.b, 'Difference of ' + name(y) + ' from ' + name(x) + ', ' + quantity[q].name);
    var w1 = main - m.l - m.r;
    var nx = mapper(vs, m.l, m.l + w1), ny = mapper({ lo: ds.lo, hi: ds.hi }, m.t + plotH, m.t + end);
    // The title without the names, which are in the controls above, where it would be wider than the chart (about 7 px
    // a character).
    var title = 'Difference of ' + name(y) + ' from ' + name(x) + ', ' + per;
    text(s1, m.l, 14, title.length * 7 > main - 4 ? 'Difference, ' + per : title, 'chart-title');
    band(s1, ny, m.l, m.l + w1, near, true);
    var g1 = el('g', { 'class': 'grid' }, s1);
    ds.ticks.forEach(function (t) {
      if (Math.abs(Math.abs(t) - near) < 1e-9) return;
      el('line', { x1: m.l, x2: m.l + w1, y1: ny(t), y2: ny(t),
                   'class': Math.abs(t) < ds.step / 1000 ? 'zero' : 'gridline' }, g1);
    });
    if (over) {
      el('line', { x1: m.l, x2: m.l + w1, y1: m.t + end - 4, y2: m.t + end - 4, 'class': 'past-line' }, g1);
      text(s1, m.l + w1, m.t + 6, 'over +' + TOP + '\u00a0%', 'band-label', 'end');
    }
    if (over) past(drawn, m.t + end - 10, m.t + 4);
    var p1 = [];
    drawn.forEach(function (p) {
      var px = nx(p.mean), py = p.past || ny(p.d);
      mark(s1, px, py, p.s, q);
      p1.push({ x: px, y: py, lines: lines(p) });
    });
    xAxis(s1, vs, nx, m.t + plotH, m.l, m.l + w1, (x === MEDIAN ? 'Mean of ' + name(y) + ' and the median'
          : 'Mean of the two') + (unit ? ' (' + unit + ')' : ''), fmtV);
    yAxis(s1, ds, ny, m.l, m.t, m.t + plotH, 'Difference' + (by ? ' (' + by + ')' : ''),
          function (t) { return fmtTick(t, ds.step); });
    hover(s1, p1);

    // The values against each other, with the line y = x.
    var s2 = svg(side, plot + m.t + m.b, name(y) + ' against ' + name(x) + ', ' + quantity[q].name);
    var mx = mapper(vs, m.l, m.l + plot), my = mapper(vs, m.t + plot, m.t);
    var both = { lo: vs.lo, hi: vs.hi, log: vs.log, step: vs.step, ticks: logTicks(vs, plot, fmtV) };
    text(s2, m.l, 14, 'The values' + (unit ? ' (' + unit + ')' : ''), 'chart-title');
    var g2 = el('g', { 'class': 'grid' }, s2);
    both.ticks.forEach(function (t) {
      el('line', { x1: mx(t), x2: mx(t), y1: m.t, y2: m.t + plot, 'class': 'gridline' }, g2);
      el('line', { x1: m.l, x2: m.l + plot, y1: my(t), y2: my(t), 'class': 'gridline' }, g2);
    });
    el('line', { x1: mx(vs.lo), y1: my(vs.lo), x2: mx(vs.hi), y2: my(vs.hi), 'class': 'diagonal' }, s2);
    var p2 = [];
    drawn.forEach(function (p) {
      var px = mx(p.a), py = my(p.b);
      mark(s2, px, py, p.s, q);
      p2.push({ x: px, y: py, lines: lines(p) });
    });
    xAxis(s2, both, mx, m.t + plot, m.l, m.l + plot, name(x), fmtV);
    yAxis(s2, both, my, m.l, m.t, m.t + plot, name(y), fmtV);
    hover(s2, p2);

    var worst = largest(pts, by);
    summary.textContent = quantity[q].name + (unit ? ' (' + unit + ')' : '') + ', ' + all.length + ' sound samples: ' + name(y)
      + ' differs from ' + name(x) + ' typically by ' + fmtDiff(median(all), true, by)
      + ', at most by ' + fmtLargest(worst, by) + ' (' + largestSample(worst) + ')'
      + (by === '%' ? ', ' + per : '') + '; '
      + (marked ? marked + (marked === 1 ? ' sample' : ' samples') + ' marked.' : 'no sample marked.')
      + (x === MEDIAN ? '' : oneSided(one, q)) + beyond(over) + notDrawn(all.length - pts.length, x)
      + (zeros ? ' Not on the logarithmic axes: ' + zeros + (zeros === 1 ? ' sample' : ' samples')
         + ' where both values are 0.' : '');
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

  // A label that reaches over the edge of its chart (the band's, a tick's or the largest difference's, where the
  // mark is at the edge) is moved in; of the labels of the largest difference, the first that covers no mark is kept.
  // Measured once the chart is on the page.
  function fit(c) {
    var W = +c.getAttribute('width');
    Array.prototype.slice.call(c.querySelectorAll('text')).forEach(function (t) {
      if (t.hasAttribute('transform')) return;
      var b;
      try { b = t.getBBox(); } catch (e) { return; }
      if (!b.width || b.width > W - 2) return;
      var shift = b.x < 1 ? 1 - b.x : b.x + b.width > W - 1 ? W - 1 - b.x - b.width : 0;
      if (shift) t.setAttribute('x', +t.getAttribute('x') + shift);
    });
    var kept = false;
    Array.prototype.slice.call(c.querySelectorAll('.largest')).forEach(function (g) {
      var b = g.lastChild.getBBox();
      kept = kept || !c.marks.some(function (p) {
        return p.x > b.x - 3 && p.x < b.x + b.width + 3 && p.y > b.y - 1 && p.y < b.y + b.height + 1;
      }) && g;
      if (kept !== g) g.remove();
    });
  }

  function draw() {
    hide();
    Array.prototype.slice.call(box.querySelectorAll('svg')).forEach(function (s) { s.remove(); });
    var charts = selY.value === 'all' ? strip(selQ.value, selX.value) : pair(selQ.value, selX.value, selY.value);
    box.classList.toggle('pair', selY.value !== 'all');
    charts.forEach(function (c) { box.insertBefore(c, tip); fit(c); });
  }

  // A pair in the summary tables opens here.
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
