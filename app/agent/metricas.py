"""Cálculo de indicadores para el dashboard y los informes."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .. import db
from ..config import settings
from .clasificador import CATEGORIAS
from .seguimiento import vencimiento

ABIERTOS = ("pendiente", "esperando_info")


def nombre_remitente(c: dict) -> str:
    """Prefiere la razón social del ERP; si no, la empresa detectada o el nombre del remitente."""
    erp = c.get("erp") or {}
    for clave in ("cliente", "proveedor"):
        if isinstance(erp.get(clave), dict) and erp[clave].get("nombre"):
            return erp[clave]["nombre"]
    return (c.get("entidades") or {}).get("empresa") or c["de_nombre"]


def correos_entrada(dias: int = 30) -> list[dict]:
    desde = (datetime.now(timezone.utc) - timedelta(days=dias)).isoformat()
    with db.conectar() as c:
        rows = c.execute(
            "SELECT * FROM correos WHERE carpeta='entrada' AND analizado=1 AND fecha>=? ORDER BY fecha DESC",
            (desde,),
        ).fetchall()
    ahora = datetime.now(timezone.utc)
    lista = []
    for r in rows:
        d = db.fila_a_dict(r)
        d.update(vencimiento(d, ahora))
        d["remitente"] = nombre_remitente(d)
        lista.append(d)
    return lista


def _local(iso: str):
    return datetime.fromisoformat(iso).astimezone(ZoneInfo(settings.zona_horaria))


def calcular(dias: int = 14) -> dict:
    tz = ZoneInfo(settings.zona_horaria)
    ahora = datetime.now(timezone.utc)
    hoy = ahora.astimezone(tz).date()
    todos = correos_entrada(dias)
    abiertos = [c for c in todos if c["estado"] in ABIERTOS]
    pendientes = [c for c in todos if c["estado"] == "pendiente"]

    # Tiempo de respuesta (horas) por categoría
    tiempos: dict[str, list[float]] = defaultdict(list)
    for c in todos:
        if c["respondido_en"]:
            h = (datetime.fromisoformat(c["respondido_en"]) - datetime.fromisoformat(c["fecha"])).total_seconds() / 3600
            tiempos[c["categoria"]].append(h)
    todos_tiempos = [t for v in tiempos.values() for t in v]
    requieren = [c for c in todos if c["requiere_respuesta"] and c["categoria"] != "otro"]

    # Volumen diario apilado por categoría
    dias_lista = [hoy - timedelta(days=i) for i in range(dias - 1, -1, -1)]
    volumen = {cat: [0] * dias for cat in CATEGORIAS}
    idx = {d: i for i, d in enumerate(dias_lista)}
    for c in todos:
        d = _local(c["fecha"]).date()
        if d in idx:
            volumen[c["categoria"]][idx[d]] += 1

    # Antigüedad de lo que falta por responder
    tramos = [("< 4 h", 0, 4), ("4–24 h", 4, 24), ("1–2 días", 24, 48), ("2–5 días", 48, 120), ("> 5 días", 120, 1e9)]
    antiguedad = [{"tramo": t, "cantidad": sum(1 for c in pendientes if a <= c["edad_horas"] < b)} for t, a, b in tramos]

    remitentes = Counter(c["remitente"] for c in abiertos)

    return {
        "generado": ahora.isoformat(),
        "kpi": {
            "recibidos_hoy": sum(1 for c in todos if _local(c["fecha"]).date() == hoy),
            "sin_responder": len(pendientes),
            "esperando_info": sum(1 for c in todos if c["estado"] == "esperando_info")
                              + sum(1 for c in pendientes if c["info_faltante"]),
            "vencidos": sum(1 for c in pendientes if c["vencido"]),
            "incidencias_abiertas": sum(1 for c in abiertos if c["categoria"] == "incidencia"),
            "prioridad_alta_abiertos": sum(1 for c in abiertos if c["prioridad"] == "alta"),
            "tiempo_respuesta_h": round(sum(todos_tiempos) / len(todos_tiempos), 1) if todos_tiempos else None,
            "tasa_respuesta": round(100 * sum(1 for c in requieren if c["respondido_en"]) / len(requieren)) if requieren else None,
        },
        "por_categoria": [
            {"categoria": cat,
             "total": sum(1 for c in todos if c["categoria"] == cat),
             "abiertos": sum(1 for c in abiertos if c["categoria"] == cat)}
            for cat in CATEGORIAS
        ],
        "volumen_diario": {"dias": [d.isoformat() for d in dias_lista], "series": volumen},
        "antiguedad_pendientes": antiguedad,
        "tiempo_respuesta_categoria": [
            {"categoria": cat, "horas": round(sum(v) / len(v), 1) if (v := tiempos.get(cat)) else None}
            for cat in CATEGORIAS if cat != "otro"
        ],
        "top_remitentes_abiertos": [{"nombre": n, "cantidad": k} for n, k in remitentes.most_common(6)],
    }
