'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {JSDOM} = require(process.env.JSDOM_MODULE || 'jsdom');

const chart = `<figure class="lf-chart">
  <figcaption>三轮试用</figcaption>
  <div class="lf-chart-legend">
    <button type="button" data-lf-legend="0" aria-pressed="true">成功</button>
    <button type="button" data-lf-legend="1" aria-pressed="true">失败</button>
  </div>
  <div class="lf-chart-scroll">
    <svg class="lf-chart-svg" width="720" height="360" viewBox="0 0 720 360">
      <g data-lf-series="0"><rect tabindex="0" data-lf-tip="首轮 成功 78"/></g>
      <g data-lf-series="1"><circle tabindex="0" data-lf-tip="首轮 失败 22"/></g>
    </svg>
  </div>
  <a href="#review">查看评审</a>
</figure>`;

function reader(t, html) {
  const {window} = new JSDOM('<iframe sandbox="allow-same-origin"></iframe>', {runScripts: 'outside-only'});
  t.after(() => window.close());
  const doc = window.document.querySelector('iframe').contentDocument;
  doc.write('<!doctype html><body>' + html + '</body>');
  doc.close();
  const before = doc.body.textContent;
  window.eval(fs.readFileSync(path.join(__dirname, '../static/chart-ui.js'), 'utf8'));
  window.LivefileCharts.mount(doc);
  window.LivefileCharts.mount(doc);
  assert.equal(doc.body.textContent, before);
  assert.equal(window.document.querySelector('.lf-chart-tools'), null);
  return {doc, before};
}

test('legend toggles only its own series, even after mounting twice', t => {
  const {doc, before} = reader(t, chart + chart);
  const legend = doc.querySelector('[data-lf-legend]');
  const [first, other, nextChart] = doc.querySelectorAll('[data-lf-series]');
  assert.ok(legend.closest('[data-lf-mounted]'));
  legend.click();
  assert.equal(legend.getAttribute('aria-pressed'), 'false');
  assert.equal(first.getAttribute('aria-hidden'), 'true');
  assert.ok(!other.hasAttribute('aria-hidden') && !nextChart.hasAttribute('aria-hidden'));
  legend.click();
  assert.equal(legend.getAttribute('aria-pressed'), 'true');
  assert.equal(first.hasAttribute('aria-hidden'), false);
  assert.equal(doc.body.textContent, before);
});

test('points and bars show plain text on hover, keyboard focus and tap', t => {
  const {doc, before} = reader(t, chart);
  const {MouseEvent, KeyboardEvent} = doc.defaultView;
  const rect = doc.querySelector('rect');
  const circle = doc.querySelector('circle');
  const tip = () => doc.querySelector('[role="tooltip"]:not([hidden])');
  rect.dispatchEvent(new MouseEvent('pointerover', {bubbles: true}));
  assert.equal(tip().getAttribute('aria-label'), '首轮 成功 78');
  const shell = doc.defaultView.parent;
  shell.dispatchEvent(new shell.KeyboardEvent('keydown', {key: 'Escape'}));
  assert.equal(tip(), null);
  rect.dispatchEvent(new MouseEvent('pointerover', {bubbles: true}));
  rect.dispatchEvent(new MouseEvent('pointerout', {bubbles: true}));
  assert.equal(tip(), null);
  circle.focus();
  assert.equal(tip().getAttribute('aria-label'), '首轮 失败 22');
  circle.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
  assert.equal(tip(), null);
  rect.dataset.lfTip = '<img src=x onerror="alert(1)">';
  rect.dispatchEvent(new MouseEvent('click', {bubbles: true}));
  assert.equal(tip().getAttribute('aria-label'), rect.dataset.lfTip);
  assert.equal(doc.querySelector('img'), null);
  assert.equal(doc.body.textContent, before);
  doc.body.dispatchEvent(new MouseEvent('pointerdown', {bubbles: true}));
  assert.equal(tip(), null);
});

function button(scope, name) {
  return Array.from(scope.querySelectorAll('button')).find(node => node.getAttribute('aria-label') === name);
}

test('zoom and reset affect one chart, preserving text and the jump link', t => {
  const {doc, before} = reader(t, chart + chart);
  const [first, second] = doc.querySelectorAll('figure');
  const svg = first.querySelector('svg');
  assert.equal(first.querySelectorAll('.lf-chart-tools').length, 1);
  button(first, '放大图表').click();
  assert.ok(parseFloat(svg.style.width) > 720);
  assert.equal(second.querySelector('svg').style.width, '');
  button(first, '缩小图表').click();
  button(first, '缩小图表').click();
  assert.ok(parseFloat(svg.style.width) < 720);
  button(first, '复原图表').click();
  assert.equal(svg.style.width, '');
  assert.equal(first.querySelector('a').getAttribute('href'), '#review');
  assert.equal(doc.body.textContent, before);
});

test('malformed chart attributes cannot target another node or break later charts', t => {
  const bad = chart.replace('width="720"', 'width="1e500"')
    .replace('data-lf-legend="0"', 'data-lf-legend="0], body [id"');
  const {doc} = reader(t, bad + chart);
  doc.querySelector('button').click();
  assert.equal(doc.querySelector('[aria-hidden]'), null);
  assert.equal(doc.querySelectorAll('.lf-chart-tools').length, 1);
  assert.ok(button(doc.querySelectorAll('figure')[1], '放大图表'));
});

test('a narrow column changes plot spacing, keeping the y axis fixed through zoom and reset', t => {
  const {doc} = reader(t, '');
  doc.body.innerHTML = chart.replace('width="720"', 'width="720" data-lf-left="56" data-lf-min-width="280"');
  const svg = doc.querySelector('svg');
  Object.defineProperty(svg.parentElement, 'clientWidth', {value: 320});
  doc.defaultView.parent.LivefileCharts.mount(doc);
  assert.equal(svg.style.width, '320px');
  const [x, , w] = svg.getAttribute('viewBox').split(' ').map(Number);
  assert.ok(Math.abs((56 - x) * 320 / w - 56) < .001);
  button(doc, '放大图表').click();
  assert.equal(svg.style.width, '400px');
  button(doc, '复原图表').click();
  assert.equal(svg.style.width, '320px');
});

// Two Mermaid axes, offset from the origin. Tick intervals need not be uniform.
const ticks = [[0.5, '09:15'], [80.5, '10:00'], [180.5, '11:00'], [280.5, '12:00'], [310.5, '12:15']]
  .map(([x, text]) => `<g class="tick" transform="translate(${x},0)"><text>${text}</text></g>`).join('');
const gantt = `<div class="mermaid-block">
  <svg class="mermaid-diagram" aria-roledescription="gantt" width="360" height="210" viewBox="0 0 400 235">
    <g class="grid" transform="translate(60, 200)">${ticks}</g>
    <g class="grid" transform="translate(60, 30)">${ticks}</g>
    <text><tspan data-reader-comment>评审</tspan></text>
  </svg>
</div>`;

test('Gantt range follows translated ticks, preserves SVG nodes and resets exactly', t => {
  const {doc, before} = reader(t, gantt);
  const svg = doc.querySelector('svg');
  const mark = svg.querySelector('tspan');
  const box = () => svg.getAttribute('viewBox').split(' ').map(Number);
  const range = () => doc.querySelector('[role="status"]').getAttribute('aria-label');
  assert.equal(doc.querySelectorAll('.lf-chart-tools').length, 1);
  assert.equal(button(doc, '上一段').disabled, true);
  button(doc, '放大时间轴').click();
  assert.match(range(), /09:15.*11:00/);
  assert.deepEqual(box(), [0, 0, 290.5, 235]);
  assert.equal(svg.style.aspectRatio, '290.5 / 235');
  button(doc, '下一段').click();
  assert.match(range(), /11:00.*12:15/);
  assert.deepEqual(box(), [190.5, 0, 209.5, 235]);
  assert.equal(button(doc, '下一段').disabled, true);
  button(doc, '上一段').click();
  assert.deepEqual(box(), [0, 0, 290.5, 235]);
  button(doc, '缩小时间轴').click();
  assert.equal(svg.getAttribute('viewBox'), '0 0 400 235');
  button(doc, '放大时间轴').click();
  button(doc, '显示全程').click();
  assert.equal(svg.getAttribute('viewBox'), '0 0 400 235');
  assert.equal(svg.style.aspectRatio, '');
  assert.equal(svg.style.width, '');
  assert.equal(doc.querySelector('tspan'), mark);
  let clicked;
  doc.addEventListener('click', event => { clicked = event.target; });
  mark.dispatchEvent(new doc.defaultView.MouseEvent('click', {bubbles: true}));
  assert.equal(clicked, mark);
  assert.equal(doc.body.textContent, before);
});

test('invalid axes and unrelated Mermaid diagrams stay unchanged', t => {
  const {doc} = reader(t, gantt.replace('translate(60, 200)', 'scale(2)') + gantt.replace('gantt', 'flowchart'));
  assert.equal(doc.querySelector('.lf-chart-tools'), null);
});

test('outside task labels do not bleed into a later time range', t => {
  const {doc, before} = reader(t, gantt.replace('</svg>',
    '<rect class="task" id="early" x="90" width="72"/>' +
    '<text id="early-text" class="taskTextOutsideRight" x="172">调整指引</text></svg>'));
  const task = doc.getElementById('early-text');
  button(doc, '放大时间轴').click();
  button(doc, '下一段').click();
  assert.ok(task.hasAttribute('data-lf-outside'));
  button(doc, '显示全程').click();
  assert.ok(!task.hasAttribute('data-lf-outside'));
  assert.equal(doc.body.textContent, before);
});
