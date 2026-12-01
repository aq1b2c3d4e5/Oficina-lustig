"""Habilidades (herramientas) que los agentes pueden usar.

Para agregar una habilidad: escribe la función, regístrala con @habilidad y
agrega su nombre a la lista `habilidades` del agente en definiciones.py.
"""
import json
from datetime import datetime, timezone
from typing import Callable

from .. import db
from ..agent import informes, metricas, seguimiento
from ..connectors import get_erp_connector
from . import canales_servicio

REGISTRO: dict[str, dict] = {}


def habilidad(nombre: str, descripcion: str, etiqueta: str, propiedades: dict | None = None):
    """Registra una función como herramienta de Claude (con validación estricta)."""
    propiedades = propiedades or {}

    def deco(fn: Callable):
        REGISTRO[nombre] = {
            "fn": fn,
            "etiqueta": etiqueta,
            "schema": {
                "name": nombre,
                "description": descripcion,
                "strict": True,
                "input_schema": {
                    "type": "object",
                    "properties": propiedades,
                    "required": list(propiedades),
                    "additionalProperties": False,
                },
            },
        }
        return fn
    return deco


def ejecutar(nombre: str, entrada: dict) -> tuple[str, bool]:
    """Ejecuta una habilidad. Devuelve (resultado_json, es_error)."""
    h = REGISTRO.get(nombre)
    if not h:
        return f"La habilidad {nombre} no existe.", True
    try:
        return json.dumps(h["fn"](**entrada), ensure_ascii=False, default=str)[:30000], False
    except Exception as e:  # el error vuelve al agente para que lo explique o reintente
        return f"Error al ejecutar {nombre}: {e}", True


def _breve(c: dict) -> dict:
    return {"id": c["id"], "remitente": c["remitente"], "asunto": c["asunto"], "tipo": c["categoria"],
            "prioridad": c["prioridad"], "estado": c["estado"], "vencido": c["vencido"],
            "horas_esperando": c["edad_horas"], "falta": c["info_faltante"], "resumen": c["resumen"]}


# ----------------------------- Correo ---------------------------------------
S = {"type": "string"}


@habilidad("resumen_bandeja", "Indicadores de la bandeja de correo y lo más urgente por atender.", "Resumen de la bandeja")
def resumen_bandeja():
    m = metricas.calcular(14)
    abiertos = [c for c in metricas.correos_entrada(14) if c["estado"] in metricas.ABIERTOS]
    abiertos.sort(key=lambda c: (not c["vencido"], {"alta": 0, "media": 1, "baja": 2}[c["prioridad"]]))
    return {"indicadores": m["kpi"], "abiertos_por_tipo": m["por_categoria"], "mas_urgentes": [_breve(c) for c in abiertos[:10]]}


@habilidad("buscar_correos", "Busca correos analizados. Usa '' en un filtro para no filtrar.", "Buscar correos", {
    "estado": {"type": "string", "enum": ["", "abiertos", "vencidos", "pendiente", "esperando_info", "respondido", "resuelto"]},
    "tipo": {"type": "string", "enum": ["", "cliente", "proveedor", "trabajador", "incidencia", "otro"]},
    "texto": {"type": "string", "description": "Palabra a buscar en remitente o asunto"},
})
def buscar_correos(estado: str, tipo: str, texto: str):
    lista = metricas.correos_entrada(30)
    if estado == "abiertos":
        lista = [c for c in lista if c["estado"] in metricas.ABIERTOS]
    elif estado == "vencidos":
        lista = [c for c in lista if c["vencido"]]
    elif estado:
        lista = [c for c in lista if c["estado"] == estado]
    if tipo:
        lista = [c for c in lista if c["categoria"] == tipo]
    if texto:
        t = texto.lower()
        lista = [c for c in lista if t in f"{c['remitente']} {c['de_nombre']} {c['asunto']}".lower()]
    return {"total": len(lista), "correos": [_breve(c) for c in lista[:25]]}


def _correo(correo_id: str) -> dict:
    with db.conectar() as c:
        row = c.execute("SELECT * FROM correos WHERE id=?", (correo_id,)).fetchone()
    if not row:
        raise ValueError("No encontré ese correo; usa buscar_correos para obtener el id.")
    d = db.fila_a_dict(row)
    d.update(seguimiento.vencimiento(d))
    d["remitente"] = metricas.nombre_remitente(d)
    return d


@habilidad("ver_correo", "Lee un correo completo con su análisis y datos del ERP.", "Leer un correo", {"id": S})
def ver_correo(id: str):
    d = _correo(id)
    return {k: d[k] for k in ("id", "remitente", "de_email", "asunto", "cuerpo", "fecha", "categoria", "prioridad",
                              "estado", "info_faltante", "acciones", "erp", "vencido", "edad_horas", "nota")}


@habilidad("cambiar_estado_correo", "Cambia el estado de seguimiento de un correo.", "Marcar correos", {
    "id": S, "estado": {"type": "string", "enum": ["pendiente", "esperando_info", "respondido", "resuelto"]},
    "nota": {"type": "string", "description": "Nota breve del motivo ('' si no hay)"},
})
def cambiar_estado_correo(id: str, estado: str, nota: str):
    _correo(id)
    with db.conectar() as c:
        c.execute("UPDATE correos SET estado=?, estado_manual=1, nota=COALESCE(NULLIF(?, ''), nota) WHERE id=?", (estado, nota, id))
    return {"ok": True, "id": id, "estado": estado}


@habilidad("redactar_respuesta_correo", "Redacta un borrador de respuesta para un correo y lo guarda.", "Redactar respuestas", {"id": S})
def redactar_respuesta_correo(id: str):
    d = _correo(id)
    texto = informes.borrador(d)
    with db.conectar() as c:
        c.execute("UPDATE correos SET borrador=? WHERE id=?", (texto, id))
    return {"id": id, "borrador": texto}


@habilidad("generar_informe", "Genera el informe de bandeja al momento.", "Informe de bandeja")
def generar_informe():
    seguimiento.sincronizar()
    return {"informe": informes.generar("manual", enviar=False)["contenido"]}


@habilidad("revisar_correo_ahora", "Sincroniza la bandeja para traer correos nuevos.", "Revisar correo")
def revisar_correo_ahora():
    return seguimiento.sincronizar()


# ----------------------------- WhatsApp / Instagram -------------------------
@habilidad("listar_mensajes", "Lista mensajes de WhatsApp o Instagram.", "Leer mensajes", {
    "canal": {"type": "string", "enum": ["whatsapp", "instagram"]},
    "estado": {"type": "string", "enum": ["", "abiertos", "pendiente", "borrador", "respondido"]},
})
def listar_mensajes(canal: str, estado: str):
    return [{k: m[k] for k in ("id", "tipo", "nombre", "texto", "fecha", "estado", "sugerencia")}
            for m in canales_servicio.listar(canal, estado or None, 30)]


@habilidad("responder_mensaje",
           "Deja la respuesta a un mensaje de WhatsApp o Instagram. Queda como borrador para aprobación "
           "humana salvo que la empresa haya activado la respuesta automática.", "Responder mensajes", {
               "id": S, "texto": {"type": "string", "description": "Respuesta breve, cordial, lista para enviar"}})
def responder_mensaje(id: str, texto: str):
    return canales_servicio.guardar_sugerencia(id, texto)


@habilidad("resumen_canales", "Cuántos mensajes hay por responder en cada canal.", "Resumen de canales")
def resumen_canales():
    with db.conectar() as c:
        filas = c.execute("SELECT canal, estado, COUNT(*) n FROM mensajes_canal WHERE direccion='entrante' GROUP BY canal, estado").fetchall()
    return [dict(f) for f in filas]


# ----------------------------- ERP / productos ------------------------------
@habilidad("buscar_productos", "Busca productos en el catálogo del ERP: precio neto, formato, stock y descripción.",
           "Catálogo y precios", {"texto": {"type": "string", "description": "Ej: 'cloro', 'papel jumbo', 'guantes'"}})
def buscar_productos(texto: str):
    return get_erp_connector().buscar_productos(texto)


@habilidad("consultar_pedido", "Estado de un pedido en el ERP (ej. PED-10482).", "Estado de pedidos", {"numero": S})
def consultar_pedido(numero: str):
    return get_erp_connector().buscar_pedido(numero.upper()) or {"error": "Pedido no encontrado"}


@habilidad("consultar_cliente", "Ficha del cliente en el ERP por correo: razón social, RUT, saldo y ejecutivo.",
           "Fichas de clientes", {"email": S})
def consultar_cliente(email: str):
    return get_erp_connector().buscar_cliente(email.lower()) or {"error": "Cliente no registrado en el ERP"}


@habilidad("crear_cotizacion", "Crea una cotización con precios del catálogo (neto, IVA 19% y total).", "Cotizaciones", {
    "cliente": S,
    "items": {"type": "array", "items": {"type": "object", "properties": {"sku": S, "cantidad": {"type": "integer"}},
                                         "required": ["sku", "cantidad"], "additionalProperties": False}},
    "canal": {"type": "string", "enum": ["correo", "whatsapp", "instagram", "interno"]},
})
def crear_cotizacion(cliente: str, items: list[dict], canal: str):
    erp = get_erp_connector()
    lineas, neto = [], 0
    for it in items:
        p = next((x for x in erp.buscar_productos(it["sku"]) if x["sku"] == it["sku"].upper()), None)
        if not p:
            raise ValueError(f"El SKU {it['sku']} no está en el catálogo")
        sub = int(p["precio_neto"]) * it["cantidad"]
        neto += sub
        lineas.append({"sku": p["sku"], "producto": f"{p['nombre']} ({p['formato']})", "cantidad": it["cantidad"],
                       "precio_neto": p["precio_neto"], "subtotal": sub, "stock_disponible": p["stock"]})
    iva = round(neto * 0.19)
    with db.conectar() as c:
        cur = c.execute("INSERT INTO cotizaciones (cliente, items, neto, iva, total, canal, creado_en) VALUES (?,?,?,?,?,?,?)",
                        (cliente, json.dumps(lineas, ensure_ascii=False), neto, iva, neto + iva, canal,
                         datetime.now(timezone.utc).isoformat()))
    return {"cotizacion": cur.lastrowid, "cliente": cliente, "lineas": lineas, "neto": neto, "iva": iva, "total": neto + iva}


# ----------------------------- Coordinación ---------------------------------
@habilidad("delegar_tarea", "Encarga una tarea a otro agente de la oficina; la hará en segundo plano.", "Delegar tareas", {
    "agente": {"type": "string", "enum": ["correo", "whatsapp", "instagram", "productos"]},
    "descripcion": {"type": "string", "description": "Instrucción clara de lo que debe hacer"},
})
def delegar_tarea(agente: str, descripcion: str):
    from . import runtime  # import diferido para evitar ciclo
    return runtime.encargar_tarea(agente, descripcion, origen="coordinadora")


@habilidad("listar_tareas", "Lista las tareas de la oficina y su resultado.", "Seguimiento de tareas", {
    "estado": {"type": "string", "enum": ["", "pendiente", "en_curso", "completada", "error"]}})
def listar_tareas(estado: str):
    with db.conectar() as c:
        q = "SELECT id, agente, descripcion, estado, substr(resultado,1,600) resultado, creado_en FROM tareas"
        filas = c.execute(q + (" WHERE estado=?" if estado else "") + " ORDER BY id DESC LIMIT 20",
                          (estado,) if estado else ()).fetchall()
    return [dict(f) for f in filas]


def schemas(nombres: list[str]) -> list[dict]:
    return [REGISTRO[n]["schema"] for n in nombres]
