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

function slab(y, r, depth, accent, glass = false) {
  const top = square(r, y);
  const base = square(r, y - depth);
  const edge = glass ? '#e3dcff' : '#a395ff';
  if (glass) path([...base, base[0]], accent, 1);
  for (const i of [1, 2]) {
    const j = i + 1;
    const face = [top[i], top[j], base[j], base[i]];
    const fill = glass
      ? gradient(top[i], top[j], '#c4cbff99', '#4933fc77', accent + 'bb', '#dbd8ffcc')
      : gradient(top[i], top[j], '#1e1a4e', '#47329d', '#262063', '#8877ef');
    path(face, edge, 1, fill);
  }
  path(top, edge, 1.4, gradient(top[0], top[2], glass ? '#f4ecffed' : '#312568',
    glass ? '#9376ff9c' : '#6448cb', glass ? '#6645ff6b' : '#241c50'));
  const inner = square(r - 5, y);
  path([...inner, inner[0]], '#ffffff62', .8);
  for (let k = -2; k <= 2; k++) {
    const x = k * (r - 5) / 3;
    path([project(x, y, 5 - r), project(x, y, r - 5)], '#dedbff38', .8);
    path([project(5 - r, y, x), project(r - 5, y, x)], '#dedbff38', .8);
  }
  path(top.slice(1), '#eeeaff', 1.3);
  light(top[2], 1.9, accent);
}

function orbit(t, front, accent) {
  // Split each orbit at the camera plane so the stack occludes the far arc.
  for (const [r, tilt, speed] of [[196, .35, .34], [211, -.39, -.26]]) {
    const angle = front ? 0 : Math.PI;
    const at = a => [r * cos(a), r * (.32 * sin(a) + tilt * cos(a))];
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

function draw(t) {
  const phase = document.body.dataset.phase;
  const accent = phase === 'solved' ? '#50ffca' : '#9d81ff';
  const azimuth = .74 + .18 * sin(.37 * t);
  camera.position.set(700 * sin(azimuth), 310 + 25 * sin(.51 * t), 700 * cos(azimuth));
  camera.lookAt(0, 0, 0);
  camera.updateMatrixWorld();
  ctx.clearRect(-600, -400, 1200, 800);
  glow([0, 4], 193, '#6745ff52');
  for (let i = 1; i < 86; i++) {
    const x = 230 * sin(i * i * 43.32);
    const y = (i * 71.17 + 340 - t * (2 + i % 5) % 340) % 340 - 170;
    ctx.fillStyle = 'rgba(186,173,255,' + (.36 + .28 * sin(i + t)) + ')';
    ctx.fillRect(x, y, 1.7, 1.7);
  }
  orbit(t, false, accent);
  const lift = sin(t * 1.6) * 5;
  for (const r of [111, 125, 140]) {
    const ring = square(r, -101);
    path([...ring, ring[0]], '#948aff40', 1);
  }
  slab(-87, 97, 13, accent);
  ctx.save();
  ctx.scale(1, .49);
  glow([0, 152], 152, accent + 'c0');
  ctx.restore();
  slab(-60 + lift * .4, 88, 8, accent);
  const bottom = -27 + lift;
  const top = 104 + lift;
  const anchors = square(75, bottom);
  const lid = square(75, top);
  ctx.setLineDash([3, 5]);
  for (let i = 0; i < 4; i++) path([anchors[i], lid[i]], '#c6caff9c', 1);
  ctx.setLineDash([]);
  slab(bottom, 78, 9, accent, true);
  glow([0, -27], 105, accent + 'bb');
  const core = 35 + lift + sin(t * 2) * 4;
  slab(core + 24, 25, 50, accent, true);
  glow(project(0, core, 0), 42, '#ddf6fff5');
  slab(top, 78, 12, accent, true);
  for (let i = 0; i < 4; i++) {
    const f = (t * .45 + i * .37) % 1;
    const p = anchors[i].map((v, axis) => v + f * (lid[i][axis] - v));
    light(p, 1.8, accent);
  }
  orbit(t, true, accent);
}

const toggle = document.getElementById('motion');
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let paused = reduced.matches;
let visible = false;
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
new ResizeObserver(() => {
  const ratio = Math.min(devicePixelRatio, 2);
  canvas.width = Math.round(canvas.clientWidth * ratio);
  canvas.height = Math.round(canvas.clientHeight * ratio);
  update();
}).observe(canvas);
new MutationObserver(update).observe(document.body, {attributeFilter: ['data-phase']});
