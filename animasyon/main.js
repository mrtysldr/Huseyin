import * as THREE from 'three';

const W = 1280, H = 720, PX = 1 / 16;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const smooth = u => { u = clamp(u, 0, 1); return u * u * (3 - 2 * u); };
function rng(seed) { return function () { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }

// piecewise interpolation: list of [t, v1, v2, ...]
function lin(list, t, ease) {
  const n = list.length;
  if (t <= list[0][0]) return list[0].slice(1);
  if (t >= list[n - 1][0]) return list[n - 1].slice(1);
  for (let i = 0; i < n - 1; i++) {
    const a = list[i], b = list[i + 1];
    if (t >= a[0] && t < b[0]) {
      let u = (t - a[0]) / (b[0] - a[0]);
      if (ease) u = smooth(u);
      return a.slice(1).map((v, k) => v + (b[k + 1] - v) * u);
    }
  }
}
const hexLerp = (list, t) => {
  const arr = list.map(([tt, h]) => [tt, (h >> 16) & 255, (h >> 8) & 255, h & 255]);
  const c = lin(arr, t, true);
  return (Math.round(c[0]) << 16) | (Math.round(c[1]) << 8) | Math.round(c[2]);
};

const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setSize(W, H);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene();
scene.fog = new THREE.Fog(0x87ceeb, 30, 90);
const camera = new THREE.PerspectiveCamera(50, W / H, 0.1, 300);

const sun = new THREE.DirectionalLight(0xffffff, 3);
sun.position.set(10, 18, 10); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -22, right: 22, top: 22, bottom: -22, near: 1, far: 70 });
scene.add(sun);
const hemi = new THREE.HemisphereLight(0xbfdfff, 0x556644, 1.5); scene.add(hemi);
const torch = new THREE.PointLight(0xffaa55, 0, 18, 1.5); torch.position.set(0, 5, 1); scene.add(torch);

// ---------- textures ----------
const clampc = v => Math.max(0, Math.min(255, Math.round(v)));
function canvasTex(size, draw, repeat) {
  const c = document.createElement('canvas'); c.width = c.height = size;
  const x = c.getContext('2d'); draw(x, size);
  const t = new THREE.CanvasTexture(c);
  t.magFilter = THREE.NearestFilter; t.minFilter = THREE.NearestFilter; t.colorSpace = THREE.SRGBColorSpace;
  if (repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(repeat, repeat); }
  return t;
}
const noise = (b, amp, seed) => (x, s) => {
  const r = rng(seed);
  for (let i = 0; i < s; i++) for (let j = 0; j < s; j++) {
    const d = (r() - 0.5) * amp;
    x.fillStyle = `rgb(${clampc(b[0] + d)},${clampc(b[1] + d)},${clampc(b[2] + d)})`; x.fillRect(i, j, 1, 1);
  }
};
const allMobMats = [];
const lam = (map, opts = {}) => new THREE.MeshLambertMaterial({ map, ...opts });

const grassTex = canvasTex(16, noise([95, 160, 60], 40, 1), 200);
const stoneTex = canvasTex(16, noise([125, 125, 125], 50, 2));
const plankTex = canvasTex(16, (x, s) => { noise([170, 130, 75], 25, 3)(x, s); x.fillStyle = 'rgba(60,35,10,.55)'; for (let i = 3; i < 16; i += 4) x.fillRect(0, i, 16, 1); });
const diamondTex = canvasTex(16, (x, s) => { noise([70, 220, 215], 50, 4)(x, s); x.fillStyle = 'rgba(255,255,255,.5)'; x.fillRect(2, 2, 3, 1); x.fillRect(9, 9, 4, 1); });
const logTex = canvasTex(16, noise([105, 75, 40], 35, 5));
const leafTex = canvasTex(16, noise([50, 130, 45], 60, 6));
const stoneMat = lam(stoneTex), plankMat = lam(plankTex), diamondMat = lam(diamondTex, { emissive: 0x0a4a4a });

// ---------- sky ----------
const sunM = new THREE.Mesh(new THREE.BoxGeometry(10, 10, 1), new THREE.MeshBasicMaterial({ color: 0xfff2a0, fog: false })); sunM.position.set(45, 55, -90); scene.add(sunM);
const moonM = new THREE.Mesh(new THREE.BoxGeometry(8, 8, 1), new THREE.MeshBasicMaterial({ color: 0xf0f4ff, fog: false })); moonM.position.set(-40, 55, -90); scene.add(moonM);
const starGeo = new THREE.BufferGeometry(); const sp = []; { const r = rng(7); for (let i = 0; i < 400; i++) { const a = r() * Math.PI * 2, e = 0.15 + r() * 1.2; sp.push(Math.cos(a) * Math.cos(e) * 120, Math.sin(e) * 120, -Math.abs(Math.sin(a)) * Math.cos(e) * 120 - 10); } }
starGeo.setAttribute('position', new THREE.Float32BufferAttribute(sp, 3));
const starMat = new THREE.PointsMaterial({ color: 0xffffff, size: 1.6, transparent: true, opacity: 0, fog: false, sizeAttenuation: false });
scene.add(new THREE.Points(starGeo, starMat));
const clouds = []; { const r = rng(11); for (let i = 0; i < 9; i++) { const m = new THREE.Mesh(new THREE.BoxGeometry(6 + r() * 6, 1.2, 3 + r() * 3), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.9 })); m.userData = { x0: -40 + r() * 80, y: 22 + r() * 8, z: -30 - r() * 30 }; scene.add(m); clouds.push(m); } }

// ---------- world ----------
const ground = new THREE.Mesh(new THREE.PlaneGeometry(200, 200), lam(grassTex));
ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true; scene.add(ground);
function tree(x, z, h = 4) {
  const g = new THREE.Group();
  for (let i = 0; i < h; i++) { const m = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), lam(logTex)); m.position.set(0, i + 0.5, 0); m.castShadow = true; g.add(m); }
  const lm = lam(leafTex);
  for (const [dx, dy, dz, sx, sy, sz] of [[0, h + 0.5, 0, 3, 2, 3], [0, h + 1.8, 0, 1, 1, 1]]) { const m = new THREE.Mesh(new THREE.BoxGeometry(sx, sy, sz), lm); m.position.set(dx, dy, dz); m.castShadow = true; g.add(m); }
  g.position.set(x, 0, z); scene.add(g);
}
[[-9, -7], [-13, -5], [-16, -9], [9, -7, 5], [13, -6], [17, -10], [-8, -13], [6, -14, 5], [-12, 3], [-15, 7], [12, 4, 5], [15, 8], [-20, -2], [21, 0], [0, -16, 5], [-4, -12], [4, -10, 3]].forEach(a => tree(a[0], a[1], a[2] || 4));

// ---------- castle blocks (build order left -> right) ----------
const blocks = [];
function addBlock(x, y, z, mat) { const m = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), mat); m.castShadow = true; m.receiveShadow = true; scene.add(m); blocks.push({ m, x, y, z }); }
for (let y = 0; y < 6; y++) addBlock(-5, y, -3, y >= 4 ? diamondMat : stoneMat);
for (let x = -4; x <= 4; x++) { for (let y = 0; y < 3; y++) addBlock(x, y, -3, y === 2 ? plankMat : stoneMat); if (Math.abs(x) % 2 === 1) addBlock(x, 3, -3, stoneMat); }
for (let y = 0; y < 6; y++) addBlock(5, y, -3, y >= 4 ? diamondMat : stoneMat);
const T0 = 0.8, DT = 6.0 / (blocks.length - 1);
blocks.forEach((b, i) => { b.tb = T0 + i * DT; });

// ---------- characters ----------
function box(w, h, d, mat, x, y, z) { const m = new THREE.Mesh(new THREE.BoxGeometry(w * PX, h * PX, d * PX), mat); m.position.set(x * PX, y * PX, z * PX); m.castShadow = true; return m; }
function humanoid(o) {
  const g = new THREE.Group(); g.rotation.order = 'YXZ';
  g.add(box(8, 12, 4, o.body, 0, 18, 0));
  const head = new THREE.Group(); head.position.y = 24 * PX;
  const hm = new THREE.Mesh(new THREE.BoxGeometry(8 * PX, 8 * PX, 8 * PX), o.head); hm.position.y = 4 * PX; hm.castShadow = true; head.add(hm); g.add(head);
  const lw = o.limbW || 4;
  const limb = (mat, x, y) => { const p = new THREE.Group(); p.position.set(x * PX, y * PX, 0); p.add(box(lw, 12, lw, mat, 0, -6, 0)); g.add(p); return p; };
  const armA = limb(o.arm, -(4 + lw / 2), 24), armB = limb(o.arm, (4 + lw / 2), 24);
  const legA = limb(o.leg, -lw / 2, 12), legB = limb(o.leg, lw / 2, 12);
  scene.add(g);
  return { g, head, armA, armB, legA, legB };
}
function walkPose(c, ph, amt) { c.legA.rotation.x = Math.sin(ph) * 0.85 * amt; c.legB.rotation.x = -Math.sin(ph) * 0.85 * amt; }

// Huseyin (face from his photo)
const faceTex = new THREE.TextureLoader().load('/face.jpg'); faceTex.colorSpace = THREE.SRGBColorSpace;
const hairTex = canvasTex(16, noise([110, 78, 44], 30, 21));
const skinTex = canvasTex(16, noise([232, 190, 160], 12, 22));
const shirtTex = canvasTex(16, noise([46, 123, 208], 22, 23));
const jeansTex = canvasTex(16, noise([45, 58, 92], 22, 24));
const hairM = lam(hairTex), skinM = lam(skinTex);
const hus = humanoid({
  head: [hairM, hairM, hairM, skinM, lam(faceTex), hairM],
  body: lam(shirtTex), arm: lam(shirtTex), leg: lam(jeansTex)
});
const swordG = new THREE.Group(); swordG.position.set(0, -12 * PX, 0);
swordG.add(box(1.5, 1.5, 4, lam(logTex), 0, 0, 1));
swordG.add(box(6, 1.5, 1.5, lam(logTex), 0, 0, 3.2));
swordG.add(box(2.4, 1.2, 14, new THREE.MeshLambertMaterial({ color: 0x55f0ee, emissive: 0x11a5a5 }), 0, 0, 10.8));
hus.armA.add(swordG);
const handBlock = box(4, 4, 4, stoneMat, 0, -13, 2); hus.armA.add(handBlock);
const helmet = box(9, 2, 9, diamondMat, 0, 8.6, 0); hus.head.add(helmet);
const helmet2 = box(9, 4, 1.5, diamondMat, 0, 6.5, 4); 

// Mobs
const mobMat = (b, amp, seed, extra) => { const m = lam(canvasTex(16, noise(b, amp, seed)), extra); allMobMats.push(m); return m; };
const faceMat = (b, amp, seed, deco) => { const m = lam(canvasTex(16, (x, s) => { noise(b, amp, seed)(x, s); x.fillStyle = '#0b0b0b'; deco(x); })); allMobMats.push(m); return m; };
const zSkin = mobMat([88, 143, 61], 30, 31), zShirt = mobMat([42, 157, 157], 25, 32), zPants = mobMat([59, 47, 143], 25, 33);
const zFace = faceMat([88, 143, 61], 30, 34, x => { x.fillRect(3, 6, 3, 2); x.fillRect(10, 6, 3, 2); x.fillRect(5, 11, 6, 2); });
const zombie = humanoid({ head: [zSkin, zSkin, zSkin, zSkin, zFace, zSkin], body: zShirt, arm: zSkin, leg: zPants });
const sBone = mobMat([216, 216, 210], 25, 35), sBody = mobMat([200, 200, 195], 40, 36);
const sFace = faceMat([216, 216, 210], 25, 37, x => { x.fillRect(3, 6, 3, 3); x.fillRect(10, 6, 3, 3); x.fillRect(7, 10, 2, 1); x.fillRect(4, 12, 8, 1); });
const skeleton = humanoid({ head: [sBone, sBone, sBone, sBone, sFace, sBone], body: sBody, arm: sBone, leg: sBone, limbW: 2 });
skeleton.armB.add(box(1, 16, 1, lam(logTex), 0, -10, 4)); // bow
// Creeper
const cMat = mobMat([70, 190, 60], 60, 38);
const cFace = faceMat([70, 190, 60], 60, 39, x => { x.fillRect(3, 4, 3, 3); x.fillRect(10, 4, 3, 3); x.fillRect(6, 8, 4, 3); x.fillRect(5, 10, 2, 4); x.fillRect(9, 10, 2, 4); });
const creeper = (() => {
  const g = new THREE.Group(); g.rotation.order = 'YXZ';
  g.add(box(8, 12, 4, cMat, 0, 12, 0));
  g.add((() => { const m = new THREE.Mesh(new THREE.BoxGeometry(8 * PX, 8 * PX, 8 * PX), [cMat, cMat, cMat, cMat, cFace, cMat]); m.position.y = 22 * PX; m.castShadow = true; return m; })());
  const legs = [];
  for (const [x, z] of [[-2, 2], [2, 2], [-2, -2], [2, -2]]) { const p = new THREE.Group(); p.position.set(x * PX, 6 * PX, z * PX); p.add(box(4, 6, 4, cMat, 0, -3, 0)); g.add(p); legs.push(p); }
  scene.add(g); return { g, legs };
})();

// ---------- choreography ----------
const HUS_KF = [[7, 5.5, -1.6], [8, 0, 0.2], [9.5, 0, 0.2], [10.3, 1.0, 1.3], [12.3, 1.0, 1.3], [13.0, -1.2, 1.3], [14.6, -1.2, 1.3], [15.4, 0, 0.6], [15.9, 0, 1.8], [17.5, 0, 1.8], [18.4, 0, 0.2], [18.8, 0, -0.5], [19.3, 0, -2.2], [20.0, 0, -3.0], [40, 0, -3.0]];
const HUS_Y = [[0, 0], [18.9, 0], [19.35, 3.9], [20.0, 3.0], [40, 3.0]];
function husPos(t) {
  if (t < 7) return [-5.5 + 11 * clamp((t - T0) / 6.0, 0, 1), 0, -1.6];
  const p = lin(HUS_KF, t, true); const y = lin(HUS_Y, t, true)[0];
  return [p[0], y, p[1]];
}
const ZP = [[7, 14, 5], [10.3, 2.4, 2.2], [11.12, 2.4, 2.2], [11.5, 3.3, 2.4], [12.2, 2.6, 2.2], [12.22, 2.6, 2.2], [12.9, 6.5, 3.5], [40, 6.5, 3.5]];
const SP = [[8, -14, 5.5], [12.8, -2.8, 2.2], [13.42, -2.8, 2.2], [13.8, -3.8, 2.5], [14.3, -3.0, 2.3], [14.52, -3.0, 2.3], [15.2, -7, 3.5], [40, -7, 3.5]];
const CP = [[12, 0.5, 13], [15.0, 0.5, 3.6], [16.12, 0.5, 3.0], [16.45, 0.5, 5.0], [40, 0.5, 5.0]];
const HITS = { z: [11.12, 12.22], s: [13.42, 14.52], c: [16.12] };
const SWINGS = [11.0, 12.1, 13.3, 14.4, 16.0];
const mobAlive = { z: t => t >= 7 && t < 13.0, s: t => t >= 8 && t < 15.0, c: t => t >= 12 && t < 16.5 };
const mobPos = { z: t => lin(ZP, t), s: t => lin(SP, t), c: t => lin(CP, t) };
function target(t) {
  if (t < 9.6) return null;
  if (t < 12.5) return mobPos.z(t);
  if (t < 14.9) return mobPos.s(t);
  if (t < 16.6) return mobPos.c(t);
  return null;
}
function husFace(t) {
  if (t < 7) return Math.PI;
  if (t < 8) return Math.PI + Math.PI * smooth(t - 7);
  const tg = target(t); const p = husPos(t);
  return tg ? Math.atan2(tg[0] - p[0], tg[1] - p[2]) : 0;
}
const CAM = [
  [0, -3, 2.5, 8, -2, 1.3, -2],
  [3.5, 3, 3, 8, 1, 1.5, -2],
  [6.8, 3, 3, 9, 0, 1.3, 0],
  [8.1, 0, 2.0, 5.2, 0, 1.3, 0],
  [9.4, 0, 2.6, 7.5, 0, 1.2, 0.8],
  [10, 4, 2.5, 8, 1, 1, 1.5],
  [12.5, -4, 2.5, 8, -1, 1, 1.5],
  [15, 0, 2.2, 8, 0, 1, 2],
  [16.5, 3, 2.8, 9, 0.5, 1, 3],
  [19, 0, 3, 9, 0, 1.5, -1],
  [20.2, 0, 5.2, 8.5, 0, 3.8, -3],
  [22.3, 0, 5.6, 9.5, 0, 6.2, -4],
  [24.2, 0, 4.9, 3.6, 0, 4.5, -3],
  [26, 0, 4.9, 3.4, 0, 4.5, -3]
];
const SKY = [[0, 0x87ceeb], [8, 0x87ceeb], [11, 0xf08a5a], [14, 0xc2566a], [18, 0x101a3c], [26, 0x070d24]];
const SUNI = [[0, 3.2, 1.6], [8, 3.2, 1.6], [11, 2.0, 1.1], [14, 1.1, 0.8], [18, 0.5, 0.5], [26, 0.5, 0.55]];

// ---------- particles ----------
const pgeo = new THREE.BoxGeometry(1, 1, 1); const parts = [];
function burst(o) {
  const r = rng(Math.floor(o.t * 1000) + (o.seed || 0));
  for (let i = 0; i < o.n; i++) {
    let v;
    if (o.vel) v = o.vel;
    else { const u = r() * 2 - 1, a = r() * Math.PI * 2, s = Math.sqrt(1 - u * u), spd = o.speed * (0.4 + 0.6 * r()); v = [s * Math.cos(a) * spd, (u * 0.7 + (o.up || 0)) * spd, s * Math.sin(a) * spd]; }
    const m = new THREE.Mesh(pgeo, new THREE.MeshBasicMaterial({ color: o.colors[Math.floor(r() * o.colors.length)] })); m.visible = false; scene.add(m);
    parts.push({ m, t0: o.t, p: o.p, v, g: o.g ?? 9, life: o.life * (0.7 + 0.3 * r()), size: o.size });
  }
}
function mobXYZ(k, t, y = 1) { const p = mobPos[k](t); return [p[0], y, p[1]]; }
for (const [k, arr] of Object.entries(HITS)) for (const ht of arr) burst({ t: ht, p: mobXYZ(k, ht, 1.1), n: 14, speed: 3.5, colors: [0xffffff, 0x66fff6, 0xffe27a], life: 0.5, size: 0.1 });
burst({ t: 13.0, p: mobXYZ('z', 12.9, 0.5), n: 26, speed: 2.5, up: 0.6, colors: [0xdddddd, 0xffffff, 0x88aa88], life: 0.8, size: 0.2, g: 3 });
burst({ t: 15.0, p: mobXYZ('s', 15.0, 0.5), n: 26, speed: 2.5, up: 0.6, colors: [0xdddddd, 0xffffff, 0xcccccc], life: 0.8, size: 0.2, g: 3 });
burst({ t: 16.5, p: mobXYZ('c', 16.5, 1.0), n: 70, speed: 7, up: 0.3, colors: [0x46be3c, 0xffffff, 0xffa030, 0x222222], life: 1.1, size: 0.22, g: 8 });
const fwCols = [[0xff4fd8, 0xffb0f0], [0xffa030, 0xffe070], [0x4f8bff, 0xa0c8ff], [0x40ff90, 0xc0ffd8], [0xff5050, 0xffd0a0], [0xb060ff, 0xe0c0ff], [0xffee55, 0xffffff]];
[[20.9, -5], [21.5, 4], [22.2, -1], [22.9, 6], [23.6, -7], [24.3, 2], [25.0, -3]].forEach(([t, x], i) => {
  burst({ t: t - 0.9, p: [x, 0, -9], n: 1, vel: [0, 13, 0], g: 0, life: 0.9, size: 0.16, colors: [0xffee99], seed: 99 });
  burst({ t, p: [x, 11.7, -9], n: 90, speed: 5, colors: fwCols[i % fwCols.length], life: 1.7, size: 0.2, g: 2.2, seed: i });
});

// ---------- captions ----------
const CAPS = [[0, 'HÜSEYİN MİNECRAFT DÜNYASINDA KALESİNİ İNŞA EDİYOR!'], [7, 'EYVAH! ZOMBİ, İSKELET VE CREEPER GELİYOR!'], [11, 'HÜSEYİN ELMAS KILICIYLA SAVAŞIYOR!'], [16, 'CREEPER PATLADI AMA HÜSEYİN ÇOK CESUR!'], [19, 'ZAFER HÜSEYİN\'İN! KAHRAMAN İNŞAATÇI!']];
const capEl = document.getElementById('cap'), flashEl = document.getElementById('flash');

// ---------- frame ----------
function swordAngle(t) {
  for (const te of SWINGS) {
    if (t >= te - 0.25 && t < te) return -1.2 + (-2.6 + 1.2) * smooth((t - (te - 0.25)) / 0.25);
    if (t >= te && t < te + 0.3) return -2.6 + 2.4 * smooth((t - te) / 0.3);
    if (t >= te + 0.3 && t < te + 0.6) return -0.2 + (-1.0) * smooth((t - te - 0.3) / 0.3);
  }
  return -1.2 + 0.08 * Math.sin(t * 3);
}
function renderFrame(t) {
  // sky & light
  const sky = hexLerp(SKY, t); scene.background = new THREE.Color(sky); scene.fog.color.set(sky);
  const li = lin(SUNI, t, true); sun.intensity = li[0]; hemi.intensity = li[1];
  sun.color.set(hexLerp([[0, 0xffffff], [10, 0xffe0b0], [14, 0xff9a70], [18, 0x8fa8ff]], t));
  torch.intensity = 40 * smooth((t - 14) / 4);
  sunM.visible = t < 14; moonM.visible = t > 14; starMat.opacity = smooth((t - 14) / 4);
  clouds.forEach(c => c.position.set(c.userData.x0 + t * 0.4, c.userData.y, c.userData.z));

  // blocks
  for (const b of blocks) {
    const d = t - (b.tb - 0.3);
    if (d < 0) { b.m.visible = false; continue; }
    b.m.visible = true;
    const u = clamp(d / 0.3, 0, 1); const drop = 2.5 * (1 - u) * (1 - u);
    b.m.position.set(b.x, b.y + 0.5 + drop, b.z);
  }

  // Huseyin
  const hp = husPos(t), hp2 = husPos(t + 0.04), hp0 = husPos(t - 0.04);
  const spd = Math.hypot(hp2[0] - hp0[0], hp2[2] - hp0[2]) / 0.08;
  let amt = clamp(spd / 2.2, 0, 1); if (hp[1] > 0.05) amt = 0.3;
  const hop = (t > 20.2 && t < 26) ? 0.18 * Math.max(0, Math.sin(t * 7)) : 0;
  hus.g.position.set(hp[0], hp[1] + hop, hp[2]); hus.g.rotation.y = husFace(t);
  const ph = t * 9; walkPose(hus, ph, amt);
  hus.armB.rotation.x = -Math.sin(ph) * 0.7 * amt;
  const building = t < 7.5;
  handBlock.visible = building; swordG.visible = !building; helmet.visible = t >= 19.4;
  if (building) {
    let pulse = 0;
    for (const b of blocks) { const d = b.tb - t; if (d > -0.15 && d < 0.25) pulse = Math.max(pulse, Math.sin(Math.PI * (d + 0.15) / 0.4)); }
    hus.armA.rotation.x = -0.7 - 0.9 * pulse;
  } else if (t >= 20.0) { hus.armA.rotation.x = -1.7; hus.armB.rotation.x = -2.8 + 0.35 * Math.sin(t * 11); }
  else hus.armA.rotation.x = swordAngle(t);
  hus.head.rotation.x = building ? 0.1 : 0;
  // boom stumble
  if (t > 16.5 && t < 17.3) hus.g.position.z -= 0.5 * Math.sin(Math.PI * (t - 16.5) / 0.8);

  // zombie
  const hurt = (k, t) => (HITS[k] || []).some(h => t - h >= 0 && t - h < 0.25);
  const setEm = (mats, hex) => mats.forEach(m => m.emissive.setHex(hex));
  zombie.g.visible = mobAlive.z(t);
  if (zombie.g.visible) {
    const p = mobPos.z(t), p2 = mobPos.z(t + 0.04), p0 = mobPos.z(t - 0.04);
    const s = Math.hypot(p2[0] - p0[0], p2[1] - p0[1]) / 0.08;
    zombie.g.position.set(p[0], 0, p[1]); zombie.g.rotation.y = Math.atan2(hp[0] - p[0], hp[2] - p[1]);
    const fall = smooth((t - 12.22) / 0.5); zombie.g.rotation.x = -fall * Math.PI / 2 * 0.98;
    walkPose(zombie, t * 7, clamp(s / 1.5, 0, 1) * (1 - fall));
    zombie.armA.rotation.x = zombie.armB.rotation.x = -1.5 + 0.08 * Math.sin(t * 5);
    zombie.g.position.y = fall * 0.15;
  }
  // skeleton
  skeleton.g.visible = mobAlive.s(t);
  if (skeleton.g.visible) {
    const p = mobPos.s(t), p2 = mobPos.s(t + 0.04), p0 = mobPos.s(t - 0.04);
    const s = Math.hypot(p2[0] - p0[0], p2[1] - p0[1]) / 0.08;
    skeleton.g.position.set(p[0], 0, p[1]); skeleton.g.rotation.y = Math.atan2(hp[0] - p[0], hp[2] - p[1]);
    const fall = smooth((t - 14.52) / 0.5); skeleton.g.rotation.x = -fall * Math.PI / 2 * 0.98;
    walkPose(skeleton, t * 8, clamp(s / 1.5, 0, 1) * (1 - fall));
    skeleton.armA.rotation.x = -1.2 + 0.1 * Math.sin(t * 6); skeleton.armB.rotation.x = -1.45;
    skeleton.g.position.y = fall * 0.1;
  }
  // creeper
  creeper.g.visible = mobAlive.c(t);
  if (creeper.g.visible) {
    const p = mobPos.c(t), p2 = mobPos.c(t + 0.04), p0 = mobPos.c(t - 0.04);
    const s = Math.hypot(p2[0] - p0[0], p2[1] - p0[1]) / 0.08;
    creeper.g.position.set(p[0], 0, p[1]); creeper.g.rotation.y = Math.atan2(hp[0] - p[0], hp[2] - p[1]);
    const sw = clamp((t - 15.2) / 1.3, 0, 1);
    creeper.g.scale.set(1 + 0.35 * sw, 1 + 0.2 * sw, 1 + 0.35 * sw);
    const ph2 = t * 9, a = clamp(s / 1.5, 0, 1) * 0.8;
    creeper.legs[0].rotation.x = creeper.legs[3].rotation.x = Math.sin(ph2) * a; creeper.legs[1].rotation.x = creeper.legs[2].rotation.x = -Math.sin(ph2) * a;
  }
  // flashes
  const swellFlash = t > 15.2 && t < 16.5 && Math.floor((t - 15.2) * 7) % 2 === 0;
  allMobMats.forEach(m => m.emissive.setHex(0));
  if (hurt('z', t)) setEm([zSkin, zShirt, zPants, zFace], 0xaa1111);
  if (hurt('s', t)) setEm([sBone, sBody, sFace], 0xaa1111);
  if (hurt('c', t)) setEm([cMat, cFace], 0xaa1111);
  if (swellFlash) setEm([cMat, cFace], 0xdddddd);

  // particles
  for (const q of parts) {
    const d = t - q.t0;
    if (d < 0 || d > q.life) { q.m.visible = false; continue; }
    q.m.visible = true;
    q.m.position.set(q.p[0] + q.v[0] * d, q.p[1] + q.v[1] * d - 0.5 * q.g * d * d, q.p[2] + q.v[2] * d);
    const s = q.size * (1 - 0.8 * d / q.life); q.m.scale.set(s, s, s);
  }
  // camera
  const c = lin(CAM, t, true);
  const shake = (t > 16.5 && t < 17.1) ? 0.25 * (1 - (t - 16.5) / 0.6) : 0;
  camera.position.set(c[0] + shake * Math.sin(t * 90), c[1] + shake * Math.cos(t * 77), c[2]);
  camera.lookAt(c[3], c[4], c[5]);
  // overlays
  let cap = CAPS[0][1]; for (const [ct, tx] of CAPS) if (t >= ct) cap = tx; capEl.textContent = cap;
  flashEl.style.opacity = t >= 16.5 ? Math.max(0, 1 - (t - 16.5) / 0.45) * 0.95 : 0;
  renderer.render(scene, camera);
}
window.renderFrame = renderFrame;
window.ready = new Promise(res => { if (faceTex.image) res(); else { const iv = setInterval(() => { if (faceTex.image && faceTex.image.complete !== false) { clearInterval(iv); res(); } }, 50); } });
