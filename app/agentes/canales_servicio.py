"""Bandeja de WhatsApp e Instagram: guardar, sugerir respuesta, aprobar y enviar."""
import logging
from datetime import datetime, timezone

from .. import db
from ..config import settings
from ..connectors import canales, get_erp_connector

log = logging.getLogger("oficina.canales")


def guardar_entrantes(mensajes: list[dict]) -> list[str]:
    nuevos = []
    with db.conectar() as c:
        for m in mensajes:
            cur = c.execute(
                """INSERT OR IGNORE INTO mensajes_canal (id, canal, tipo, contacto, nombre, texto, direccion, fecha)
                   VALUES (:id, :canal, :tipo, :contacto, :nombre, :texto, 'entrante', :fecha)""", m)
            if cur.rowcount:
                nuevos.append(m["id"])
    return nuevos


def sembrar_demo() -> None:
    if "demo" in (settings.whatsapp_provider, settings.instagram_provider):
        demo = [m for m in canales.mensajes_demo() if canales.proveedor(m["canal"]) == "demo"]
        with db.conectar() as c:
            if c.execute("SELECT COUNT(*) FROM mensajes_canal").fetchone()[0]:
                return
        guardar_entrantes(demo)


def listar(canal: str | None = None, estado: str | None = None, limite: int = 50) -> list[dict]:
    q, p = "SELECT * FROM mensajes_canal WHERE direccion='entrante'", []
    if canal:
        q += " AND canal=?"
        p.append(canal)
    if estado == "abiertos":
        q += " AND estado IN ('pendiente','borrador')"
    elif estado:
        q += " AND estado=?"
        p.append(estado)
    q += " ORDER BY fecha DESC LIMIT ?"
    p.append(limite)
    with db.conectar() as c:
        filas = [dict(r) for r in c.execute(q, p).fetchall()]
        for f in filas:
            f["respuestas"] = [dict(r) for r in c.execute(
                "SELECT texto, fecha FROM mensajes_canal WHERE direccion='saliente' AND contacto=? AND canal=? AND fecha>? ORDER BY fecha",
                (f["contacto"], f["canal"], f["fecha"])).fetchall()]
    return filas


def obtener(mid: str) -> dict | None:
    with db.conectar() as c:
        r = c.execute("SELECT * FROM mensajes_canal WHERE id=?", (mid,)).fetchone()
    return dict(r) if r else None


def guardar_sugerencia(mid: str, texto: str) -> dict:
    """El agente deja su respuesta. Con AUTO_RESPONDER=true se envía de inmediato."""
    m = obtener(mid)
    if not m:
        raise ValueError(f"No existe el mensaje {mid}")
    with db.conectar() as c:
        c.execute("UPDATE mensajes_canal SET sugerencia=?, estado='borrador' WHERE id=?", (texto, mid))
    if settings.auto_responder:
        return enviar_respuesta(mid, texto)
    return {"id": mid, "estado": "borrador", "nota": "Queda como borrador para que una persona lo apruebe."}


def enviar_respuesta(mid: str, texto: str) -> dict:
    m = obtener(mid)
    if not m:
        raise ValueError(f"No existe el mensaje {mid}")
    canales.enviar(m["canal"], m["contacto"], texto)
    ahora = datetime.now(timezone.utc).isoformat()
    with db.conectar() as c:
        c.execute(
            """INSERT INTO mensajes_canal (id, canal, tipo, contacto, nombre, texto, direccion, fecha, estado)
               VALUES (?, ?, ?, ?, ?, ?, 'saliente', ?, 'respondido')""",
            (f"out-{mid}-{ahora}", m["canal"], m["tipo"], m["contacto"], settings.empresa, texto, ahora))
        c.execute("UPDATE mensajes_canal SET estado='respondido', sugerencia=? WHERE id=?", (texto, mid))
    return {"id": mid, "estado": "respondido"}


def marcar(mid: str, estado: str) -> None:
    with db.conectar() as c:
        c.execute("UPDATE mensajes_canal SET estado=? WHERE id=?", (estado, mid))


def sugerencia_por_reglas(m: dict) -> str:
    """Respuesta básica sin IA, usando el catálogo del ERP."""
    nombre = (m.get("nombre") or "").lstrip("@").split()[0] if m.get("nombre") else ""
    productos = get_erp_connector().buscar_productos(m["texto"])[:3] if len(m["texto"]) > 10 else []
    saludo = f"¡Hola{(' ' + nombre) if nombre and not nombre.isdigit() and not nombre.startswith('+') else ''}! Gracias por escribir a {settings.empresa}."
    if productos and len(productos) < 8:
        precio = lambda n: f"${int(n or 0):,}".replace(",", ".")  # noqa: E731
        lineas = [f"- {p['nombre']} ({p['formato']}): {precio(p['precio_neto'])} + IVA"
                  + ("" if p["stock"] else " (sin stock por ahora)") for p in productos]
        return saludo + " Te comparto lo que tenemos:\n" + "\n".join(lineas) + \
            "\n¿Para qué cantidad y comuna necesitas el despacho? Así te enviamos la cotización."
    return saludo + " Un ejecutivo revisará tu consulta y te responde a la brevedad."
