/* Oficina virtual Lustig&Sons - dashboard */
const CATS = ["cliente", "proveedor", "trabajador", "incidencia", "otro"];
const CAT_NOMBRE = { cliente: "Clientes", proveedor: "Proveedores", trabajador: "Trabajadores", incidencia: "Incidencias", otro: "Otros" };
const CAT_UNO = { cliente: "Cliente", proveedor: "Proveedor", trabajador: "Trabajador", incidencia: "Incidencia", otro: "Otro" };
const ESTADO_NOMBRE = { pendiente: "Sin responder", esperando_info: "Esperando info", respondido: "Respondido", resuelto: "Resuelto", informativo: "Informativo" };
const TIPO_INFORME = { manana: "Informe de la mañana", tarde: "Informe de la tarde", manual: "Informe al momento" };

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const colorCat = (c) => css(`--s-${c}`);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));

const estado = { filtro: "abiertos", categoria: "", buscar: "", correos: [], informes: [], informeSel: null, graficos: {} };

async function api(ruta, opciones = {}) {
  const r = await fetch(ruta, { headers: { "Content-Type": "application/json" }, ...opciones });
  if (!r.ok) {
    const err = await r.json().catch(() => ({}));
    throw new Error(err.detail || `Error ${r.status}`);
  }
  return r.json();
}

function aviso(texto) {
  const a = $("#aviso");
  a.textContent = texto;
  a.classList.add("ver");
  clearTimeout(aviso.t);
  aviso.t = setTimeout(() => a.classList.remove("ver"), 2800);
}

function espera(h) {
  if (h < 1) return `${Math.max(1, Math.round(h * 60))} min`;
  if (h < 48) return `${Math.round(h)} h`;
  return `${Math.round(h / 24)} días`;
}

function fechaCorta(iso) {
  return new Date(iso).toLocaleString("es-CL", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

/* Markdown mínimo: títulos, listas, negritas, párrafos */
function md(texto) {
  const out = [];
  let lista = false;
  for (const linea of String(texto).split("\n")) {
    let t = esc(linea).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
    if (/^\s*[-*] /.test(t)) {
      if (!lista) { out.push("<ul>"); lista = true; }
      out.push(`<li>${t.replace(/^\s*[-*] /, "")}</li>`);
      continue;
    }
    if (lista) { out.push("</ul>"); lista = false; }
    if (t.startsWith("### ")) out.push(`<h3>${t.slice(4)}</h3>`);
    else if (t.startsWith("## ")) out.push(`<h3>${t.slice(3)}</h3>`);
    else if (t.startsWith("# ")) out.push(`<h3>${t.slice(2)}</h3>`);
    else if (t.trim()) out.push(`<p>${t}</p>`);
  }
  if (lista) out.push("</ul>");
  return out.join("");
}

/* ---------------- navegación ---------------- */
function irA(vista) {
  $$(".vista").forEach((v) => (v.hidden = v.id !== `vista-${vista}`));
  $$(".nav-item").forEach((b) => b.classList.toggle("activo", b.dataset.vista === vista));
  if (vista === "bandeja") cargarCorreos();
  if (vista === "informes") cargarInformes();
  if (vista === "config") cargarConexiones();
  history.replaceState(null, "", `#${vista}`);
}

function filtrarBandeja(filtro, categoria = "") {
  estado.filtro = filtro;
  estado.categoria = categoria;
  $$("#f-estado button").forEach((b) => b.classList.toggle("on", b.dataset.v === filtro));
  $("#f-categoria").value = categoria;
  irA("bandeja");
}

/* ---------------- resumen ---------------- */
function saludo() {
  const h = new Date().getHours();
  $("#saludo").textContent = h < 12 ? "Buenos días" : h < 20 ? "Buenas tardes" : "Buenas noches";
  $("#fecha-hoy").textContent = new Date().toLocaleDateString("es-CL", { weekday: "long", day: "numeric", month: "long" });
}

function pintarKpis(k) {
  const items = [
    { v: k.sin_responder, n: "Sin responder", f: "pendiente" },
    { v: k.vencidos, n: "Fuera de plazo", f: "vencidos", critico: k.vencidos > 0 },
    { v: k.esperando_info, n: "Con info pendiente", f: "esperando_info" },
    { v: k.incidencias_abiertas, n: "Incidencias abiertas", f: "abiertos", cat: "incidencia" },
    { v: k.recibidos_hoy, n: "Recibidos hoy", f: "" },
    { v: k.tiempo_respuesta_h ?? "—", u: k.tiempo_respuesta_h != null ? "h" : "", n: `Respuesta media${k.tasa_respuesta != null ? ` · ${k.tasa_respuesta}% respondido` : ""}`, f: "" },
  ];
  $("#kpis").innerHTML = items.map((i, idx) => `
    <button class="kpi ${i.critico ? "critico" : ""}" data-i="${idx}">
      <div class="kpi-valor">${i.v}${i.u ? `<small>${i.u}</small>` : ""}</div>
      <div class="kpi-nombre">${i.n}</div>
    </button>`).join("");
  $$("#kpis .kpi").forEach((b) => b.addEventListener("click", () => {
    const i = items[b.dataset.i];
    filtrarBandeja(i.f === "" ? "" : i.f, i.cat || "");
  }));
  $("#nav-abiertos").textContent = k.sin_responder || "";
}

function pintarCola(correos) {
  const orden = { alta: 0, media: 1, baja: 2 };
  const cola = correos
    .filter((c) => ["pendiente", "esperando_info"].includes(c.estado))
    .sort((a, b) => (b.vencido - a.vencido) || (orden[a.prioridad] - orden[b.prioridad]) || (b.edad_horas - a.edad_horas))
    .slice(0, 7);
  $("#cola").innerHTML = cola.length ? cola.map((c) => `
    <li class="cola-item" tabindex="0" data-id="${esc(c.id)}">
      <span class="punto" style="--c:${colorCat(c.categoria)}" title="${CAT_UNO[c.categoria]}"></span>
      <div><strong>${esc(c.remitente)}</strong><span>${esc(c.asunto)}</span></div>
      <time class="${c.vencido ? "vencido" : ""}">${c.vencido ? "Vencido · " : ""}${espera(c.edad_horas)}</time>
    </li>`).join("") : `<li class="vacio">La bandeja está al día.</li>`;
  $$("#cola .cola-item").forEach((li) => {
    li.addEventListener("click", () => abrirCorreo(li.dataset.id));
    li.addEventListener("keydown", (e) => e.key === "Enter" && abrirCorreo(li.dataset.id));
  });
}

function baseOpciones(extra = {}) {
  const tinta2 = css("--tinta-2"), grid = css("--grid");
  return {
    responsive: true, maintainAspectRatio: false, animation: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { display: false },
      tooltip: {
        backgroundColor: css("--superficie"), titleColor: css("--tinta"), bodyColor: css("--tinta"),
        borderColor: css("--linea"), borderWidth: 1, padding: 10, boxPadding: 4, usePointStyle: true,
      },
    },
    scales: {
      x: { grid: { display: false }, border: { color: css("--eje") }, ticks: { color: tinta2 } },
      y: { grid: { color: grid }, border: { display: false }, ticks: { color: tinta2, precision: 0 }, beginAtZero: true },
    },
    ...extra,
  };
}

function grafico(id, config) {
  estado.graficos[id]?.destroy();
  estado.graficos[id] = new Chart($(`#${id}`), config);
}

function pintarGraficos(m) {
  const sup = css("--superficie");
  Chart.defaults.font.family = css("--f-texto");
  Chart.defaults.font.size = 12;

  // 1. Volumen diario apilado
  const etiquetas = m.volumen_diario.dias.map((d) => new Date(d + "T12:00").toLocaleDateString("es-CL", { day: "numeric", month: "short" }));
  const op1 = baseOpciones();
  op1.scales.x.stacked = true; op1.scales.y.stacked = true;
  grafico("g-volumen", {
    type: "bar",
    data: {
      labels: etiquetas,
      datasets: CATS.map((c) => ({
        label: CAT_NOMBRE[c], data: m.volumen_diario.series[c],
        backgroundColor: colorCat(c), borderColor: sup, borderWidth: { top: 2 }, borderSkipped: "bottom",
        borderRadius: 2, maxBarThickness: 34,
      })),
    },
    options: op1,
  });
  $("#leyenda-volumen").innerHTML = CATS.map((c) => `<span><i style="--c:${colorCat(c)}"></i>${CAT_NOMBRE[c]}</span>`).join("");

  // 2. Abiertos por tipo (barras horizontales, color = tipo, nombre en el eje)
  const abiertos = m.por_categoria.filter((c) => c.categoria !== "otro");
  const op2 = baseOpciones({ indexAxis: "y" });
  op2.interaction = { mode: "nearest", intersect: true, axis: "y" };
  [op2.scales.x, op2.scales.y] = [
    { grid: { color: css("--grid") }, border: { display: false }, ticks: { color: css("--tinta-2"), precision: 0 }, beginAtZero: true },
    { grid: { display: false }, border: { color: css("--eje") }, ticks: { color: css("--tinta") } },
  ];
  op2.onClick = (_, el) => el.length && filtrarBandeja("abiertos", abiertos[el[0].index].categoria);
  grafico("g-categoria", {
    type: "bar",
    data: { labels: abiertos.map((c) => CAT_NOMBRE[c.categoria]),
      datasets: [{ label: "Abiertos", data: abiertos.map((c) => c.abiertos), backgroundColor: abiertos.map((c) => colorCat(c.categoria)), borderRadius: 4, borderSkipped: "start", maxBarThickness: 28 }] },
    options: op2,
  });

  // 3. Antigüedad de lo sin responder (una sola serie)
  grafico("g-antiguedad", {
    type: "bar",
    data: { labels: m.antiguedad_pendientes.map((a) => a.tramo),
      datasets: [{ label: "Correos", data: m.antiguedad_pendientes.map((a) => a.cantidad), backgroundColor: css("--marca"), borderRadius: 4, borderSkipped: "bottom", maxBarThickness: 44 }] },
    options: baseOpciones(),
  });

  // 4. Tiempo de respuesta por tipo
  const tr = m.tiempo_respuesta_categoria.filter((t) => t.horas != null);
  const op4 = baseOpciones({ indexAxis: "y" });
  op4.interaction = { mode: "nearest", intersect: true, axis: "y" };
  [op4.scales.x, op4.scales.y] = [
    { grid: { color: css("--grid") }, border: { display: false }, ticks: { color: css("--tinta-2"), callback: (v) => `${v} h` }, beginAtZero: true },
    { grid: { display: false }, border: { color: css("--eje") }, ticks: { color: css("--tinta") } },
  ];
  op4.plugins.tooltip.callbacks = { label: (ctx) => ` ${ctx.parsed.x} horas en promedio` };
  grafico("g-tiempo", {
    type: "bar",
    data: { labels: tr.map((t) => CAT_NOMBRE[t.categoria]),
      datasets: [{ label: "Horas", data: tr.map((t) => t.horas), backgroundColor: tr.map((t) => colorCat(t.categoria)), borderRadius: 4, borderSkipped: "start", maxBarThickness: 28 }] },
    options: op4,
  });

  // 5. Ranking de remitentes
  $("#ranking").innerHTML = m.top_remitentes_abiertos.length
    ? m.top_remitentes_abiertos.map((r) => `<li><span>${esc(r.nombre)}</span><b>${r.cantidad}</b></li>`).join("")
    : `<li class="vacio">Nadie espera respuesta.</li>`;
}

async function pintarParte() {
  const lista = await api("/api/informes?limite=1");
  if (!lista.length) return;
  const inf = lista[0];
  $("#parte-titulo").textContent = TIPO_INFORME[inf.tipo] || "Parte del día";
  $("#parte-hora").textContent = fechaCorta(inf.creado_en);
  $("#parte-cuerpo").innerHTML = md(inf.contenido);
}

async function cargarResumen() {
  const [m, correos] = await Promise.all([api("/api/metricas?dias=14"), api("/api/correos?dias=14")]);
  pintarKpis(m.kpi);
  pintarCola(correos);
  pintarGraficos(m);
  await pintarParte();
}

/* ---------------- bandeja ---------------- */
async function cargarCorreos() {
  const p = new URLSearchParams({ dias: 30 });
  if (estado.filtro) p.set("estado", estado.filtro);
  if (estado.categoria) p.set("categoria", estado.categoria);
  estado.correos = await api(`/api/correos?${p}`);
  pintarTabla();
}

function pintarTabla() {
  const q = estado.buscar.toLowerCase();
  const filas = estado.correos.filter((c) => !q || `${c.remitente} ${c.de_nombre} ${c.asunto}`.toLowerCase().includes(q));
  $("#tabla-correos").innerHTML = filas.length ? filas.map((c) => `
    <tr data-id="${esc(c.id)}" tabindex="0">
      <td><div class="remit"><span class="punto" style="--c:${c.prioridad === "alta" ? css("--critico") : c.prioridad === "media" ? css("--alerta") : css("--tinta-3")}" title="Prioridad ${c.prioridad}"></span>
        <div>${esc(c.remitente)}<small>${esc(c.de_nombre)} · prioridad ${c.prioridad}</small></div></div></td>
      <td class="asunto">${esc(c.asunto)}<span>${esc(c.resumen)}</span>
        ${c.info_faltante.length ? `<em class="falta">Falta: ${esc(c.info_faltante.join(", "))}</em>` : ""}</td>
      <td><span class="etq" style="--c:${colorCat(c.categoria)}">${CAT_UNO[c.categoria]}</span><br><small>${esc(c.subcategoria)}</small></td>
      <td class="num ${c.vencido ? "vencido-txt" : ""}">${espera(c.edad_horas)}</td>
      <td><span class="estado ${c.estado}">${c.vencido ? "Vencido" : ESTADO_NOMBRE[c.estado]}</span></td>
    </tr>`).join("") : `<tr><td colspan="5" class="vacio">No hay correos con este filtro. Prueba con "Todos".</td></tr>`;
  $$("#tabla-correos tr[data-id]").forEach((tr) => {
    tr.addEventListener("click", () => abrirCorreo(tr.dataset.id));
    tr.addEventListener("keydown", (e) => e.key === "Enter" && abrirCorreo(tr.dataset.id));
  });
}

/* ---------------- detalle ---------------- */
function erpHtml(erp) {
  const filas = [];
  if (erp.cliente) filas.push(["Cliente", `${erp.cliente.nombre} (${erp.cliente.rut})`], ["Saldo pendiente", `$${Number(erp.cliente.saldo_pendiente || 0).toLocaleString("es-CL")}`], ["Ejecutivo", erp.cliente.ejecutivo]);
  if (erp.proveedor) filas.push(["Proveedor", `${erp.proveedor.nombre} (${erp.proveedor.rut})`], ["OC abiertas", erp.proveedor.ordenes_abiertas]);
  (erp.pedidos || []).forEach((p) => filas.push([`Pedido ${p.numero}`, `${p.estado} · $${Number(p.monto || 0).toLocaleString("es-CL")} · despacho ${p.fecha_despacho}`]));
  (erp.stock || []).forEach((s) => filas.push([`Stock ${s.sku}`, `${s.stock} u. en ${s.bodega}`]));
  if (erp.error) filas.push(["ERP", `No respondió: ${erp.error}`]);
  return filas.length ? `<dl class="erp">${filas.map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(b)}</dd>`).join("")}</dl>` : `<p class="vacio">Sin datos del ERP para este correo.</p>`;
}

async function abrirCorreo(id) {
  const { correo: c, hilo } = await api(`/api/correos/${encodeURIComponent(id)}/hilo`);
  $("#panel-contenido").innerHTML = `
    <span class="etq" style="--c:${colorCat(c.categoria)}">${CAT_UNO[c.categoria]} · ${esc(c.subcategoria)}</span>
    <h2 id="panel-asunto">${esc(c.asunto)}</h2>
    <div class="meta">${esc(c.remitente)} &lt;${esc(c.de_email)}&gt;<br>
      ${fechaCorta(c.fecha)} · espera ${espera(c.edad_horas)} (plazo ${c.sla_horas} h) ·
      <span class="estado ${c.estado}">${c.vencido ? "Vencido" : ESTADO_NOMBRE[c.estado]}</span></div>
    <div class="resumen">${esc(c.resumen)}</div>
    ${c.info_faltante.length ? `<section><h3>Falta información</h3><ul class="faltante">${c.info_faltante.map((f) => `<li>${esc(f)}</li>`).join("")}</ul></section>` : ""}
    ${c.acciones.length ? `<section><h3>Qué hacer</h3><ul>${c.acciones.map((a) => `<li>${esc(a)}</li>`).join("")}</ul></section>` : ""}
    <section><h3>Datos del ERP</h3>${erpHtml(c.erp || {})}</section>
    <div class="acciones-btn">
      <button class="btn" data-acc="borrador">Redactar respuesta</button>
      <button class="btn btn-sec" data-acc="respondido">Marcar respondido</button>
      <button class="btn btn-sec" data-acc="resuelto">Marcar resuelto</button>
      ${c.estado_manual ? `<button class="btn btn-sec" data-acc="auto">Volver a automático</button>` : ""}
    </div>
    <section id="zona-borrador">${c.borrador ? `<h3>Borrador</h3><textarea class="borrador">${esc(c.borrador)}</textarea>` : ""}</section>
    <section><h3>Conversación</h3>${hilo.map((m) => `
      <div class="mensaje ${m.carpeta}"><header>${m.carpeta === "enviado" ? "Enviado" : "Recibido"} · ${esc(m.de_nombre)} · ${fechaCorta(m.fecha)}</header>${esc(m.cuerpo)}</div>`).join("")}</section>`;
  $$("#panel-contenido [data-acc]").forEach((b) => b.addEventListener("click", () => accion(c.id, b.dataset.acc, b)));
  $("#velo").hidden = false;
  $("#panel").hidden = false;
  $("#panel-cerrar").focus();
}

function cerrarPanel() {
  $("#velo").hidden = true;
  $("#panel").hidden = true;
}

async function accion(id, acc, boton) {
  boton.disabled = true;
  try {
    if (acc === "borrador") {
      boton.textContent = "Redactando…";
      const { borrador } = await api(`/api/correos/${encodeURIComponent(id)}/borrador`, { method: "POST" });
      $("#zona-borrador").innerHTML = `<h3>Borrador</h3><textarea class="borrador">${esc(borrador)}</textarea>
        <button class="link" id="copiar">Copiar texto</button>`;
      $("#copiar").addEventListener("click", () => navigator.clipboard.writeText($(".borrador").value).then(() => aviso("Borrador copiado")));
      boton.textContent = "Redactar de nuevo";
    } else {
      await api(`/api/correos/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify({ estado: acc }) });
      aviso(acc === "auto" ? "Estado automático restablecido" : `Marcado como ${ESTADO_NOMBRE[acc].toLowerCase()}`);
      cerrarPanel();
      refrescar();
    }
  } catch (e) {
    aviso(e.message);
  } finally {
    boton.disabled = false;
  }
}

/* ---------------- informes ---------------- */
async function cargarInformes() {
  estado.informes = await api("/api/informes?limite=30");
  if (!estado.informeSel && estado.informes.length) estado.informeSel = estado.informes[0].id;
  $("#informes-lista").innerHTML = estado.informes.map((i) => `
    <li><button data-id="${i.id}" class="${i.id === estado.informeSel ? "on" : ""}">
      <b>${TIPO_INFORME[i.tipo]}</b><small>${fechaCorta(i.creado_en)}</small></button></li>`).join("")
    || `<li class="vacio">Aún no hay informes.</li>`;
  $$("#informes-lista button").forEach((b) => b.addEventListener("click", () => { estado.informeSel = +b.dataset.id; cargarInformes(); }));
  const sel = estado.informes.find((i) => i.id === estado.informeSel);
  $("#informe-detalle").innerHTML = sel ? `<div class="parte-cab"><h2>${TIPO_INFORME[sel.tipo]}</h2><span class="parte-hora">${fechaCorta(sel.creado_en)}</span></div>${md(sel.contenido)}` : "";
}

async function generarInforme(boton) {
  const original = boton.textContent;
  boton.disabled = true;
  boton.textContent = "Preparando informe…";
  try {
    const inf = await api("/api/informes", { method: "POST", body: JSON.stringify({ tipo: "manual" }) });
    estado.informeSel = inf.id;
    aviso("Informe listo");
    await refrescar();
    if (!$("#vista-informes").hidden) cargarInformes();
  } catch (e) {
    aviso(e.message);
  } finally {
    boton.disabled = false;
    boton.textContent = original;
  }
}

/* ---------------- conexiones ---------------- */
let ESTADO_SRV = null;

function pintarModo(s) {
  const correo = { demo: "Correo de prueba", imap: "Correo IMAP", graph: "Microsoft 365" }[s.correo];
  const erp = s.erp === "demo" ? "ERP de prueba" : "ERP conectado";
  $("#modo").innerHTML = `<b>${correo}</b> · ${erp}<br>${s.claude ? "Análisis con Claude" : "Análisis por reglas"}`;
  $("#empresa").textContent = s.empresa;
  const u = s.ultima_sync?.fecha;
  $("#ultima-sync").textContent = s.ultima_sync?.error ? `Error al leer el correo: ${s.ultima_sync.error}` : u ? `Revisado ${fechaCorta(u)}` : "";
  $("#horarios-informe").textContent = `Se generan solos a las ${s.horarios.manana} y a las ${s.horarios.tarde}, de lunes a sábado.`;
}

async function cargarConexiones() {
  const s = ESTADO_SRV = await api("/api/estado");
  const prox = (k) => s.proximas[k] ? fechaCorta(s.proximas[k]) : "—";
  const tarjeta = (titulo, on, textoOn, textoOff) => `
    <article class="conexion"><h3>${titulo}<span class="chip ${on ? "on" : "off"}">${on ? "Conectado" : "Modo prueba"}</span></h3>
    ${on ? textoOn : textoOff}</article>`;
  $("#conexiones").innerHTML = [
    tarjeta("Correo", s.correo !== "demo",
      `<p>Leyendo la bandeja vía <b>${s.correo === "graph" ? "Microsoft 365" : "IMAP"}</b> cada ${s.sync_cada_minutos} minutos.</p>`,
      `<p>Estás viendo correos de ejemplo. Para conectar el correo real, en el archivo <code>.env</code> define <code>EMAIL_PROVIDER=imap</code> (Gmail, cPanel, Outlook) o <code>graph</code> (Microsoft 365) y completa usuario y contraseña de aplicación.</p>`),
    tarjeta("ERP", s.erp !== "demo",
      `<p>Consultando pedidos, clientes, proveedores y stock en el ERP.</p>`,
      `<p>Los datos de pedidos y stock son de ejemplo. Define <code>ERP_PROVIDER=rest</code>, <code>ERP_BASE_URL</code> y <code>ERP_API_KEY</code>, y ajusta las rutas <code>ERP_PATH_*</code> a tu ERP.</p>`),
    tarjeta("Análisis con Claude", s.claude,
      `<p>Clasificación, informes y borradores con <b>${esc(s.modelo)}</b>.</p>`,
      `<p>Se usa un clasificador por palabras clave. Agrega <code>ANTHROPIC_API_KEY</code> en <code>.env</code> para clasificar con IA, redactar informes y borradores.</p>`),
    `<article class="conexion"><h3>Horarios</h3>
      <p>Informe de la mañana: <b>${s.horarios.manana}</b> (próximo ${prox("informe_manana")})</p>
      <p>Informe de la tarde: <b>${s.horarios.tarde}</b> (próximo ${prox("informe_tarde")})</p>
      <p>Próxima revisión del correo: ${prox("sync")}</p>
      <p>Plazos de respuesta: alta ${s.sla.alta} h · media ${s.sla.media} h · baja ${s.sla.baja} h</p></article>`,
  ].join("");
}

/* ---------------- arranque ---------------- */
async function refrescar() {
  try {
    const s = ESTADO_SRV = await api("/api/estado");
    pintarModo(s);
    await cargarResumen();
    if (!$("#vista-bandeja").hidden) cargarCorreos();
  } catch (e) {
    aviso(`No se pudo cargar: ${e.message}`);
  }
}

function enlazar() {
  $$(".nav-item").forEach((b) => b.addEventListener("click", () => irA(b.dataset.vista)));
  $$("[data-ir]").forEach((b) => b.addEventListener("click", () => filtrarBandeja(b.dataset.filtro || "abiertos")));
  $$("#f-estado button").forEach((b) => b.addEventListener("click", () => { estado.filtro = b.dataset.v; $$("#f-estado button").forEach((x) => x.classList.toggle("on", x === b)); cargarCorreos(); }));
  $("#f-categoria").addEventListener("change", (e) => { estado.categoria = e.target.value; cargarCorreos(); });
  $("#f-buscar").addEventListener("input", (e) => { estado.buscar = e.target.value; pintarTabla(); });
  $("#btn-informe").addEventListener("click", (e) => generarInforme(e.currentTarget));
  $("#btn-informe-2").addEventListener("click", (e) => generarInforme(e.currentTarget));
  $("#btn-sync").addEventListener("click", async (e) => {
    const b = e.currentTarget;
    b.disabled = true; b.textContent = "Revisando…";
    try {
      const r = await api("/api/sincronizar", { method: "POST" });
      aviso(r.error ? `Error: ${r.error}` : r.nuevos ? `${r.nuevos} correos nuevos` : "No hay correos nuevos");
      await refrescar();
    } finally {
      b.disabled = false; b.textContent = "Revisar correo ahora";
    }
  });
  $("#velo").addEventListener("click", cerrarPanel);
  $("#panel-cerrar").addEventListener("click", cerrarPanel);
  document.addEventListener("keydown", (e) => e.key === "Escape" && cerrarPanel());
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => cargarResumen());
}

saludo();
enlazar();
const inicial = location.hash.slice(1);
refrescar().then(() => { if (["bandeja", "informes", "config"].includes(inicial)) irA(inicial); });
setInterval(refrescar, 5 * 60 * 1000);
// El primer arranque sincroniza en segundo plano: reintenta pronto para mostrar los datos.
setTimeout(refrescar, 4000);
