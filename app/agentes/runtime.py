"""Motor de los agentes: chat con el equipo y tareas en segundo plano.

Cada agente usa Claude con sus habilidades (herramientas). Sin API key, responde
con un modo básico por reglas para que la oficina siga siendo útil.
"""
import json
import logging
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import anthropic

from .. import db
from ..agent.claude import cliente
from ..config import settings
from . import herramientas
from .definiciones import AGENTES, BASE

log = logging.getLogger("oficina.agentes")
_pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="tarea")
_ocupados: dict[str, int] = {}
_lock = threading.Lock()
MAX_PASOS = 10


def ocupado(agente_id: str) -> bool:
    return _ocupados.get(agente_id, 0) > 0


def _marcar(agente_id: str, delta: int) -> None:
    with _lock:
        _ocupados[agente_id] = max(0, _ocupados.get(agente_id, 0) + delta)


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat()


def _guardar_chat(agente: str, rol: str, texto: str, usadas: list[str] | None = None, tarea_id: int | None = None) -> dict:
    with db.conectar() as c:
        cur = c.execute("INSERT INTO chat (agente, rol, contenido, herramientas, tarea_id, creado_en) VALUES (?,?,?,?,?,?)",
                        (agente, rol, texto, json.dumps(usadas or []), tarea_id, _ahora()))
        return {"id": cur.lastrowid, "agente": agente, "rol": rol, "contenido": texto,
                "herramientas": usadas or [], "tarea_id": tarea_id, "creado_en": _ahora()}


def historial(agente: str, limite: int = 60) -> list[dict]:
    with db.conectar() as c:
        filas = c.execute("SELECT * FROM chat WHERE agente=? ORDER BY id DESC LIMIT ?", (agente, limite)).fetchall()
    out = []
    for f in reversed(filas):
        d = dict(f)
        d["herramientas"] = json.loads(d["herramientas"] or "[]")
        out.append(d)
    return out


# ---------------------------------------------------------------------------
# Bucle de agente con Claude
# ---------------------------------------------------------------------------
def _correr(agente_id: str, mensajes: list[dict]) -> tuple[str, list[str]]:
    a = AGENTES[agente_id]
    system = f"{BASE}\n\n{a['prompt']}"
    tools = herramientas.schemas(a["habilidades"])
    usadas: list[str] = []
    for _ in range(MAX_PASOS):
        try:
            resp = cliente().beta.messages.create(
                model=settings.claude_model,
                max_tokens=8000,
                system=system,
                tools=tools,
                messages=mensajes,
                output_config={"effort": "medium"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.RateLimitError:
            return "Estoy recibiendo demasiadas solicitudes. Inténtalo de nuevo en un minuto.", usadas
        except anthropic.APIStatusError as e:
            log.error("Error de API (%s): %s", e.status_code, e.message)
            return f"No pude conectarme con Claude (error {e.status_code}). Revisa la API key en .env.", usadas
        except anthropic.APIConnectionError:
            return "No hay conexión con Claude en este momento.", usadas

        if resp.stop_reason == "refusal":
            return "No puedo ayudar con esa solicitud.", usadas
        mensajes.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            return "".join(b.text for b in resp.content if b.type == "text").strip(), usadas

        resultados = []
        for b in resp.content:
            if b.type == "tool_use":
                salida, error = herramientas.ejecutar(b.name, b.input)
                usadas.append(b.name)
                resultados.append({"type": "tool_result", "tool_use_id": b.id, "content": salida, "is_error": error})
        mensajes.append({"role": "user", "content": resultados})
    return "Llegué al máximo de pasos para esta solicitud. Revisa lo avanzado y pídeme continuar.", usadas


def _contexto() -> str:
    ahora = datetime.now(ZoneInfo(settings.zona_horaria))
    return f"[Fecha y hora: {ahora.strftime('%A %d/%m/%Y %H:%M')}]\n"


def conversar(agente_id: str, texto: str) -> dict:
    if agente_id not in AGENTES:
        raise KeyError(agente_id)
    previo = [m for m in historial(agente_id, 30) if m["contenido"]]
    _guardar_chat(agente_id, "user", texto)
    _marcar(agente_id, +1)
    try:
        if settings.usa_claude:
            # Solo el texto de turnos anteriores; los pasos con herramientas viven dentro de cada turno.
            mensajes = [{"role": m["rol"], "content": m["contenido"]} for m in previo]
            while mensajes and mensajes[0]["role"] != "user":
                mensajes.pop(0)
            mensajes = _alternar(mensajes)
            mensajes.append({"role": "user", "content": _contexto() + texto})
            respuesta, usadas = _correr(agente_id, mensajes)
        else:
            respuesta, usadas = responder_por_reglas(agente_id, texto)
    finally:
        _marcar(agente_id, -1)
    return _guardar_chat(agente_id, "assistant", respuesta or "Listo.", usadas)


def _alternar(mensajes: list[dict]) -> list[dict]:
    """Une turnos consecutivos del mismo rol (p. ej. resultados de tareas) para respetar la alternancia."""
    out: list[dict] = []
    for m in mensajes:
        if out and out[-1]["role"] == m["role"]:
            out[-1] = {"role": m["role"], "content": out[-1]["content"] + "\n\n" + m["content"]}
        else:
            out.append(dict(m))
    if out and out[-1]["role"] == "user":
        out.append({"role": "assistant", "content": "(sin respuesta)"})
    return out


# ---------------------------------------------------------------------------
# Tareas
# ---------------------------------------------------------------------------
def encargar_tarea(agente_id: str, descripcion: str, origen: str = "persona") -> dict:
    if agente_id not in AGENTES:
        raise KeyError(agente_id)
    with db.conectar() as c:
        cur = c.execute("INSERT INTO tareas (agente, descripcion, origen, creado_en) VALUES (?,?,?,?)",
                        (agente_id, descripcion, origen, _ahora()))
        tid = cur.lastrowid
    quien = f"{AGENTES['coordinadora']['nombre']} (coordinadora)" if origen == "coordinadora" else "el equipo"
    _guardar_chat(agente_id, "user", f"Tarea #{tid} de {quien}: {descripcion}", tarea_id=tid)
    _marcar(agente_id, +1)
    _pool.submit(_ejecutar_tarea, tid, agente_id, descripcion)
    return {"tarea": tid, "agente": agente_id, "estado": "pendiente"}


def _ejecutar_tarea(tid: int, agente_id: str, descripcion: str) -> None:
    with db.conectar() as c:
        c.execute("UPDATE tareas SET estado='en_curso' WHERE id=?", (tid,))
    try:
        if settings.usa_claude:
            texto = (_contexto() + f"Tienes una tarea encargada (#{tid}). Hazla completa usando tus habilidades "
                     f"y al final entrega un resumen breve del resultado.\n\nTarea: {descripcion}")
            resultado, usadas = _correr(agente_id, [{"role": "user", "content": texto}])
        else:
            resultado, usadas = responder_por_reglas(agente_id, descripcion)
        estado = "completada"
    except Exception as e:
        log.exception("Tarea %s falló", tid)
        resultado, usadas, estado = f"No pude completar la tarea: {e}", [], "error"
    finally:
        _marcar(agente_id, -1)
    with db.conectar() as c:
        c.execute("UPDATE tareas SET estado=?, resultado=?, terminado_en=? WHERE id=?", (estado, resultado, _ahora(), tid))
    _guardar_chat(agente_id, "assistant", f"Tarea #{tid} terminada.\n\n{resultado}", usadas, tid)


def tareas(limite: int = 40) -> list[dict]:
    with db.conectar() as c:
        return [dict(r) for r in c.execute("SELECT * FROM tareas ORDER BY id DESC LIMIT ?", (limite,)).fetchall()]


# ---------------------------------------------------------------------------
# Modo básico sin Claude
# ---------------------------------------------------------------------------
def _usar(nombre: str, **kw):
    salida, _ = herramientas.ejecutar(nombre, kw)
    return json.loads(salida)


def _clp(n) -> str:
    return f"${int(n or 0):,}".replace(",", ".")


def responder_por_reglas(agente_id: str, texto: str) -> tuple[str, list[str]]:
    t = texto.lower()
    a = AGENTES[agente_id]
    hab = a["habilidades"]
    aviso = ""  # el aviso de modo básico se muestra una sola vez en el chat

    if m := re.search(r"ped-\d+", t):
        if "consultar_pedido" in hab:
            p = _usar("consultar_pedido", numero=m.group(0))
            return f"Pedido **{p.get('numero')}**: {p.get('estado')}, monto {_clp(p.get('monto'))}, despacho {p.get('fecha_despacho')}.", ["consultar_pedido"]

    if "buscar_productos" in hab and any(k in t for k in ("stock", "precio", "producto", "tienen", "cotiz", "catálogo", "catalogo", "cloro", "papel", "guante", "lavaloza", "jabón", "jabon", "alcohol", "bolsa", "detergente", "desinfect", "toalla")):
        consulta = "" if "sin stock" in t or "catálogo" in t or "catalogo" in t else texto
        prods = _usar("buscar_productos", texto=consulta)
        if "sin stock" in t:
            prods = [p for p in prods if not p["stock"]]
        if not prods:
            return "No encontré productos que coincidan. Prueba con otra palabra (ej. 'cloro', 'papel jumbo').", ["buscar_productos"]
        filas = "\n".join(f"- **{p['nombre']}** ({p['formato']}, {p['sku']}): {_clp(p['precio_neto'])} + IVA · stock {p['stock']}" for p in prods[:8])
        return f"Esto encontré en el catálogo:\n{filas}{aviso}", ["buscar_productos"]

    if agente_id in ("whatsapp", "instagram"):
        msgs = _usar("listar_mensajes", canal=agente_id, estado="abiertos")
        if not msgs:
            return f"No hay mensajes pendientes en {agente_id.capitalize()}.", ["listar_mensajes"]
        filas = "\n".join(f"- **{m['nombre']}**: {m['texto'][:90]}" for m in msgs[:8])
        return f"Hay **{len(msgs)} mensajes por responder**:\n{filas}\n\nEn la pestaña Mensajes puedes generar y aprobar las respuestas.{aviso}", ["listar_mensajes"]

    if "tarea" in t and "listar_tareas" in hab:
        ts = _usar("listar_tareas", estado="")
        filas = "\n".join(f"- #{x['id']} {AGENTES[x['agente']]['nombre']}: {x['descripcion'][:70]} ({x['estado']})" for x in ts[:10])
        return (f"Tareas recientes:\n{filas}" if ts else "No hay tareas registradas."), ["listar_tareas"]

    if "resumen_bandeja" in hab:
        r = _usar("resumen_bandeja")
        k = r["indicadores"]
        urg = "\n".join(f"- **{c['remitente']}**: {c['asunto']}{' (vencido)' if c['vencido'] else ''}" for c in r["mas_urgentes"][:6])
        extra = ""
        if agente_id == "coordinadora":
            canales = _usar("resumen_canales")
            pend = {c["canal"]: 0 for c in canales}
            for c in canales:
                if c["estado"] in ("pendiente", "borrador"):
                    pend[c["canal"]] += c["n"]
            extra = f"\nWhatsApp: **{pend.get('whatsapp', 0)}** por responder · Instagram: **{pend.get('instagram', 0)}** por responder."
        return (f"Correo: **{k['sin_responder']} sin responder** ({k['vencidos']} vencidos), {k['esperando_info']} con información "
                f"pendiente y {k['incidencias_abiertas']} incidencias abiertas.{extra}\n\nLo más urgente:\n{urg}{aviso}"), ["resumen_bandeja"]

    habs = ", ".join(herramientas.REGISTRO[h]["etiqueta"].lower() for h in hab)
    return f"Soy {a['nombre']}, {a['rol'].lower()}. Puedo ayudarte con: {habs}.{aviso}", []
