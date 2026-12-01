"""Sincronización de la bandeja, enriquecimiento con ERP y estado de cada correo."""
import logging
from datetime import datetime, timedelta, timezone

from .. import db
from ..config import settings
from ..connectors import get_email_connector, get_erp_connector
from . import clasificador

log = logging.getLogger("oficina.seguimiento")
ultima_sync: dict = {"fecha": None, "nuevos": 0, "error": None}


def _enriquecer_erp(correo: dict, analisis: dict) -> dict:
    erp = get_erp_connector()
    datos: dict = {}
    try:
        if analisis["categoria"] in ("cliente", "incidencia"):
            if c := erp.buscar_cliente(correo["de_email"]):
                datos["cliente"] = c
        if analisis["categoria"] in ("proveedor", "incidencia"):
            if p := erp.buscar_proveedor(correo["de_email"]):
                datos["proveedor"] = p
        ent = analisis.get("entidades", {})
        pedidos = [p for n in ent.get("pedidos", [])[:3] if (p := erp.buscar_pedido(n))]
        if pedidos:
            datos["pedidos"] = pedidos
        stock = [s for sku in ent.get("productos_sku", [])[:3] if (s := erp.stock_producto(sku))]
        if stock:
            datos["stock"] = stock
    except Exception as e:  # el ERP nunca debe frenar el análisis del correo
        log.warning("No se pudo consultar el ERP: %s", e)
        datos["error"] = str(e)
    return datos


def sincronizar() -> dict:
    """Trae correos, analiza los nuevos y recalcula estados. Devuelve un resumen."""
    desde = datetime.now(timezone.utc) - timedelta(days=settings.email_dias_atras)
    try:
        correos = get_email_connector().obtener_correos(desde)
    except Exception as e:
        log.exception("Error leyendo el correo")
        ultima_sync.update(fecha=datetime.now(timezone.utc).isoformat(), error=str(e))
        return dict(ultima_sync)

    nuevos = 0
    with db.conectar() as c:
        for m in correos:
            nuevos += db.guardar_correo_crudo(c, m)
        pendientes = c.execute(
            "SELECT * FROM correos WHERE carpeta='entrada' AND analizado=0 ORDER BY fecha"
        ).fetchall()

    for row in pendientes:
        correo = dict(row)
        analisis = clasificador.analizar(correo)
        analisis["erp"] = _enriquecer_erp(correo, analisis)
        with db.conectar() as c:
            db.guardar_analisis(c, correo["id"], analisis)

    recalcular_estados()
    ultima_sync.update(fecha=datetime.now(timezone.utc).isoformat(), nuevos=nuevos, error=None)
    log.info("Sincronización: %s correos nuevos, %s analizados", nuevos, len(pendientes))
    return dict(ultima_sync)


def recalcular_estados() -> None:
    with db.conectar() as c:
        entrada = c.execute(
            "SELECT id, hilo, fecha, categoria, requiere_respuesta, info_faltante FROM correos "
            "WHERE carpeta='entrada' AND analizado=1 AND estado_manual=0"
        ).fetchall()
        for r in entrada:
            resp = c.execute(
                "SELECT MIN(fecha) FROM correos WHERE carpeta='enviado' AND hilo=? AND fecha>?",
                (r["hilo"], r["fecha"]),
            ).fetchone()[0]
            falta_info = r["info_faltante"] not in (None, "", "[]")
            if r["categoria"] == "otro" or not r["requiere_respuesta"]:
                estado = "informativo"
            elif resp is None:
                estado = "pendiente"
            elif falta_info:
                estado = "esperando_info"
            else:
                estado = "respondido"
            c.execute("UPDATE correos SET estado=?, respondido_en=? WHERE id=?", (estado, resp, r["id"]))


def vencimiento(correo: dict, ahora: datetime | None = None) -> dict:
    """Horas de antigüedad y si se pasó del plazo según su prioridad."""
    ahora = ahora or datetime.now(timezone.utc)
    edad = (ahora - datetime.fromisoformat(correo["fecha"])).total_seconds() / 3600
    sla = settings.sla_horas.get(correo.get("prioridad") or "media", 24)
    vencido = correo.get("estado") == "pendiente" and edad > sla
    return {"edad_horas": round(edad, 1), "sla_horas": sla, "vencido": vencido}
