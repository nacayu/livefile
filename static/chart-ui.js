/* Runs in the reader shell. Only enhance nodes in the supplied document. */
(function () {
  'use strict';
  const mounted = new WeakSet();
  const withTips = new WeakSet();

  // Generated content keeps control labels and changing values out of comment offsets.
  function label(node, value) {
    node.dataset.lfLabel = value;
    node.setAttribute('aria-label', value);
  }

  function mountTips(doc) {
    if (withTips.has(doc)) return;
    withTips.add(doc);
    const tip = doc.createElement('div');
    tip.setAttribute('role', 'tooltip');
    tip.className = 'lf-chart-tip';
    tip.hidden = true;
    doc.body.append(tip);
    let active;
    function hide() {
      tip.hidden = true;
      active = null;
    }
    function position() {
      if (!active) return;
      const box = active.getBoundingClientRect();
      const area = active.closest('.lf-chart-scroll').getBoundingClientRect();
      const x = box.left + box.width / 2;
      if (x < area.left || x > area.right || box.bottom < 0 || box.top >= doc.defaultView.innerHeight) return hide();
      const {width, height} = tip.getBoundingClientRect();
      const right = doc.documentElement.clientWidth - width - 6;
      tip.style.left = Math.max(6, Math.min(x - width / 2, right)) + 'px';
      tip.style.top = (box.top >= height + 8 ? box.top - height - 8 : Math.max(6, box.top + 12)) + 'px';
    }
    function show(event) {
      const point = event.target;
      if (!point.matches?.('circle[data-lf-tip], rect[data-lf-tip]') ||
          !mounted.has(point.closest('svg.lf-chart-svg'))) return;
      active = point;
      label(tip, point.dataset.lfTip.slice(0, 512));
      tip.hidden = false;
      position();
    }
    doc.addEventListener('focusin', show);
    doc.addEventListener('focusout', hide);
    doc.addEventListener('click', show);
    doc.addEventListener('pointerover', show);
    doc.addEventListener('pointerout', event => {
      if (event.target === active && event.pointerType !== 'touch') hide();
    });
    doc.addEventListener('pointerdown', hide);
    // Hovering the iframe does not give it keyboard focus.
    const escape = event => { if (event.key === 'Escape') hide(); };
    doc.addEventListener('keydown', escape);
    window.addEventListener('keydown', escape);
    doc.defaultView.addEventListener('pagehide', () => window.removeEventListener('keydown', escape));
    doc.addEventListener('scroll', position, true);
    doc.defaultView.addEventListener('resize', position);
  }

  function toolbar(doc, name) {
    const bar = doc.createElement('div');
    bar.className = 'lf-chart-tools';
    bar.setAttribute('role', 'group');
    bar.setAttribute('aria-label', name);
    const status = doc.createElement('span');
    status.setAttribute('role', 'status');
    bar.append(status);
    function button(text, title, action) {
      const control = doc.createElement('button');
      control.type = 'button';
      control.dataset.lfLabel = text;
      control.title = title;
      control.setAttribute('aria-label', title);
      control.addEventListener('click', action);
      bar.append(control);
      return control;
    }
    return {bar, button, status};
  }

  function mountZoom(svg, legend) {
    const natural = Number(svg.getAttribute('width'));
    if (!(natural > 0 && natural <= 32768)) return;
    let width = natural;
    const scroll = svg.parentElement;
    const {bar, button, status} = toolbar(svg.ownerDocument, '图表缩放');
    if (legend) legend.append(bar);
    else scroll.before(bar);
    const levels = [0.5, 0.75, 1, 1.25, 1.5, 2, 3];
    let current = levels.indexOf(1);
    const less = button('−', '缩小图表', () => zoom(current - 1));
    const more = button('+', '放大图表', () => zoom(current + 1));
    button('复原', '复原图表', () => zoom(levels.indexOf(1), true));
    function zoom(next, reset) {
      const half = scroll.clientWidth / 2;
      const center = Math.min(half, width * levels[current] / 2) + scroll.scrollLeft;
      const scale = levels[next];
      svg.style.width = scale === 1 && width === natural ? '' : width * scale + 'px';
      scroll.scrollLeft = reset ? 0 : center * scale / levels[current] - half;
      current = next;
      less.disabled = next === 0;
      more.disabled = next === levels.length - 1;
      label(status, scale * 100 + '%');
    }
    label(status, '100%');

    // Fit short plots to the column. Compress the spacing between points,
    // keeping the y-axis gutter, label shapes and marker diameters unchanged.
    const min = Number(svg.dataset.lfMinWidth);
    const left = Number(svg.dataset.lfLeft);
    const height = Number(svg.getAttribute('height'));
    if (!(left > 0 && left + 16 < min && min < natural && height > 0 && height <= 32768)) return;
    function fit() {
      const available = scroll.clientWidth;
      if (!available) return;
      const next = Math.max(min, Math.min(available, natural));
      if (next === width) return;
      width = next;
      const inverse = (natural - left - 16) / (width - left - 16);
      svg.setAttribute('preserveAspectRatio', 'none');
      svg.setAttribute('viewBox', [left * (1 - inverse), 0, width * inverse, height].join(' '));
      svg.style.setProperty('--lf-chart-label-scale', inverse);
      svg.style.aspectRatio = width + ' / ' + height;
      zoom(current);
    }
    fit();
    if (window.ResizeObserver) new ResizeObserver(fit).observe(scroll);
  }

  function mountChart(svg) {
    const figure = svg.parentElement.parentElement;
    const legend = figure.querySelector(':scope > .lf-chart-legend');
    const groups = new Map();
    for (const group of svg.querySelectorAll('g[data-lf-series]')) {
      groups.set(group.dataset.lfSeries, group);
    }
    for (const button of figure.querySelectorAll(':scope > .lf-chart-legend > button[data-lf-legend]')) {
      const id = button.dataset.lfLegend;
      const group = groups.get(id);
      if (!/^\d+$/.test(id) || !group) continue;
      button.addEventListener('click', event => {
        if (event.target.closest('[data-reader-comment], [data-reader-mark]')) return;
        const show = group.hasAttribute('aria-hidden');
        if (show) group.removeAttribute('aria-hidden');
        else group.setAttribute('aria-hidden', 'true');
        button.setAttribute('aria-pressed', String(show));
      });
    }
    figure.dataset.lfMounted = '';
    mountZoom(svg, legend);
    mountTips(svg.ownerDocument);
  }

  // Mermaid places each tick relative to its grid, sometimes drawing the same
  // grid twice (top and bottom). Axis labels may be dates, times or free text.
  function translateX(node) {
    const match = /^translate\((-?[\d.]+),\s*-?[\d.]+\)$/.exec(node.getAttribute('transform'));
    return match ? Number(match[1]) : NaN;
  }

  function mountGantt(svg) {
    const grid = svg.querySelector('g.grid');
    const original = svg.getAttribute('viewBox') || '';
    const box = original.trim().split(/[\s,]+/).map(Number);
    const [x, y, width, height] = box;
    if (!grid || box.length !== 4 || !box.every(Number.isFinite) || width <= 0 || height <= 0) return;
    const offset = translateX(grid);
    const ticks = [];
    for (const tick of grid.querySelectorAll('g.tick')) {
      const at = offset + translateX(tick);
      const text = tick.querySelector('text')?.textContent.trim();
      if (!text || !(at >= x && at <= x + width) || (ticks.length && at <= ticks[ticks.length - 1].at)) return;
      ticks.push({at, text: text.slice(0, 64)});
    }
    const last = ticks.length - 1;
    if (last < 2) return;
    const tasks = new Map();
    for (const rect of svg.querySelectorAll('rect.task[id]')) {
      const left = Number(rect.getAttribute('x'));
      const right = left + Number(rect.getAttribute('width'));
      if (right > left) tasks.set(rect.id + '-text', {left, right});
    }
    const captions = [...svg.querySelectorAll('text[id]')].filter(node => tasks.has(node.id));
    const {bar, button, status} = toolbar(svg.ownerDocument, '甘特图时间范围');
    const block = svg.parentElement;
    block.before(bar);
    const spans = [...new Set([last, Math.ceil(last / 2), Math.ceil(last / 4)])];
    let start = 0;
    let level = 0;
    const back = button('上一段', '上一段', () => update(start - spans[level], level));
    const forward = button('下一段', '下一段', () => update(start + spans[level], level));
    const less = button('−', '缩小时间轴', () => update(start, level - 1));
    const more = button('+', '放大时间轴', () => update(start, level + 1));
    button('全程', '显示全程', () => update(0, 0));

    // Clip halfway between neighbouring tick marks. Keep the original SVG
    // and all its text nodes so selection, comments and click-to-open survive.
    const edge = i => (ticks[i - 1].at + ticks[i].at) / 2;
    function update(from, next) {
      level = next;
      const span = spans[level];
      start = Math.max(0, Math.min(from, last - span));
      const end = start + span;
      const left = start ? edge(start) : x;
      const right = end < last ? edge(end + 1) : x + width;
      const rangeWidth = right - left;
      // Mermaid often places a caption outside a short bar. Keep the caption
      // with its task, including when a long bar spans multiple windows.
      for (const node of captions) {
        const task = tasks.get(node.id);
        const outside = task.right <= left || task.left >= right;
        node.toggleAttribute('data-lf-outside', level > 0 && outside);
        node.style.removeProperty('--lf-task-offset');
        if (!level || outside || !node.getBBox) continue;
        const bounds = node.getBBox();
        const offset = Math.max(left + 4 - bounds.x, Math.min(0, right - 4 - bounds.x - bounds.width));
        if (offset) node.style.setProperty('--lf-task-offset', offset + 'px');
      }
      svg.setAttribute('viewBox', level ? [left, y, rangeWidth, height].join(' ') : original);
      // Without an explicit ratio, intrinsic width/height leave neighbouring
      // ticks visible in the extra space around the narrowed viewBox.
      svg.style.aspectRatio = level ? rangeWidth + ' / ' + height : '';
      svg.style.width = level ? 'min(100%, ' + Math.min(width, 2 * rangeWidth) + 'px)' : '';
      block.scrollLeft = 0;
      label(status, '刻度 ' + ticks[start].text + ' 至 ' + ticks[end].text);
      back.disabled = start === 0;
      forward.disabled = end === last;
      less.disabled = level === 0;
      more.disabled = level === spans.length - 1;
    }
    update(0, 0);
  }

  function mount(doc) {
    const charts = 'figure.lf-chart > div.lf-chart-scroll > svg.lf-chart-svg';
    const gantts = 'div.mermaid-block > svg.mermaid-diagram[aria-roledescription="gantt"]';
    for (const svg of doc.querySelectorAll(charts + ', ' + gantts)) {
      if (mounted.has(svg)) continue;
      mounted.add(svg);
      if (svg.matches(gantts)) mountGantt(svg);
      else mountChart(svg);
    }
  }

  window.LivefileCharts = {mount};
})();
