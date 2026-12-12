/*!
The MIT License

Copyright © 2010-2026 three.js authors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
*/
import { OrthographicCamera } from 'three/src/cameras/OrthographicCamera.js';
import { Vector3 } from 'three/src/math/Vector3.js';

// Three.js projects the geometry. Painting a handful of ordered faces on a
// transparent 2D canvas keeps the player usable without a GPU or WebGL.
const canvas = document.getElementById('scene');
const ctx = canvas.getContext('2d');
const camera = new OrthographicCamera(-260, 260, 200, -200, 1, 1800);
const point = new Vector3();
const tau = 2 * Math.PI;
const { sin, cos } = Math;

function project(x, y, z) {
  point.set(x, y, z).project(camera);
  return [point.x * 260, -point.y * 200];
}

function path(points, stroke, width = 1, fill) {
  ctx.beginPath();
  for (const [x, y] of points) ctx.lineTo(x, y);
  if (fill) {
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();
  }
  ctx.lineWidth = width;
  ctx.strokeStyle = stroke;
  ctx.stroke();
}

function gradient(a, b, ...colors) {
  const paint = ctx.createLinearGradient(...a, ...b);
  colors.forEach((color, i) => paint.addColorStop(i / (colors.length - 1), color));
  return paint;
}

function glow([x, y], size, color) {
  const paint = ctx.createRadialGradient(x, y, 0, x, y, size);
  paint.addColorStop(0, color);
  paint.addColorStop(1, color.slice(0, 7) + '00');
  ctx.fillStyle = paint;
  ctx.fillRect(x - size, y - size, size * 2, size * 2);
}

function light([x, y], size, color) {
  glow([x, y], 6 * size, color + 'aa');
  ctx.beginPath();
  ctx.arc(x, y, size, 0, tau);
  ctx.fillStyle = '#fafaff';
  ctx.fill();
}

// Back, right, front, left. The camera stays inside the +X/+Z quadrant.
function square(r, y) {
  return [project(-r, y, -r), project(r, y, -r), project(r, y, r), project(-r, y, r)];
}

function orbit(t, front, accent) {
  // Split each orbit at the camera plane so the stack occludes the far arc.
  for (const [r, tilt, speed] of [[180, .32, .34], [219, -.35, -.26]]) {
    const angle = front ? 0 : Math.PI;
    const at = a => [r * cos(a), -27 + r * (.25 * sin(a) + tilt * cos(a))];
    const arc = [];
    for (let i = 0; i <= 60; i++) arc.push(at(angle + Math.PI * i / 60));
    path(arc, front ? '#bfb0ff61' : '#a48fff41', .9);
    for (let i = 0; i < 3; i++) {
      const a = t * speed + i * tau / 3 + tilt * 3;
      if ((sin(a) >= 0) !== front) continue;
      const tail = at(a - speed);
      const head = at(a);
      path([tail, at(a - speed / 2), head], gradient(tail, head, accent + '00', accent), 1.6);
      light(head, 2.7, accent);
    }
  }
}

// Layered metal and glass pedestal with inset rails on its two visible faces.
function deck(y, r, thickness, accent) {
  const top = square(r, y);
  const base = square(r, y - thickness);
  for (const i of [1, 2]) {
    const j = i + 1;
    const panel = gradient(top[i], top[j], '#7e72cc', '#232044', '#0d0c24', '#342577', '#9585f8');
    path([top[i], top[j], base[j], base[i]], '#7562c7', .8, panel);
    const rail = square(r, y - thickness * .7);
    path([rail[i], rail[j]], gradient(rail[i], rail[j], accent, '#9474ff33', '#e2d9ff'), 1.7);
  }
  path(top, '#c0b1ff', 1.3, gradient(top[3], top[1], '#7a65e3', '#2c2261', '#100e36', '#4b389a'));
  const lip = square(r - 5, y);
  path(lip, '#9e82ff', .8, gradient(lip[0], lip[2], '#201948', '#382681', '#131138'));
  light(top[2], 1.7, accent);
}

function platform(t, accent) {
  deck(-105, 101, 12, accent);
  deck(-84, 97, 11, accent);
  deck(-66, 92, 9, accent);
  for (const r of [47, 55, 76]) {
    const rail = square(r, -66);
    path([...rail, rail[0]], '#948aff6e', 1);
  }
  for (const [r, scale] of [[54, .84], [68, .4], [83, .68]]) {
    const points = [];
    for (let i = 0; i <= 64; i++) {
      const a = i * tau / 64 + t * scale;
      points.push(project(r * cos(a), -65, r * sin(a)));
    }
    ctx.setLineDash(r === 68 ? [1, 5] : []);
    path(points, r === 68 ? '#dddafa' : '#b9abffab', r === 68 ? 2.8 : 1);
    light(points[0], 1.9, accent);
  }
  ctx.setLineDash([]);
  ctx.save();
  ctx.translate(0, 60);
  ctx.scale(1, .34);
  glow([0, 0], 110, accent + 'ce');
  glow([0, 0], 48, '#f2fcff');
  ctx.restore();
}

// The facets stay in painter's order as the camera moves. On EVM the
// lower pyramid floats clear of the crown to form the Ethereum silhouette.
function crystal(t, accent) {
  const gap = document.body.dataset.chain === 'evm' ? 12 : 0;
  const y = 47 + 6 * sin(1.5 * t);
  const tip = project(0, y + 115, 0);
  const foot = project(0, y - 84 - gap, 0);
  const [back, right, front, left] = square(50, y);
  const [, lowRight, lowFront, lowLeft] = square(50, y - gap);
  const white = '#f4f2ff';
  const edge = '#d5cdff';
  const dark = '#352399';
  const lilac = '#a183ff';
  const teal = '#74efff';
  glow([0, -43], 126, accent + '7a');
  path([foot, lowRight, lowFront], edge, 1, gradient(lowRight, foot, '#4c32d9', dark, teal));
  path([foot, lowFront, lowLeft], edge, 1.1, gradient(lowLeft, foot, white, lilac, accent));
  path([tip, right, front], edge, 1.2, gradient(tip, right, white, accent, '#6036f1', dark));
  path([tip, front, left], edge, 1.2, gradient(tip, left, '#ffffff', '#c1afff', accent, teal));
  path([left, back, front], '#ffffff77', .8, '#622af399');
  path([back, right, front], '#ffffff66', .8, '#21146899');
  const inner = project(0, y + 18, 0);
  path([tip, inner, left], '#ffffff5e', .7, '#ffffff19');
  path([tip, right, inner], '#fffaff54', .7, '#321ae22a');
  path([tip, front], gradient(tip, front, white, '#ffffff6b', teal), 1.7);
  path([lowLeft, lowFront, lowRight], white, 1.4);
  light(front, 2.5, accent);
  light(tip, 2.6, accent);
}

const hero = canvas.closest('.hero');
let aim = 0, turn = 0;
hero.addEventListener('pointermove', e => {
  aim = e.clientX / innerWidth - .5;
});
hero.addEventListener('pointerleave', () => { aim = 0; });

function draw(t) {
  const phase = document.body.dataset.phase;
  const accent = phase === 'solved' ? '#50ffca' : '#9d81ff';
  if (!paused) turn += (aim - turn) * .09;
  const azimuth = .77 + .19 * sin(.52 * t) + turn * .56;
  camera.position.set(700 * sin(azimuth), 252 + 19 * sin(.51 * t), 700 * cos(azimuth));
  camera.lookAt(0, 0, 0);
  camera.updateMatrixWorld();
  ctx.clearRect(-600, -400, 1200, 800);
  glow([0, 0], 186, '#6745ff50');
  for (let i = 1; i < 100; i++) {
    const x = 227 * sin(i * i * 43.32);
    const y = (i * 71.17 + 340 - t * (2 + i % 5) % 340) % 340 - 170;
    ctx.fillStyle = 'rgba(186,173,255,' + (.36 + .28 * sin(i + t)) + ')';
    ctx.fillRect(x, y, 1.6, 1.6);
  }
  orbit(t, false, accent);
  platform(t, accent);
  for (let i = 1; i <= 42; i++) {
    const angle = i * 9.7;
    const radius = 32 + (i % 5) * 12;
    const height = (t * (18 + i % 13) + i * 13) % 164;
    const [x, y] = project(radius * cos(angle), height - 65, radius * sin(angle));
    ctx.fillStyle = 'rgba(187,171,255,' + (.8 - height / 205) + ')';
    ctx.fillRect(x, y, 1, 1 + i % 5);
  }
  crystal(t, accent);
  orbit(t, true, accent);
}

const toggle = document.getElementById('motion');
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let paused = reduced.matches;
let visible = true;
let frame, previous, time = 0;

function animate(now) {
  if (now - previous >= 1000 / 30 - 1) {
    time += Math.min(now - previous, 80) / (document.body.dataset.phase === 'launching' ? 500 : 1000);
    previous = now;
    draw(time);
  }
  frame = requestAnimationFrame(animate);
}

function update() {
  cancelAnimationFrame(frame);
  toggle.title = (paused ? 'Play' : 'Pause') + ' animation';
  toggle.setAttribute('aria-label', toggle.title);
  toggle.querySelector('use').setAttribute('href', paused ? '#play' : '#pause');
  if (!visible || document.hidden) return;
  const scale = Math.min(canvas.width / 490, canvas.height / 376);
  ctx.setTransform(scale, 0, 0, scale, canvas.width / 2, canvas.height / 2);
  draw(time);
  previous = performance.now();
  if (!paused) frame = requestAnimationFrame(animate);
}

toggle.hidden = false;
toggle.onclick = () => { paused = !paused; update(); };
reduced.onchange = () => { paused = reduced.matches; update(); };
document.addEventListener('visibilitychange', update);
new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; update(); }).observe(canvas);
function resize() {
  const ratio = Math.min(devicePixelRatio, 2);
  canvas.width = Math.round(canvas.clientWidth * ratio);
  canvas.height = Math.round(canvas.clientHeight * ratio);
  update();
}
resize();
new ResizeObserver(resize).observe(canvas);
new MutationObserver(update).observe(document.body, {attributeFilter: ['data-phase']});
