/* Oficina visual Lustig&Sons: escena, chat con agentes, tareas y tablero */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));

const ESTADO_TAREA = { pendiente: "En cola", en_curso: "Trabajando", completada: "Lista", error: "Con error" };
const ESTADO_MSG = { pendiente: "Sin responder", borrador: "Borrador listo", respondido: "Respondido", ignorado: "Ignorado" };

const st = { agentes: {}, actual: null, tab: "conversacion", ultimoChat: 0, enviando: false, oficina: null, etiquetas: {} };

async function api(ruta, opciones = {}) {
  const r = await fetch(ruta, { headers: { "Content-Type": "application/json" }, ...opciones });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new Error(e.detail || `Error ${r.status}`);
  }
  return r.json();
}

function aviso(t) {
  const a = $("#aviso");
  a.textContent = t;
  a.classList.add("ver");
  clearTimeout(aviso.t);
  aviso.t = setTimeout(() => a.classList.remove("ver"), 2800);
}

function hace(iso) {
  const min = (Date.now() - new Date(iso)) / 60000;
  if (min < 1) return "recién";
  if (min < 60) return `hace ${Math.round(min)} min`;
  if (min < 48 * 60) return `hace ${Math.round(min / 60)} h`;
  return `hace ${Math.round(min / 1440)} días`;
}

function md(texto) {
  const out = [];
  let lista = false;
  for (const linea of String(texto).split("\n")) {
    let t = esc(linea).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|\s)_(.+?)_(\s|$)/g, "$1<em>$2</em>$3");
    if (/^\s*([-*]|\d+\.) /.test(t)) {
      if (!lista) { out.push("<ul>"); lista = true; }
      out.push(`<li>${t.replace(/^\s*([-*]|\d+\.) /, "")}</li>`);
      continue;
    }
    if (lista) { out.push("</ul>"); lista = false; }
    if (/^#{1,4} /.test(t)) out.push(`<h4>${t.replace(/^#{1,4} /, "")}</h4>`);
    else if (t.trim()) out.push(`<p>${t}</p>`);
  }
  if (lista) out.push("</ul>");
  return out.join("");
}

function equipo(lista) {
  $("#equipo-lista").innerHTML = lista.map((a) => `
    <li><button data-id="${a.id}" style="--c:${a.color}">
      <span class="ini">${esc(a.nombre[0])}</span>
      <span><b>${esc(a.nombre)}</b><small>${esc(a.rol)}</small>
      <em>${a.ocupado ? "Trabajando…" : a.carga ? `${a.carga} ${esc(a.carga_texto)}` : "Disponible"}</em></span>
    </button></li>`).join("");
  $$("#equipo-lista button").forEach((b) => b.addEventListener("click", () => abrirChat(b.dataset.id)));
}

async function cargarOficina() {
  try {
    const o = st.oficina = await api("/api/oficina");
    o.agentes.forEach((a) => {
      st.agentes[a.id] = { ...st.agentes[a.id], ...a };
      a.habilidades.forEach((h) => (st.etiquetas[h.id] = h.nombre));
    });
    $("#modo-basico").hidden = o.claude;
    window.ultimaOficina = o;
    window.escena3d?.actualizar(o);
    equipo(o.agentes);
    if (st.actual) actualizarCabecera();
  } catch (e) {
    aviso(`No se pudo cargar la oficina: ${e.message}`);
  }
}

/* ======================= chat ======================= */
function actualizarCabecera() {
  const a = st.agentes[st.actual];
  $("#chat-rol").textContent = a.ocupado ? `${a.rol} · trabajando…` : a.rol;
  const pend = a.id === "whatsapp" || a.id === "instagram" ? a.carga : 0;
  $("#tab-mensajes").innerHTML = `Mensajes${pend ? `<span class="cuenta">${pend}</span>` : ""}`;
}

function abrirChat(id) {
  const a = st.agentes[id];
  if (!a) return;
  st.actual = id;
  st.ultimoChat = 0;
  const chat = $("#chat");
  chat.style.setProperty("--c", a.color);
  $("#chat-avatar").textContent = a.nombre[0];
  $("#chat-nombre").textContent = a.nombre;
  $("#chat-descripcion").textContent = a.descripcion;
  $("#chat-habilidades").innerHTML = a.habilidades.map((h) => `<li>${esc(h.nombre)}</li>`).join("");
  $("#tab-mensajes").hidden = !(id === "whatsapp" || id === "instagram");
  $("#sugerencias").innerHTML = a.sugerencias.map((s) => `<button type="button">${esc(s)}</button>`).join("");
  $$("#sugerencias button").forEach((b) => b.addEventListener("click", () => enviar(b.textContent)));
  window.escena3d?.enfocar(id);
  actualizarCabecera();
  chat.hidden = false;
  $("#mensajes").innerHTML = "";
  cambiarTab("conversacion");
  $("#chat-texto").focus();
}

function cerrarChat() {
  $("#chat").hidden = true;
  st.actual = null;
  window.escena3d?.enfocar(null);
}

function cambiarTab(tab) {
  st.tab = tab;
  $$(".chat-tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
  ["conversacion", "tareas", "mensajes"].forEach((t) => ($(`#panel-${t}`).hidden = t !== tab));
  $("#sugerencias").hidden = tab !== "conversacion";
  if (tab === "conversacion") cargarChat(true);
  if (tab === "tareas") cargarTareasAgente();
  if (tab === "mensajes") cargarMensajesCanal();
}

function pintarMensaje(m) {
  const usos = m.herramientas?.length
    ? `<span class="uso">Usó: ${[...new Set(m.herramientas)].map((h) => esc(st.etiquetas[h] || h)).join(", ")}</span>` : "";
  const hora = `<span class="hora">${new Date(m.creado_en).toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" })}</span>`;
  const cuerpo = m.rol === "user" ? esc(m.contenido) : md(m.contenido);
  return `<li class="msg ${m.rol} ${m.tarea_id ? "tarea" : ""}">${cuerpo}${usos}${hora}</li>`;
}

async function cargarChat(forzar = false) {
  if (!st.actual || st.enviando) return;
  const id = st.actual;
  const lista = await api(`/api/agentes/${id}/chat`);
  if (id !== st.actual) return;
  const ultimo = lista.length ? lista[lista.length - 1].id : -1;
  if (!forzar && ultimo === st.ultimoChat) return;
  st.ultimoChat = ultimo;
  const a = st.agentes[id];
  $("#mensajes").innerHTML = lista.length ? lista.map(pintarMensaje).join("")
    : `<li class="vacio">Hola, soy ${esc(a.nombre)}. ${esc(a.descripcion)} Escríbeme o elige una sugerencia.</li>`;
  $("#sugerencias").hidden = lista.length > 4;
  const cuerpo = $("#panel-conversacion");
  cuerpo.scrollTop = cuerpo.scrollHeight;
}

async function enviar(texto, comoTarea = false) {
  texto = (texto ?? $("#chat-texto").value).trim();
  if (!texto || !st.actual || st.enviando) return;
  const id = st.actual;
  $("#chat-texto").value = "";
  if (st.tab !== "conversacion") cambiarTab("conversacion");
  if (comoTarea) {
    try {
      const r = await api(`/api/agentes/${id}/tareas`, { method: "POST", body: JSON.stringify({ texto }) });
      aviso(`Tarea #${r.tarea} encargada a ${st.agentes[id].nombre}`);
      await cargarChat(true);
      cargarOficina();
    } catch (e) { aviso(e.message); }
    return;
  }
  st.enviando = true;
  $("#btn-enviar").disabled = $("#btn-encargar").disabled = true;
  $(".vacio", $("#mensajes"))?.remove();
  $("#mensajes").insertAdjacentHTML("beforeend",
    pintarMensaje({ rol: "user", contenido: texto, creado_en: new Date().toISOString() }) +
    `<li class="msg assistant" id="escribiendo"><span class="escribiendo"><i></i><i></i><i></i></span></li>`);
  $("#panel-conversacion").scrollTop = 1e9;
  try {
    await api(`/api/agentes/${id}/chat`, { method: "POST", body: JSON.stringify({ texto }) });
  } catch (e) {
    aviso(e.message);
  } finally {
    st.enviando = false;
    $("#btn-enviar").disabled = $("#btn-encargar").disabled = false;
    if (id === st.actual) await cargarChat(true);
    cargarOficina();
  }
}

function itemTarea(t, conAgente = false) {
  const quien = conAgente ? `${esc(st.agentes[t.agente]?.nombre || t.agente)} · ` : "";
  return `<li class="tarea-item">
    <header><b>#${t.id} ${quien}${t.origen === "coordinadora" ? "delegada por la coordinadora" : "del equipo"}</b>
      <span class="estado ${t.estado}">${ESTADO_TAREA[t.estado]}</span></header>
    <div>${esc(t.descripcion)}</div>
    <small class="vacio">${hace(t.creado_en)}</small>
    ${t.resultado ? `<details><summary>Ver resultado</summary><div class="resultado">${md(t.resultado)}</div></details>` : ""}
  </li>`;
}

async function cargarTareasAgente() {
  const lista = (await api("/api/tareas")).filter((t) => t.agente === st.actual);
  $("#lista-tareas").innerHTML = lista.length ? lista.map((t) => itemTarea(t)).join("")
    : `<li class="vacio">Sin tareas todavía. Escribe abajo y usa "Encargar como tarea" para que la haga en segundo plano.</li>`;
}

async function cargarMensajesCanal() {
  const canal = st.actual;
  const lista = await api(`/api/mensajes?canal=${canal}`);
  const orden = { pendiente: 0, borrador: 1, respondido: 2, ignorado: 3 };
  lista.sort((a, b) => orden[a.estado] - orden[b.estado] || new Date(b.fecha) - new Date(a.fecha));
  $("#lista-canal").innerHTML = lista.length ? lista.map((m) => {
    const abierto = m.estado === "pendiente" || m.estado === "borrador";
    return `<li class="canal-item" data-id="${esc(m.id)}">
      <header><span class="quien">${esc(m.nombre)}</span><span class="estado ${m.estado}">${ESTADO_MSG[m.estado]}</span></header>
      <small>${m.tipo === "comentario" ? "Comentario" : "Mensaje"} · ${hace(m.fecha)}</small>
      <blockquote>${esc(m.texto)}</blockquote>
      ${abierto ? `<label class="sr" for="r-${esc(m.id)}">Respuesta</label>
        <textarea id="r-${esc(m.id)}" placeholder="Pídele a ${esc(st.agentes[canal].nombre)} que sugiera una respuesta o escríbela tú">${esc(m.sugerencia || "")}</textarea>
        <div class="fila">
          <button class="btn btn-sec btn-chico" data-acc="sugerir">${m.sugerencia ? "Sugerir otra" : "Sugerir respuesta"}</button>
          <button class="btn btn-chico" data-acc="enviar">Aprobar y enviar</button>
          <button class="btn btn-sec btn-chico" data-acc="ignorar">Ignorar</button>
        </div>` : m.respuestas.map((r) => `<div class="enviada">${esc(r.texto)}</div>`).join("")}
    </li>`;
  }).join("") : `<li class="vacio">No hay mensajes en este canal.</li>`;
  $$("#lista-canal [data-acc]").forEach((b) => b.addEventListener("click", () => accionMensaje(b)));
}

async function accionMensaje(b) {
  const li = b.closest(".canal-item");
  const mid = encodeURIComponent(li.dataset.id);
  const texto = $("textarea", li)?.value.trim();
  b.disabled = true;
  try {
    if (b.dataset.acc === "sugerir") {
      b.textContent = "Redactando…";
      await api(`/api/mensajes/${mid}/sugerir`, { method: "POST" });
    } else if (b.dataset.acc === "enviar") {
      if (!texto) { aviso("Escribe o sugiere una respuesta antes de enviar."); return; }
      await api(`/api/mensajes/${mid}/enviar`, { method: "POST", body: JSON.stringify({ texto }) });
      aviso("Respuesta enviada");
    } else {
      await api(`/api/mensajes/${mid}/ignorar`, { method: "POST" });
    }
    await cargarMensajesCanal();
    cargarOficina();
  } catch (e) {
    aviso(e.message);
  } finally {
    b.disabled = false;
  }
}

/* ======================= tablero y tareas ======================= */
async function abrirTablero() {
  const t = $("#tablero"), frame = $("#tablero-frame");
  if (!frame.src) frame.src = "/dashboard";
  else frame.contentWindow?.refrescar?.();
  if (!$("#chat").hidden) cerrarChat();
  // la cámara vuela hacia la pizarra y luego se abre el tablero
  if (window.escena3d) await window.escena3d.volarAPizarra();
  t.hidden = false;
  $("#tablero-cerrar").focus();
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
    t.animate([{ opacity: 0, transform: "scale(.96)" }, { opacity: 1, transform: "none" }], { duration: 260, easing: "ease-out" });
  }
}

function cerrarTablero() {
  $("#tablero").hidden = true;
  window.escena3d?.enfocar(null);
  $("#btn-tablero").focus();
}

async function abrirTareas() {
  const lista = await api("/api/tareas");
  $("#todas-tareas").innerHTML = lista.length ? lista.map((t) => itemTarea(t, true)).join("")
    : `<li class="vacio">Todavía no hay tareas. Abre el chat de un agente y usa "Encargar como tarea".</li>`;
  $("#modal-tareas").hidden = false;
  $("#modal-tareas [data-cerrar]").focus();
}

async function barraEstado() {
  try {
    const s = await api("/api/estado");
    $("#empresa").textContent = s.empresa;
    const correo = { demo: "correo de prueba", imap: "correo conectado", graph: "Microsoft 365 conectado" }[s.correo];
    $("#barra-estado").textContent = `${s.claude ? "Agentes con Claude" : "Agentes en modo básico (sin API key)"} · ${correo} · ${s.erp === "demo" ? "ERP de prueba" : "ERP conectado"}`;
  } catch { /* la barra es informativa */ }
}

/* ======================= arranque ======================= */
function enlazar() {
  $("#btn-tablero").addEventListener("click", abrirTablero);
  $("#btn-tareas").addEventListener("click", abrirTareas);
  $("#tablero-cerrar").addEventListener("click", cerrarTablero);
  $("#modal-tareas").addEventListener("click", (e) => (e.target.id === "modal-tareas" || e.target.dataset.cerrar !== undefined) && ($("#modal-tareas").hidden = true));
  $("#chat-cerrar").addEventListener("click", cerrarChat);
  $$(".chat-tabs button").forEach((b) => b.addEventListener("click", () => cambiarTab(b.dataset.tab)));
  $("#chat-form").addEventListener("submit", (e) => { e.preventDefault(); enviar(); });
  $("#btn-encargar").addEventListener("click", () => enviar(undefined, true));
  $("#chat-texto").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); enviar(); }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (!$("#tablero").hidden) cerrarTablero();
    else if (!$("#modal-tareas").hidden) $("#modal-tareas").hidden = true;
    else if (!$("#chat").hidden) cerrarChat();
  });
}

enlazar();
barraEstado();
api("/api/agentes").then((lista) => {
  lista.forEach((a) => {
    st.agentes[a.id] = a;
    a.habilidades.forEach((h) => (st.etiquetas[h.id] = h.nombre));
  });
  cargarOficina();
});
setInterval(cargarOficina, 8000);
setInterval(() => {
  if (!st.actual) return;
  if (st.tab === "conversacion") cargarChat();
  else if (st.tab === "tareas") cargarTareasAgente();
}, 4000);
setTimeout(cargarOficina, 3500); // el primer arranque sincroniza en segundo plano
