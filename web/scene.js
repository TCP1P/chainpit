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
import { PerspectiveCamera } from 'three/src/cameras/PerspectiveCamera.js';
import { Matrix4 } from 'three/src/math/Matrix4.js';
import { Euler } from 'three/src/math/Euler.js';
import { Vector3 } from 'three/src/math/Vector3.js';

// One perspective scene. Project the hard surfaces to canvas paths so the
// small engravings stay crisp even on machines without WebGL.
const canvas = document.getElementById('scene');
const ctx = canvas.getContext('2d');
const camera = new PerspectiveCamera(46, 1, 1, 10000);
const { sin, cos, PI } = Math;
const tau = 2 * PI;
const vector = new Vector3();
const rotation = new Matrix4();
const angles = new Euler(0, 0, 0, 'ZXY');
const corners = Array.from({length: 8}, (_, i) =>
  new Vector3(i & 1 ? .5 : -.5, i & 2 ? .5 : -.5, i & 4 ? .5 : -.5));
const faces = [
  [4, 5, 7, 6], [0, 2, 3, 1], [1, 3, 7, 5],
  [0, 4, 6, 2], [2, 6, 7, 3], [0, 1, 5, 4]
];
const normals = faces.map(([a,b,c]) => new Vector3().subVectors(corners[b], corners[a])
  .cross(new Vector3().subVectors(corners[c], corners[a])));
const sun = new Vector3(-.62, .76, .2).normalize();
let width, height, unit, originX, originY;
let accent, bright, deep;
let yaw = 0, pitch = 0, pointerX = 0, pointerY = 0;
let driftX = 0, driftY = 0, spread = 0, live = 0;

function project(v) {
  v.project(camera);
  v.x = originX + v.x * width / 2;
  v.y = originY - v.y * height / 2;
  return v;
}

function glow(x, y, radius, color) {
  const paint = ctx.createRadialGradient(x, y, 0, x, y, radius);
  paint.addColorStop(0, color);
  paint.addColorStop(1, color.slice(0, 7) + '00');
  ctx.fillStyle = paint;
  ctx.fillRect(x - radius, y - radius, 2 * radius, 2 * radius);
}

function plate(a, b, c, d, hot, size, seed, light) {
  const dx = b.x - a.x, dy = b.y - a.y;
  const ex = d.x - a.x, ey = d.y - a.y;
  // Back faces point clockwise after flipping the screen Y axis.
  if (dx * ey - dy * ex >= 0) return;
  const shade = Math.floor(24 + light * 68 + seed % 7);
  const surface = ctx.createLinearGradient(a.x, a.y, c.x, c.y);
  if (hot) {
    surface.addColorStop(0, light > .28 ? bright : accent);
    surface.addColorStop(.56, accent);
    surface.addColorStop(1, light > .55 ? accent : deep);
  } else {
    surface.addColorStop(0, 'rgb(' + [shade + 16, shade + 18, shade + 22] + ')');
    surface.addColorStop(.6, 'rgb(' + [shade - 8, shade - 6, shade - 4] + ')');
    surface.addColorStop(1, 'rgb(' + [shade - 16, shade - 15, shade - 13] + ')');
  }
  ctx.beginPath();
  ctx.moveTo(a.x, a.y);
  ctx.lineTo(b.x, b.y);
  ctx.lineTo(c.x, c.y);
  ctx.lineTo(d.x, d.y);
  ctx.closePath();
  ctx.fillStyle = surface;
  ctx.fill();
  ctx.strokeStyle = hot ? bright : light > .38 ? '#cbd4dfad' : '#b7bdc453';
  ctx.lineWidth = size > 36 ? 1.25 : .75;
  ctx.stroke();
  if (size < 28 || Math.abs(dx * ey - dy * ex) < size * size * .13) return;

  // Each face carries a recessed seam and a few assembly marks.
  ctx.save();
  ctx.clip();
  ctx.transform((dx + c.x - d.x) / 200, (dy + c.y - d.y) / 200,
    -(ex + c.x - b.x) / 200, -(ey + c.y - b.y) / 200, d.x, d.y);
  ctx.lineWidth = 1;
  ctx.strokeStyle = hot ? '#fffcda9c' : '#0009';
  ctx.strokeRect(6, 6, 88, 88);
  ctx.strokeStyle = hot ? '#ffffff66' : '#ffffff21';
  ctx.strokeRect(7, 7, 86, 86);
  ctx.fillStyle = hot ? '#28140080' : '#a4a9ab88';
  for (const x of [10, 87]) for (const y of [10, 87]) ctx.fillRect(x, y, 2.4, 2.4);
  if (hot && seed === 14) {
    ctx.fillStyle = '#160b08c9';
    for (let i = 0; i < 3; i++) {
      const y = 28 + i * 12;
      ctx.beginPath();
      if (i) {
        ctx.moveTo(28, y + 4);
        ctx.lineTo(50, y + 14);
        ctx.lineTo(72, y + 4);
      } else ctx.moveTo(50, y);
      ctx.lineTo(72, y + 10);
      ctx.lineTo(50, y + 20);
      ctx.lineTo(28, y + 10);
      ctx.closePath();
      ctx.fill();
    }
  } else if (seed % 5 === 0) {
    ctx.translate(25, 55);
    ctx.transform(1, 0, -.5, 1, 0, 0);
    for (let i = 0; i < 5; i++) ctx.fillRect(i * 10, -13, 6, 20);
  } else if (seed % 3 === 0) {
    ctx.fillStyle = hot ? '#2b150a88' : accent;
    ctx.fillRect(19, 76, 19, 3);
    ctx.fillRect(41, 76, 4, 3);
  }
  ctx.restore();
}

const vertices = corners.map(() => new Vector3());
function cube(center, size, hot, seed, axes) {
  if (hot) {
    const p = project(vector.copy(center));
    glow(p.x, p.y, size * 1.45, accent + '66');
  }
  for (let i = 0; i < 8; i++) {
    project(vertices[i].copy(corners[i]).applyMatrix4(axes).multiplyScalar(size).add(center));
  }
  for (let i = 0; i < 6; i++) {
    const [a, b, c, d] = faces[i];
    const light = Math.max(0, vector.copy(normals[i]).applyMatrix4(axes).dot(sun));
    plate(vertices[a], vertices[b], vertices[c], vertices[d], hot, size, seed + i, light);
  }
}

const pieces = [];
for (let x = -1; x <= 1; x++) {
  for (let y = -1; y <= 1; y++) {
    for (let z = -1; z <= 1; z++) {
      const hot = Math.abs(x) + Math.abs(y) + Math.abs(z) <= 1;
      pieces.push({x, y, z, hot, id: pieces.length, center: new Vector3()});
    }
  }
}

function machine(t) {
  rotation.makeRotationFromEuler(angles.set(
    .48 + pitch + .08 * sin(t * .42) + driftY * .22,
    -.62 + yaw - .076 * t + .21 * sin(t * .26) + driftX * .32 + live * PI / 2,
    -.17 + .07 * sin(t * .37)));
  const gap = 1.09 + .22 * spread + .03 * sin(t);
  for (const p of pieces) {
    const shift = p.hot ? 0 : .024 * sin(t * .9 + p.id);
    const offset = p.id === 8 || p.id === 18 ? .19 + spread * .2 : 0;
    p.center.set(p.x, p.y, p.z).multiplyScalar(unit * (gap + shift + offset)).applyMatrix4(rotation);
  }
  pieces.sort((a, b) => a.center.z - b.center.z);
  glow(originX, originY, unit * 3.4, deep + '44');
  for (const p of pieces) cube(p.center, unit, p.hot, p.id, rotation);
}

// Seed the debris once so its arrangement survives resizes and state changes.
const debris = Array.from({length: 116}, (_, i) => ({
  id: i, angle: i * 2.39996, depth: sin(i * 87.3), size: .06 + .4 * cos(i * 53) ** 8,
  center: new Vector3()
}));
function field(t, front) {
  for (const rock of debris) {
    const {id, angle, depth, size, center} = rock;
    if ((depth > .76) !== front) continue;
    const a = angle + t * (.018 + .018 * sin(id)) + yaw * .065;
    const r = 3.75 + (id % 14) * .83;
    const x = r * cos(a) + driftX * depth;
    const y = r * sin(a) * .86 + driftY * depth;
    center.set(x, y, depth * 2.45).multiplyScalar(unit);
    const p = project(vector.copy(center));
    if (p.x < -unit || p.x > width + unit || p.y < -unit || p.y > height + unit) continue;
    ctx.globalAlpha = front ? .84 : .34 + .34 * (depth + 1) / 2;
    rotation.makeRotationFromEuler(angles.set(a + t * .1, id * 2 + t * .08, angle));
    cube(center, unit * size, id % 7 === 0, id, rotation);
  }
  ctx.globalAlpha = 1;
}

function traces(t) {
  ctx.lineWidth = .8;
  for (let j = 0; j < 5; j++) {
    const r = unit * (4.9 + j * 1.48);
    const tilt = j % 2 ? .38 : -.45;
    ctx.beginPath();
    for (let i = 0; i <= 120; i++) {
      const a = tau * i / 120;
      const p = project(vector.set(r * cos(a), r * (.35 * sin(a) + tilt * cos(a)), -unit * (2.8 + sin(a))));
      ctx.lineTo(p.x, p.y);
      if ((i + 7 * j) % 13 === 0) {
        ctx.fillStyle = '#c6c9cd78';
        ctx.fillRect(p.x - 2, p.y, 5, 1);
        ctx.fillRect(p.x, p.y - 2, 1, 5);
      }
    }
    ctx.setLineDash(j % 2 ? [2, 5] : []);
    ctx.strokeStyle = j === 0 ? accent + '60' : '#adb3bd36';
    ctx.stroke();
    ctx.setLineDash([]);
    for (let i = 0; i < 7; i++) {
      const a = tau * i / 7 + j + t * (.14 - .021 * j);
      const p = project(vector.set(r * cos(a), r * (.35 * sin(a) + tilt * cos(a)), -unit * (2.8 + sin(a))));
      glow(p.x, p.y, 9, accent + 'b0');
      ctx.fillStyle = bright;
      ctx.fillRect(p.x - 1.5, p.y - 1.5, 3, 3);
    }
  }
}

function draw(t) {
  const phase = document.body.dataset.phase;
  const playing = phase === 'running' || phase === 'solved';
  const opening = {launching: 1.65, running: .64, solved: .05}[phase] || 0;
  if (phase === 'solved') [accent, bright, deep] = ['#50df9c', '#c1ffe5', '#087e56'];
  else [accent, bright, deep] = ['#ff540d', '#ffc17e', '#c22400'];
  const ease = paused ? 1 : .085;
  live += (Number(playing) - live) * ease;
  spread += (opening - spread) * ease;
  driftX += (pointerX - driftX) * ease;
  driftY += (pointerY - driftY) * ease;
  const mobile = width <= 760;
  unit = mobile ? Math.min(width * .132, height * .076) * (1 - live * .39)
    : Math.min(width * .074, height * .119) * (1 - live * .21);
  originX = width * (mobile ? .5 : .728 + .05 * live);
  originY = (mobile ? 64 + Math.min(height * (.205 - .098 * live), 260) : height * .49) + unit * .075 * sin(t);
  ctx.clearRect(0, 0, width, height);
  for (let i = 0; i < 390; i++) {
    const x = (sin(i * 7.38) * .5 + .5) * width + driftX * (i % 46);
    const y = (cos(i * i * 5.32) * .5 + .5) * height + driftY * (i % 46);
    ctx.fillStyle = i % 9 ? '#dbdada66' : accent;
    ctx.fillRect(x, y, i % 9 ? 1 : 2, i % 9 ? 1 : 2);
  }
  traces(t);
  field(t, false);
  machine(t);
  field(t, true);
}

const toggle = document.getElementById('motion');
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let paused = reduced.matches;
let visible = true, drag, frame, previous, time = 0;

function animate(now) {
  if (now - previous >= 1000 / 30 - 1) {
    time += Math.min(now - previous, 80) / 1000;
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
  if (!visible || document.hidden || !width || !height) return;
  draw(time);
  previous = performance.now();
  if (!paused) frame = requestAnimationFrame(animate);
}

function resize() {
  width = canvas.clientWidth;
  height = canvas.clientHeight;
  if (!width || !height) return;
  const pixelRatio = Math.min(devicePixelRatio, 1.75, Math.sqrt(2000000 / (width * height)));
  canvas.width = Math.round(width * pixelRatio);
  canvas.height = Math.round(height * pixelRatio);
  ctx.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
  ctx.lineJoin = 'round';
  camera.aspect = width / height;
  camera.position.z = height / (2 * Math.tan(camera.fov * PI / 360));
  camera.updateProjectionMatrix();
  camera.updateMatrixWorld();
  update();
}

window.addEventListener('pointermove', e => {
  if (drag && e.pointerId === drag.id) {
    yaw = drag.yaw + (e.clientX - drag.x) / unit * .5;
    pitch = drag.pitch + (e.clientY - drag.y) / unit * .5;
    if (paused) draw(time);
  } else if (!paused && e.pointerType === 'mouse') {
    pointerX = e.clientX / width - .5;
    pointerY = e.clientY / height - .5;
  }
});
canvas.onpointerdown = e => {
  if (e.button !== 0 || drag) return;
  canvas.setPointerCapture(e.pointerId);
  drag = {id: e.pointerId, x: e.clientX, y: e.clientY, yaw, pitch};
};
canvas.onlostpointercapture = () => { drag = undefined; };
toggle.hidden = document.getElementById('rotate').hidden = false;
toggle.onclick = () => { paused = !paused; update(); };
reduced.onchange = () => { paused = reduced.matches; update(); };
document.addEventListener('visibilitychange', update);
resize();
new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; update(); }).observe(canvas);
new ResizeObserver(resize).observe(canvas);
new MutationObserver(update).observe(document.body, {attributeFilter: ['data-phase']});
