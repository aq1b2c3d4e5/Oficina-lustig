/* Oficina en 3D (Three.js). Se comunica con oficina.js mediante window.escena3d
   y llama a abrirChat / abrirTablero / abrirTareas al hacer clic. */
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const wrap = document.getElementById("escena-wrap");
const canvas = document.getElementById("escena3d");
const capa = document.getElementById("etiquetas");
const reducido = matchMedia("(prefers-reduced-motion: reduce)").matches;
const mqOscuro = matchMedia("(prefers-color-scheme: dark)");
const esOscuro = () => document.documentElement.dataset.theme === "dark" || (document.documentElement.dataset.theme !== "light" && mqOscuro.matches);

/* Puestos: posición en la sala, aspecto y objeto del escritorio. Para un agente nuevo, agrega su puesto. */
const PUESTOS = {
  // Michelle (mujeres): correo, coordinadora y productos · Andrés (hombres): WhatsApp e Instagram
  correo:       { x: -4.9, z: 0.5,  piel: "#e9bf9e", pelo: "#3b2a20", estilo: "largo",  objeto: "bandeja" },
  whatsapp:     { x: -2.5, z: -0.4, piel: "#c98e6a", pelo: "#1f1a17", estilo: "corto",  objeto: "telefono" },
  coordinadora: { x: 0,    z: -0.8, piel: "#f1c6a5", pelo: "#6b4a2f", estilo: "tomate", objeto: "carpeta", lentes: true },
  instagram:    { x: 2.5,  z: -0.4, piel: "#a86f4c", pelo: "#2a1b14", estilo: "barba",  objeto: "camara" },
  productos:    { x: 4.9,  z: 0.5,  piel: "#dcae8c", pelo: "#a0673a", estilo: "largo",  objeto: "botellas" },
};

const PALETAS = {
  dia: {
    fondo: "#f4f7f6", muro: "#f3f6f4", muro2: "#e8efec", zocalo: "#cfdcd7", piso: "#e2cba6", losa: "#b89a74",
    alfombra: "#d3e4dd", escritorio: "#fdfbf7", panel: "#f1ebe1", patas: "#9aa6a3", silla: "#6f8580", monitor: "#3a4644",
    marco: "#d3dbd9", madera: "#b07c4f", hemiCielo: "#ffffff", hemiSuelo: "#e6d6be", hemi: 1.55, sol: 1.9, solColor: "#fff8ec",
    lampara: 0, pantalla: 0.25,
  },
  noche: {
    fondo: "#0c1615", muro: "#2c3c39", muro2: "#253430", zocalo: "#1c2826", piso: "#5b4632", losa: "#33261b",
    alfombra: "#2c4a43", escritorio: "#cfc7ba", panel: "#a59d90", patas: "#3a4442", silla: "#141c1b", monitor: "#0d1312",
    marco: "#6a7775", madera: "#5a3b23", hemiCielo: "#b4c4dc", hemiSuelo: "#3a2c20", hemi: 1.0, sol: 0.9, solColor: "#ffe2b8",
    lampara: 3.0, pantalla: 1.1,
  },
};

/* ---------------- render, cámara y controles ---------------- */
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
} catch (e) {
  wrap.classList.add("sin-3d");
  throw e;
}
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(38, 16 / 9, 0.1, 100);
const HOME_TARGET = new THREE.Vector3(0.3, 1.25, -0.9);
const HOME_DIR = new THREE.Vector3(0.42, 0.55, 1).normalize();
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.enablePan = false;
controls.minDistance = 6;
controls.maxDistance = 22;
controls.minPolarAngle = 0.55;
controls.maxPolarAngle = 1.32;
controls.minAzimuthAngle = -0.35;
controls.maxAzimuthAngle = 1.15;

function distanciaHome() {
  const asp = camera.aspect;
  return 12.2 * Math.max(1, 1.5 / asp);
}
function posHome() {
  return HOME_TARGET.clone().add(HOME_DIR.clone().multiplyScalar(distanciaHome()));
}
camera.position.copy(posHome());
controls.target.copy(HOME_TARGET);

/* ---------------- materiales con paleta ---------------- */
const M = {};
const mat = (nombre, opts = {}) => (M[nombre] = new THREE.MeshStandardMaterial({ roughness: 0.85, ...opts }));
["muro", "muro2", "zocalo", "piso", "losa", "alfombra", "escritorio", "panel", "patas", "silla", "monitor", "marco", "madera"].forEach((n) => mat(n));
M.monitor.roughness = 0.4;
M.marco.metalness = 0.3;
M.marco.roughness = 0.5;

const hemi = new THREE.HemisphereLight("#fff", "#888", 1);
scene.add(hemi);
const sol = new THREE.DirectionalLight("#fff", 1.5);
sol.position.set(-6, 11, 7);
sol.castShadow = true;
sol.shadow.mapSize.set(2048, 2048);
Object.assign(sol.shadow.camera, { left: -10, right: 10, top: 10, bottom: -10, near: 1, far: 40 });
sol.shadow.bias = -0.0005;
scene.add(sol);
const lamparas = [];

function aplicarPaleta() {
  const p = esOscuro() ? PALETAS.noche : PALETAS.dia;
  for (const k of Object.keys(M)) if (p[k]) M[k].color.set(p[k]);
  renderer.setClearColor(p.fondo);
  hemi.color.set(p.hemiCielo);
  hemi.groundColor.set(p.hemiSuelo);
  hemi.intensity = p.hemi;
  sol.color.set(p.solColor);
  sol.intensity = p.sol;
  lamparas.forEach((l) => (l.intensity = p.lampara));
  pantallas.forEach((m) => (m.emissiveIntensity = p.pantalla));
  dibujarVentana();
}

/* ---------------- utilidades de geometría ---------------- */
function caja(w, h, d, material, x = 0, y = 0, z = 0, padre = scene) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), material);
  m.position.set(x, y, z);
  m.castShadow = m.receiveShadow = true;
  padre.add(m);
  return m;
}
function malla(geo, material, x = 0, y = 0, z = 0, padre = scene) {
  const m = new THREE.Mesh(geo, material);
  m.position.set(x, y, z);
  m.castShadow = m.receiveShadow = true;
  padre.add(m);
  return m;
}
const color = (c, extra = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.75, ...extra });

function texturaCanvas(w, h) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return { c, ctx: c.getContext("2d"), t };
}

/* ---------------- la sala ---------------- */
const ANCHO = 14, FONDO = 10, ALTO = 4.2;
caja(ANCHO + 0.4, 0.25, FONDO + 0.4, M.losa, 0, -0.125, 0);
const piso = caja(ANCHO, 0.02, FONDO, M.piso, 0, 0.01, 0);
piso.castShadow = false;
// juntas del piso
for (let i = -6; i <= 6; i += 1.2) caja(0.012, 0.005, FONDO, color("#000", { transparent: true, opacity: 0.08 }), i, 0.022, 0).castShadow = false;
caja(ANCHO, ALTO, 0.2, M.muro, 0, ALTO / 2, -FONDO / 2 - 0.1);
caja(0.2, ALTO, FONDO, M.muro2, -ANCHO / 2 - 0.1, ALTO / 2, 0);
caja(ANCHO, 0.14, 0.04, M.zocalo, 0, 0.07, -FONDO / 2 + 0.02);
caja(0.04, 0.14, FONDO, M.zocalo, -ANCHO / 2 + 0.02, 0.07, 0);
const alfombra = malla(new THREE.CircleGeometry(1, 48), M.alfombra, 0, 0.025, 0.4);
alfombra.rotation.x = -Math.PI / 2;
alfombra.scale.set(6.4, 3, 1);
alfombra.castShadow = false;

// ventana en la pared izquierda
const ven = texturaCanvas(800, 480);
function dibujarVentana() {
  const { ctx: g, c } = ven, noche = esOscuro();
  const cielo = g.createLinearGradient(0, 0, 0, c.height);
  cielo.addColorStop(0, noche ? "#0b1430" : "#8ecbee");
  cielo.addColorStop(1, noche ? "#2b3a62" : "#e2f2f8");
  g.fillStyle = cielo;
  g.fillRect(0, 0, c.width, c.height);
  if (noche) {
    g.fillStyle = "#fff";
    [[80, 60], [200, 40], [330, 90], [520, 50], [640, 110], [720, 30], [420, 140], [130, 150]].forEach(([x, y]) => g.fillRect(x, y, 3, 3));
  }
  g.fillStyle = noche ? "#f1f3e6" : "#ffe08a";
  g.beginPath(); g.arc(640, 90, 38, 0, Math.PI * 2); g.fill();
  g.fillStyle = noche ? "#3a4660" : "#7d8fa3";
  g.beginPath();
  g.moveTo(0, 330); g.lineTo(120, 200); g.lineTo(200, 250); g.lineTo(330, 120); g.lineTo(440, 230); g.lineTo(520, 180); g.lineTo(650, 260); g.lineTo(800, 170); g.lineTo(800, 480); g.lineTo(0, 480);
  g.fill();
  g.fillStyle = "#f4f7fa";
  g.beginPath(); g.moveTo(330, 120); g.lineTo(300, 160); g.lineTo(325, 152); g.lineTo(342, 168); g.lineTo(366, 155); g.fill();
  g.beginPath(); g.moveTo(800, 170); g.lineTo(760, 200); g.lineTo(790, 196); g.lineTo(800, 205); g.fill();
  g.fillStyle = noche ? "#18203a" : "#a9b6bf";
  [[20, 380, 70, 100], [100, 350, 40, 130], [150, 400, 90, 80], [250, 330, 36, 150], [300, 380, 80, 100], [390, 410, 60, 70], [460, 360, 50, 120], [520, 390, 90, 90], [620, 350, 46, 130], [680, 400, 120, 80]]
    .forEach(([x, y, w, h]) => g.fillRect(x, y, w, h));
  if (noche) {
    g.fillStyle = "#f5d77a";
    for (let i = 0; i < 40; i++) g.fillRect(30 + ((i * 97) % 740), 400 + ((i * 53) % 70), 5, 6);
  }
  ven.t.needsUpdate = true;
}
const vidrio = malla(new THREE.PlaneGeometry(3.2, 1.9), new THREE.MeshBasicMaterial({ map: ven.t }), -ANCHO / 2 + 0.01, 2.35, -1.6);
vidrio.rotation.y = Math.PI / 2;
vidrio.castShadow = false;
[[0, 1.0, 3.4, 0.1], [0, -1.0, 3.4, 0.1]].forEach(([dy, y, l, g]) => caja(0.1, g, l, M.marco, -ANCHO / 2 + 0.05, 2.35 + y, -1.6));
[[-1.65], [1.65], [0]].forEach(([dz]) => caja(0.1, 2.0, dz === 0 ? 0.06 : 0.1, M.marco, -ANCHO / 2 + 0.05, 2.35, -1.6 + dz));
caja(0.25, 0.06, 3.5, M.marco, -ANCHO / 2 + 0.12, 1.36, -1.6);

// pizarra
const piz = texturaCanvas(1280, 720);
const pizarraGrupo = new THREE.Group();
pizarraGrupo.position.set(-0.6, 2.45, -FONDO / 2 + 0.04);
scene.add(pizarraGrupo);
caja(4.5, 2.6, 0.06, M.marco, 0, 0, 0, pizarraGrupo);
const pizarraMalla = malla(new THREE.PlaneGeometry(4.3, 2.42), new THREE.MeshStandardMaterial({ map: piz.t, roughness: 0.35 }), 0, 0, 0.035, pizarraGrupo);
pizarraMalla.userData.tipo = "pizarra";
caja(3.6, 0.05, 0.14, M.marco, 0, -1.33, 0.07, pizarraGrupo);
caja(0.28, 0.04, 0.05, color("#2a5fb0"), -1, -1.29, 0.08, pizarraGrupo);
caja(0.28, 0.04, 0.05, color("#c8322f"), -0.6, -1.29, 0.08, pizarraGrupo);
caja(0.36, 0.07, 0.1, color("#3d4a48"), 1.1, -1.27, 0.08, pizarraGrupo);

// corcho de tareas
const cor = texturaCanvas(640, 576);
const corchoGrupo = new THREE.Group();
corchoGrupo.position.set(3.6, 2.5, -FONDO / 2 + 0.04);
scene.add(corchoGrupo);
caja(2.15, 1.95, 0.06, M.madera, 0, 0, 0, corchoGrupo);
const corchoMalla = malla(new THREE.PlaneGeometry(2.0, 1.8), new THREE.MeshStandardMaterial({ map: cor.t, roughness: 0.95 }), 0, 0, 0.035, corchoGrupo);
corchoMalla.userData.tipo = "corcho";

// reloj
const rel = texturaCanvas(256, 256);
const reloj = malla(new THREE.CircleGeometry(0.42, 40), new THREE.MeshStandardMaterial({ map: rel.t, roughness: 0.5 }), -4.6, 3.1, -FONDO / 2 + 0.03);
const aro = malla(new THREE.TorusGeometry(0.43, 0.04, 10, 40), M.marco, -4.6, 3.1, -FONDO / 2 + 0.04);
aro.castShadow = false;
function dibujarReloj() {
  const g = rel.ctx, d = new Date();
  g.fillStyle = "#fbfcfb"; g.fillRect(0, 0, 256, 256);
  g.translate(128, 128);
  g.strokeStyle = "#4a605c"; g.lineWidth = 6;
  for (let i = 0; i < 12; i++) { g.rotate(Math.PI / 6); g.beginPath(); g.moveTo(0, -112); g.lineTo(0, i % 3 === 2 ? -88 : -100); g.stroke(); }
  const m = d.getMinutes(), h = (d.getHours() % 12) + m / 60;
  g.lineCap = "round"; g.strokeStyle = "#10302c";
  g.save(); g.rotate((h * Math.PI) / 6); g.lineWidth = 12; g.beginPath(); g.moveTo(0, 10); g.lineTo(0, -58); g.stroke(); g.restore();
  g.save(); g.rotate((m * Math.PI) / 30); g.lineWidth = 7; g.beginPath(); g.moveTo(0, 14); g.lineTo(0, -92); g.stroke(); g.restore();
  g.fillStyle = "#c8322f"; g.beginPath(); g.arc(0, 0, 9, 0, Math.PI * 2); g.fill();
  g.setTransform(1, 0, 0, 1, 0, 0);
  rel.t.needsUpdate = true;
}

// estante con productos de la marca
const est = new THREE.Group();
est.position.set(6.1, 0, -4.25);
scene.add(est);
caja(1.4, 2.7, 0.06, M.madera, 0, 1.35, -0.3, est);
caja(0.06, 2.7, 0.66, M.madera, -0.67, 1.35, 0, est);
caja(0.06, 2.7, 0.66, M.madera, 0.67, 1.35, 0, est);
[0.05, 0.75, 1.45, 2.15, 2.68].forEach((y) => caja(1.4, 0.05, 0.66, M.madera, 0, y, 0, est));
const botella = (x, y, cuerpo, tapa, alto = 0.42, r = 0.1) => {
  malla(new THREE.CylinderGeometry(r, r, alto, 18), color(cuerpo, { roughness: 0.4 }), x, y + alto / 2, 0, est);
  malla(new THREE.CylinderGeometry(r * 0.45, r * 0.6, 0.12, 14), color(cuerpo, { roughness: 0.4 }), x, y + alto + 0.06, 0, est);
  malla(new THREE.CylinderGeometry(r * 0.4, r * 0.4, 0.06, 12), color(tapa), x, y + alto + 0.14, 0, est);
  malla(new THREE.CylinderGeometry(r * 1.01, r * 1.01, alto * 0.35, 18), color("#145a4f"), x, y + alto * 0.45, 0, est);
};
[-0.42, -0.14, 0.14, 0.42].forEach((x, i) => botella(x, 2.18, "#f4f6f6", "#2a5fb0", 0.36, 0.09 + (i % 2) * 0.01));
[-0.4, -0.13, 0.14, 0.41].forEach((x, i) => botella(x, 1.48, i === 3 ? "#34a37a" : "#f2c94c", "#ffffff", 0.4, 0.085));
[-0.3, 0.3].forEach((x, i) => {
  caja(0.48, 0.55, 0.42, color(i ? "#34a37a" : "#3c7fd0", { roughness: 0.4 }), x, 1.06, 0, est);
  caja(0.32, 0.22, 0.01, color("#f4f6f6"), x, 1.06, 0.215, est);
});
for (let i = 0; i < 5; i++) for (let j = 0; j < 2; j++) {
  const rollo = malla(new THREE.CylinderGeometry(0.11, 0.11, 0.22, 18), color("#fbfbf8"), -0.48 + i * 0.24, 0.19 + j * 0.23, 0, est);
  rollo.rotation.x = Math.PI / 2;
}

// planta
const maceta = malla(new THREE.CylinderGeometry(0.32, 0.24, 0.6, 20), color("#d0835a"), -6.1, 0.3, -4.2);
for (let i = 0; i < 9; i++) {
  const hoja = malla(new THREE.SphereGeometry(0.22, 12, 8), color(i % 2 ? "#3f8f5f" : "#2f7a4f"), -6.1, 0, -4.2);
  const a = (i / 9) * Math.PI * 2;
  hoja.scale.set(0.45, 1.6, 0.25);
  hoja.position.set(-6.1 + Math.cos(a) * 0.22, 0.95 + (i % 3) * 0.18, -4.2 + Math.sin(a) * 0.22);
  hoja.rotation.set(Math.sin(a) * 0.5, -a, Math.cos(a) * 0.5);
}
maceta.castShadow = true;

// dispensador de agua (detalle de oficina)
caja(0.45, 1.0, 0.45, color("#e9eeee"), -6.2, 0.5, 1.8);
malla(new THREE.CylinderGeometry(0.18, 0.18, 0.5, 18), color("#9fd0f0", { transparent: true, opacity: 0.75, roughness: 0.1 }), -6.2, 1.27, 1.8);

/* ---------------- agentes ---------------- */
const agentes = {};
const pantallas = [];
const clicables = [pizarraMalla, corchoMalla];

function pelo(g, p, matPelo, cabezaY) {
  const gorro = (rot = -0.35) => {
    const m = malla(new THREE.SphereGeometry(0.245, 28, 16, 0, Math.PI * 2, 0, Math.PI * 0.45), matPelo, 0, cabezaY, -0.01, g);
    m.rotation.x = rot;
    return m;
  };
  if (p.estilo === "largo") {
    gorro(-0.2);
    const atras = malla(new THREE.CapsuleGeometry(0.2, 0.32, 6, 14), matPelo, 0, cabezaY - 0.2, -0.1, g);
    atras.scale.set(1.2, 1, 0.7);
  } else if (p.estilo === "tomate") {
    gorro(-0.3);
    malla(new THREE.SphereGeometry(0.11, 16, 12), matPelo, 0, cabezaY + 0.24, -0.12, g);
  } else if (p.estilo === "rizado") {
    for (let i = 0; i < 14; i++) {
      const a = (i / 14) * Math.PI * 2, alt = i % 2 ? 0.17 : 0.08;
      malla(new THREE.SphereGeometry(0.1, 12, 10), matPelo, Math.cos(a) * 0.2, cabezaY + alt, Math.sin(a) * 0.2 - 0.04, g);
    }
    malla(new THREE.SphereGeometry(0.15, 14, 10), matPelo, 0, cabezaY + 0.18, -0.03, g);
  } else {
    gorro(-0.4);
    if (p.estilo === "barba") {
      malla(new THREE.SphereGeometry(0.236, 24, 14, 0, Math.PI * 2, Math.PI * 0.55, Math.PI * 0.38), matPelo, 0, cabezaY, -0.045, g);
    }
  }
}

function objetoEscritorio(tipo, g, colorAgente) {
  const o = new THREE.Group();
  o.position.set(0.5, 0.815, 0.45);
  g.add(o);
  if (tipo === "bandeja") {
    caja(0.38, 0.05, 0.28, color("#9aa6a3"), 0, 0.025, 0, o);
    [0, 1, 2].forEach((i) => { const s = caja(0.32, 0.012, 0.22, color("#ffffff"), 0, 0.06 + i * 0.014, 0, o); s.rotation.y = (i - 1) * 0.12; });
  } else if (tipo === "telefono" || tipo === "camara") {
    const tel = caja(0.1, 0.19, 0.015, color("#26302e"), 0, 0.11, 0, o);
    tel.rotation.x = -0.25;
    const pant = malla(new THREE.PlaneGeometry(0.085, 0.16), new THREE.MeshStandardMaterial({ color: colorAgente, emissive: colorAgente, emissiveIntensity: 0.5 }), 0, 0, 0.009, tel);
    pant.castShadow = false;
    caja(0.14, 0.02, 0.1, color("#3a4442"), 0, 0.01, 0.03, o);
  } else if (tipo === "botellas") {
    malla(new THREE.CylinderGeometry(0.05, 0.05, 0.2, 14), color("#f2c94c", { roughness: 0.4 }), -0.08, 0.1, 0, o);
    malla(new THREE.CylinderGeometry(0.055, 0.055, 0.26, 14), color("#f4f6f6", { roughness: 0.4 }), 0.06, 0.13, 0, o);
    malla(new THREE.CylinderGeometry(0.02, 0.02, 0.05, 10), color("#2a5fb0"), 0.06, 0.285, 0, o);
  } else if (tipo === "carpeta") {
    const c = caja(0.26, 0.015, 0.34, color("#b98b55"), -0.08, 0.01, 0, o);
    c.rotation.y = 0.2;
    caja(0.22, 0.004, 0.28, color("#ffffff"), -0.08, 0.02, 0, o).rotation.y = 0.2;
    malla(new THREE.CylinderGeometry(0.05, 0.045, 0.11, 16), color(colorAgente), 0.16, 0.055, 0.05, o);
  }
}

function crearAgente(a) {
  const p = PUESTOS[a.id];
  if (!p) return;
  const g = new THREE.Group();
  g.position.set(p.x, 0, p.z);
  g.lookAt(new THREE.Vector3(p.x * 0.35, 0, 9));
  scene.add(g);

  const matCamisa = color(a.color, { roughness: 0.7, emissive: a.color, emissiveIntensity: 0 });
  const matPiel = color(p.piel, { roughness: 0.6 });
  const matPelo = color(p.pelo, { roughness: 0.9 });
  const negro = color("#1d1d1b", { roughness: 0.3 });

  // silla
  caja(0.62, 0.08, 0.56, M.silla, 0, 0.5, -0.12, g);
  caja(0.64, 0.75, 0.08, M.silla, 0, 1.0, -0.42, g);
  malla(new THREE.CylinderGeometry(0.04, 0.04, 0.46, 10), M.patas, 0, 0.25, -0.12, g);
  malla(new THREE.CylinderGeometry(0.3, 0.3, 0.04, 20), M.patas, 0, 0.03, -0.12, g);

  // persona (sube un poco al pasar el mouse)
  const persona = new THREE.Group();
  g.add(persona);
  const torso = malla(new THREE.CapsuleGeometry(0.27, 0.36, 6, 16), matCamisa, 0, 0.98, -0.1, persona);
  torso.scale.set(1, 1, 0.78);
  malla(new THREE.CylinderGeometry(0.075, 0.08, 0.14, 12), matPiel, 0, 1.36, -0.08, persona);
  const cabezaY = 1.6;
  malla(new THREE.SphereGeometry(0.23, 28, 20), matPiel, 0, cabezaY, -0.05, persona);
  pelo(persona, p, matPelo, cabezaY);
  [-0.08, 0.08].forEach((x) => malla(new THREE.SphereGeometry(0.026, 10, 8), negro, x, cabezaY + 0.02, 0.165, persona));
  const boca = malla(new THREE.TorusGeometry(0.055, 0.012, 6, 14, Math.PI), color("#6b3a2a"), 0, cabezaY - 0.07, p.estilo === "barba" ? 0.19 : 0.168, persona);
  boca.rotation.z = Math.PI;
  if (p.lentes) {
    [-0.08, 0.08].forEach((x) => malla(new THREE.TorusGeometry(0.055, 0.01, 8, 20), negro, x, cabezaY + 0.02, 0.18, persona));
    caja(0.05, 0.01, 0.01, negro, 0, cabezaY + 0.03, 0.185, persona);
  }
  const brazos = [-1, 1].map((s) => {
    const brazo = new THREE.Group();
    brazo.position.set(0.3 * s, 1.16, -0.08);
    persona.add(brazo);
    const b = malla(new THREE.CapsuleGeometry(0.075, 0.34, 4, 10), matCamisa, 0, -0.2, 0, brazo);
    b.material = color(a.color, { roughness: 0.75 });
    b.material.color.multiplyScalar(0.82);
    malla(new THREE.SphereGeometry(0.075, 12, 10), matPiel, 0, -0.42, 0, brazo);
    brazo.rotation.x = -1.05;
    brazo.rotation.z = 0.12 * s;
    return brazo;
  });

  // escritorio
  caja(1.8, 0.07, 0.9, M.escritorio, 0, 0.78, 0.5, g);
  caja(1.7, 0.6, 0.04, M.panel, 0, 0.47, 0.92, g);
  [[-0.85, 0.08], [0.85, 0.08]].forEach(([x, z]) => caja(0.06, 0.75, 0.82, M.panel, x, 0.375, 0.5, g));
  caja(0.5, 0.02, 0.16, color("#3a4442"), 0, 0.825, 0.4, g);
  // monitor de espalda al público, con brillo de pantalla hacia el agente
  const mon = new THREE.Group();
  mon.position.set(-0.45, 0.81, 0.62);
  mon.rotation.y = 0.35;
  g.add(mon);
  caja(0.66, 0.4, 0.035, M.monitor, 0, 0.36, 0, mon);
  caja(0.05, 0.16, 0.04, M.monitor, 0, 0.1, 0.03, mon);
  caja(0.24, 0.02, 0.16, M.monitor, 0, 0.01, 0.03, mon);
  const matPant = new THREE.MeshStandardMaterial({ color: "#0b1110", emissive: a.color, emissiveIntensity: 0.25 });
  const pant = malla(new THREE.PlaneGeometry(0.6, 0.34), matPant, 0, 0.36, -0.019, mon);
  pant.rotation.y = Math.PI;
  pant.castShadow = false;
  pantallas.push(matPant);
  objetoEscritorio(p.objeto, g, a.color);

  // lámpara cálida de noche
  const luz = new THREE.PointLight("#ffd9a0", 0, 3.2, 1.6);
  luz.position.set(0, 2.1, 0.6);
  g.add(luz);
  lamparas.push(luz);

  g.traverse((o) => { if (o.isMesh) { o.userData.agente = a.id; clicables.push(o); } });

  // etiquetas HTML (placa y burbuja)
  const placa = document.createElement("button");
  placa.className = "placa3d";
  placa.style.setProperty("--c", a.color);
  placa.innerHTML = `<b>${a.nombre}</b><span>${a.rol}</span>`;
  placa.setAttribute("aria-label", `Hablar con ${a.nombre}, ${a.rol}`);
  placa.addEventListener("click", () => window.abrirChat?.(a.id));
  const burbuja = document.createElement("div");
  burbuja.className = "burbuja3d";
  burbuja.style.setProperty("--c", a.color);
  capa.append(burbuja, placa);

  agentes[a.id] = {
    g, persona, brazos, torso, matCamisa, matPant, placa, burbuja,
    anclaPlaca: new THREE.Vector3(0, 0.12, 0.96), anclaBurbuja: new THREE.Vector3(0, 2.18, -0.05),
    ocupado: false, fase: Math.random() * 6,
  };
}

/* ---------------- pizarra y notas ---------------- */
let fuentesListas = false;
document.fonts.load("700 40px Caveat").then(() => document.fonts.load("500 40px Caveat")).finally(() => {
  fuentesListas = true;
  if (ultimo) actualizar(ultimo);
});

function dibujarPizarra(pz) {
  const g = piz.ctx, W = 1280;
  g.fillStyle = "#fbfcfb"; g.fillRect(0, 0, W, 720);
  const f = (peso, tam) => `${peso} ${tam}px Caveat, "Segoe Print", cursive`;
  g.fillStyle = "#24302e"; g.font = f(700, 76); g.textBaseline = "alphabetic";
  g.fillText("Pizarra de hoy", 56, 100);
  g.strokeStyle = "#c8322f"; g.lineWidth = 6; g.lineCap = "round";
  g.beginPath(); g.moveTo(56, 118); g.quadraticCurveTo(200, 108, 320, 120); g.quadraticCurveTo(420, 128, 480, 114); g.stroke();
  g.textAlign = "right"; g.fillStyle = "#2a5fb0"; g.font = f(500, 50);
  g.fillText(new Date().toLocaleDateString("es-CL", { weekday: "long", day: "numeric", month: "long" }), W - 56, 96);
  g.textAlign = "left";
  const k = pz.kpi;
  [[k.sin_responder, "sin responder", k.sin_responder ? "#c8322f" : "#24302e"],
   [k.vencidos, "fuera de plazo", k.vencidos ? "#c8322f" : "#24302e"],
   [k.esperando_info, "falta info", "#2a5fb0"],
   [k.incidencias_abiertas, "incidencias", "#1d7f5c"]].forEach(([v, l, c], i) => {
    g.fillStyle = c; g.font = f(700, 120); g.fillText(String(v), 56 + i * 300, 250);
    g.fillStyle = "#24302e"; g.font = f(500, 46); g.fillText(l, 56 + i * 300, 298);
  });
  const x0 = 56, x1 = W - 56, base = 600, top = 360;
  const max = Math.max(1, ...pz.totales), paso = (x1 - x0) / pz.totales.length;
  g.fillStyle = "rgba(42, 95, 176, .82)";
  pz.totales.forEach((v, i) => {
    const h = (v / max) * (base - top);
    const x = x0 + i * paso + 10, w = paso - 22;
    g.beginPath(); g.roundRect(x, base - h, w, h, [8, 8, 0, 0]); g.fill();
  });
  g.strokeStyle = "#24302e"; g.lineWidth = 5;
  g.beginPath(); g.moveTo(x0, base + 4); g.quadraticCurveTo(W / 2, base + 10, x1, base + 2); g.stroke();
  g.fillStyle = "#24302e"; g.font = f(500, 40);
  g.textAlign = "right"; g.fillText("correos por día", x1, 350);
  g.fillText("hoy", x1 - 8, base + 48); g.textAlign = "left";
  const d0 = new Date(pz.dias[0] + "T12:00").toLocaleDateString("es-CL", { day: "numeric", month: "short" });
  g.fillText(d0, x0, base + 48);
  g.fillStyle = "#1d7f5c"; g.font = f(700, 50);
  g.fillText(`WhatsApp: ${pz.canales.whatsapp || 0}   ·   Instagram: ${pz.canales.instagram || 0}   por responder`, x0, 700);
  piz.t.needsUpdate = true;
}

function partir(texto, n, lineas) {
  const out = [""];
  for (const w of String(texto).split(/\s+/)) {
    if ((out[out.length - 1] + " " + w).trim().length > n) {
      if (out.length === lineas) { out[out.length - 1] += "…"; break; }
      out.push(w);
    } else out[out.length - 1] = (out[out.length - 1] + " " + w).trim();
  }
  return out;
}

function dibujarCorcho(tareas, nombres) {
  const g = cor.ctx;
  g.fillStyle = "#c99a66"; g.fillRect(0, 0, 640, 576);
  g.fillStyle = "rgba(120, 80, 40, .35)";
  for (let i = 0; i < 900; i++) g.fillRect((i * 151) % 640, (i * 89) % 576, 3, 3);
  const f = (peso, tam) => `${peso} ${tam}px Caveat, cursive`;
  g.save(); g.translate(320, 44); g.rotate(-0.03);
  g.fillStyle = "#fbfbf8"; g.fillRect(-90, -28, 180, 56);
  g.fillStyle = "#2c2a20"; g.font = f(700, 46); g.textAlign = "center"; g.fillText("Tareas", 0, 14);
  g.restore();
  const colores = ["#fde68a", "#bbf0d9", "#fbcfe8", "#c7e3fb", "#fde68a", "#fbcfe8"];
  const lista = tareas.slice(0, 6);
  if (!lista.length) {
    g.save(); g.translate(320, 300); g.rotate(-0.05);
    g.fillStyle = "#fde68a"; g.fillRect(-120, -100, 240, 200);
    g.fillStyle = "#2c2a20"; g.textAlign = "center"; g.font = f(700, 44); g.fillText("Sin tareas", 0, -20);
    g.font = f(500, 34); g.fillText("Pídele algo", 0, 30); g.fillText("a un agente", 0, 64);
    g.restore();
  }
  lista.forEach((t, i) => {
    const cx = 116 + (i % 3) * 204, cy = 200 + Math.floor(i / 3) * 236;
    g.save(); g.translate(cx, cy); g.rotate([-0.05, 0.04, -0.025, 0.045, -0.035, 0.03][i]);
    g.shadowColor = "rgba(0,0,0,.25)"; g.shadowBlur = 10; g.shadowOffsetY = 4;
    g.fillStyle = colores[i]; g.fillRect(-88, -100, 176, 206);
    g.shadowColor = "transparent";
    g.fillStyle = "#c8322f"; g.beginPath(); g.arc(0, -88, 9, 0, Math.PI * 2); g.fill();
    g.fillStyle = "#2c2a20"; g.textAlign = "left";
    g.font = f(700, 34); g.fillText(`#${t.id} ${nombres[t.agente] || t.agente}`, -76, -44);
    g.font = f(500, 30);
    partir(t.descripcion, 13, 3).forEach((l, j) => g.fillText(l, -76, -6 + j * 32));
    if (t.estado === "completada") {
      g.strokeStyle = "#1d7f5c"; g.lineWidth = 7; g.lineCap = "round";
      g.beginPath(); g.moveTo(40, 80); g.lineTo(54, 94); g.lineTo(78, 62); g.stroke();
    } else {
      g.font = f(700, 34); g.fillStyle = t.estado === "error" ? "#c8322f" : "#2c2a20";
      g.fillText(t.estado === "error" ? "!" : "…", 56, 96);
    }
    g.restore();
  });
  cor.t.needsUpdate = true;
}

/* ---------------- etiquetas, interacción y animación ---------------- */
let ultimo = null;
function actualizar(o) {
  ultimo = o;
  o.agentes.forEach((a) => {
    if (!agentes[a.id]) crearAgente(a);
    const ag = agentes[a.id];
    if (!ag) return;
    ag.ocupado = a.ocupado;
    ag.burbuja.classList.toggle("ocupado", a.ocupado);
    ag.burbuja.innerHTML = a.ocupado
      ? `Trabajando <span class="puntos"><i></i><i></i><i></i></span>`
      : a.carga ? `<b>${a.carga}</b> ${a.carga_texto}` : "Disponible";
  });
  if (fuentesListas) {
    dibujarPizarra(o.pizarra);
    dibujarCorcho(o.tareas, Object.fromEntries(o.agentes.map((a) => [a.id, a.nombre])));
  }
}

const ray = new THREE.Raycaster();
const puntero = new THREE.Vector2();
let hover = null, abajo = null, activo = null;

function objetivo(ev) {
  const r = canvas.getBoundingClientRect();
  puntero.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(puntero, camera);
  const hit = ray.intersectObjects(clicables, false)[0];
  if (!hit) return null;
  if (hit.object.userData.agente) return { tipo: "agente", id: hit.object.userData.agente };
  return { tipo: hit.object.userData.tipo };
}

canvas.addEventListener("pointermove", (ev) => {
  const o = objetivo(ev);
  hover = o;
  canvas.style.cursor = o ? "pointer" : "grab";
});
canvas.addEventListener("pointerleave", () => (hover = null));
canvas.addEventListener("pointerdown", (ev) => (abajo = { x: ev.clientX, y: ev.clientY }));
canvas.addEventListener("pointerup", (ev) => {
  if (!abajo || Math.hypot(ev.clientX - abajo.x, ev.clientY - abajo.y) > 6) return;
  const o = objetivo(ev);
  if (!o) return;
  if (o.tipo === "agente") window.abrirChat?.(o.id);
  else if (o.tipo === "pizarra") window.abrirTablero?.();
  else if (o.tipo === "corcho") window.abrirTareas?.();
});

const v = new THREE.Vector3();
function proyectar(el, ancla, padre) {
  v.copy(ancla);
  padre.localToWorld(v);
  v.project(camera);
  if (v.z > 1) { el.style.display = "none"; return; }
  el.style.display = "";
  const x = ((v.x + 1) / 2) * canvas.clientWidth, y = ((1 - v.y) / 2) * canvas.clientHeight;
  el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -100%)`;
}

// vuelo de cámara
let vuelo = null;
function volar(destPos, destTarget, ms = 900) {
  return new Promise((resolve) => {
    if (reducido) { camera.position.copy(destPos); controls.target.copy(destTarget); resolve(); return; }
    vuelo = { p0: camera.position.clone(), t0: controls.target.clone(), p1: destPos, t1: destTarget, ini: performance.now(), ms, resolve };
  });
}
function enfocar(id) {
  activo = id;
  if (!id || !agentes[id]) return volar(posHome(), HOME_TARGET.clone());
  const t = new THREE.Vector3(0, 1.3, 0.3);
  agentes[id].g.localToWorld(t);
  const dir = camera.position.clone().sub(controls.target).normalize();
  // con el chat abierto a la derecha, corre el encuadre para que el agente quede visible a la izquierda
  if (innerWidth > 900) {
    const derecha = new THREE.Vector3().crossVectors(dir, camera.up).normalize().multiplyScalar(-1.7);
    t.add(derecha);
  }
  return volar(t.clone().add(dir.multiplyScalar(7.5)), t);
}
function volarAPizarra() {
  const t = pizarraGrupo.position.clone();
  return volar(t.clone().add(new THREE.Vector3(0, 0, 4.4 * Math.max(1, 1.5 / camera.aspect))), t, 750);
}

function redimensionar() {
  const w = wrap.clientWidth, h = wrap.clientHeight;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
new ResizeObserver(redimensionar).observe(wrap);
redimensionar();
camera.position.copy(posHome());

const reloj3 = new THREE.Clock();
function cuadro() {
  const dt = reloj3.getDelta(), t = reloj3.elapsedTime;
  if (vuelo) {
    const k = Math.min(1, (performance.now() - vuelo.ini) / vuelo.ms);
    const e = 1 - Math.pow(1 - k, 3);
    camera.position.lerpVectors(vuelo.p0, vuelo.p1, e);
    controls.target.lerpVectors(vuelo.t0, vuelo.t1, e);
    if (k >= 1) { const r = vuelo.resolve; vuelo = null; r(); }
  } else controls.update();
  camera.lookAt(controls.target);

  for (const [id, ag] of Object.entries(agentes)) {
    const resaltado = (hover?.tipo === "agente" && hover.id === id) || activo === id;
    ag.persona.position.y += ((resaltado ? 0.07 : 0) - ag.persona.position.y) * Math.min(1, dt * 10);
    ag.matCamisa.emissiveIntensity += ((resaltado ? 0.18 : 0) - ag.matCamisa.emissiveIntensity) * Math.min(1, dt * 8);
    if (!reducido) {
      ag.torso.scale.y = 1 + Math.sin(t * 1.6 + ag.fase) * 0.012;
      const tecleo = ag.ocupado ? Math.sin(t * 18 + ag.fase) * 0.09 : 0;
      ag.brazos[0].rotation.x = -1.05 + tecleo;
      ag.brazos[1].rotation.x = -1.05 - tecleo;
      ag.matPant.emissiveIntensity = (esOscuro() ? PALETAS.noche.pantalla : PALETAS.dia.pantalla) * (ag.ocupado ? 1.3 + Math.sin(t * 6) * 0.3 : 1);
    }
    proyectar(ag.placa, ag.anclaPlaca, ag.g);
    proyectar(ag.burbuja, ag.anclaBurbuja, ag.g);
    ag.placa.classList.toggle("activo", resaltado);
  }
  const sobrePizarra = hover?.tipo === "pizarra";
  pizarraMalla.material.emissive.set(sobrePizarra ? "#2a78d6" : "#000");
  pizarraMalla.material.emissiveIntensity = sobrePizarra ? 0.12 : 0;
  corchoMalla.material.emissive.set(hover?.tipo === "corcho" ? "#2a78d6" : "#000");
  corchoMalla.material.emissiveIntensity = hover?.tipo === "corcho" ? 0.15 : 0;

  renderer.render(scene, camera);
  requestAnimationFrame(cuadro);
}

aplicarPaleta();
dibujarReloj();
setInterval(dibujarReloj, 20000);
mqOscuro.addEventListener("change", aplicarPaleta);
requestAnimationFrame(cuadro);

window.escena3d = { actualizar, enfocar, volarAPizarra };
if (window.ultimaOficina) actualizar(window.ultimaOficina);
