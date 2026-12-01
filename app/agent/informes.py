"""Informe de la mañana y de la tarde, y borradores de respuesta."""
import html
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .. import db
from ..config import settings
from ..connectors import get_email_connector
from . import claude, metricas

log = logging.getLogger("oficina.informes")

NOMBRE_TIPO = {"manana": "Informe de la mañana", "tarde": "Informe de la tarde", "manual": "Informe al momento"}
ETIQUETA = {"cliente": "Cliente", "proveedor": "Proveedor", "trabajador": "Trabajador",
            "incidencia": "Incidencia", "otro": "Otro"}

SYSTEM_INFORME = f"""Eres la secretaria virtual de {settings.empresa} (distribuidora de artículos de aseo).
Redactas el informe de bandeja para la gerencia en Markdown, en español de Chile, tono profesional y directo.
Estructura:
1. Un párrafo inicial de 2-3 frases con lo más importante del momento.
2. "## Atender primero": lista de lo urgente (vencidos, prioridad alta, incidencias) con remitente,
   tema y qué hacer.
3. "## Falta información": correos donde falta un dato, indicando qué dato y a quién pedirlo.
4. "## Por área": breve resumen de clientes, proveedores, trabajadores e incidencias.
5. Para el informe de la mañana cierra con "## Plan sugerido para hoy"; para el de la tarde con
   "## Queda para mañana".
No inventes datos que no estén en el JSON. Sé breve: la gerencia lo lee en 2 minutos."""


def _ahora_local() -> datetime:
    return datetime.now(ZoneInfo(settings.zona_horaria))


def _ficha(c: dict) -> dict:
    return {
        "remitente": c["remitente"],
        "contacto": c["de_nombre"],
        "email": c["de_email"],
        "asunto": c["asunto"],
        "categoria": c["categoria"],
        "subcategoria": c["subcategoria"],
        "prioridad": c["prioridad"],
        "estado": c["estado"],
        "horas_de_espera": c["edad_horas"],
        "vencido": c["vencido"],
        "resumen": c["resumen"],
        "info_faltante": c["info_faltante"],
        "acciones": c["acciones"],
        "erp": c["erp"],
    }


def reunir_datos(tipo: str) -> dict:
    ahora = datetime.now(timezone.utc)
    m = metricas.calcular(14)
    todos = metricas.correos_entrada(14)
    if tipo == "tarde":
        inicio = _ahora_local().replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    else:
        inicio = ahora - timedelta(hours=16)  # desde la tarde anterior
    nuevos = [c for c in todos if datetime.fromisoformat(c["fecha"]) >= inicio]
    abiertos = [c for c in todos if c["estado"] in metricas.ABIERTOS]
    abiertos.sort(key=lambda c: (not c["vencido"], {"alta": 0, "media": 1, "baja": 2}[c["prioridad"]], -c["edad_horas"]))
    respondidos = [c for c in todos if c["respondido_en"] and datetime.fromisoformat(c["respondido_en"]) >= inicio]
    return {
        "tipo": tipo,
        "fecha": _ahora_local().strftime("%d/%m/%Y %H:%M"),
        "kpi": m["kpi"],
        "nuevos_en_el_periodo": len(nuevos),
        "nuevos_por_categoria": {cat: sum(1 for c in nuevos if c["categoria"] == cat) for cat in ETIQUETA},
        "respondidos_en_el_periodo": len(respondidos),
        "abiertos": [_ficha(c) for c in abiertos[:25]],
        "total_abiertos": len(abiertos),
    }


def _plantilla(d: dict) -> str:
    """Informe sin IA, armado con los mismos datos."""
    k = d["kpi"]
    lineas = [
        f"Hay **{k['sin_responder']} correos sin responder** ({k['vencidos']} fuera de plazo) y "
        f"**{k['incidencias_abiertas']} incidencias abiertas**. En el período entraron "
        f"{d['nuevos_en_el_periodo']} correos y se respondieron {d['respondidos_en_el_periodo']}.",
        "", "## Atender primero",
    ]
    urgentes = [a for a in d["abiertos"] if a["vencido"] or a["prioridad"] == "alta"][:8]
    lineas += [f"- **{a['remitente']}** · {a['asunto']} — {a['acciones'][0] if a['acciones'] else 'Revisar'}"
               f"{' (vencido)' if a['vencido'] else ''}" for a in urgentes] or ["- Nada urgente."]
    lineas += ["", "## Falta información"]
    faltan = [a for a in d["abiertos"] if a["info_faltante"]][:8]
    lineas += [f"- **{a['remitente']}**: falta {', '.join(a['info_faltante'])}" for a in faltan] or ["- Nada pendiente."]
    lineas += ["", "## Por área"]
    lineas += [f"- {ETIQUETA[cat]}: {n} nuevos" for cat, n in d["nuevos_por_categoria"].items() if n]
    lineas += ["", "## Plan sugerido para hoy" if d["tipo"] != "tarde" else "## Queda para mañana"]
    lineas += [f"- {a['remitente']}: {a['asunto']}" for a in d["abiertos"][:5]] or ["- Bandeja al día."]
    return "\n".join(lineas)


def generar(tipo: str = "manual", enviar: bool = True) -> dict:
    datos = reunir_datos(tipo)
    contenido = None
    if settings.usa_claude:
        contenido = claude.preguntar(
            SYSTEM_INFORME,
            f"Tipo de informe: {NOMBRE_TIPO[tipo]}\n\nDatos de la bandeja (JSON):\n"
            + json.dumps(datos, ensure_ascii=False, indent=1),
            effort="medium",
        )
    if not contenido:
        contenido = _plantilla(datos)

    creado = datetime.now(timezone.utc).isoformat()
    with db.conectar() as c:
        cur = c.execute("INSERT INTO informes (tipo, creado_en, contenido, datos) VALUES (?, ?, ?, ?)",
                        (tipo, creado, contenido, json.dumps(datos, ensure_ascii=False)))
        informe_id = cur.lastrowid

    if enviar and settings.informe_destinatarios:
        try:
            get_email_connector().enviar(
                settings.informe_destinatarios,
                f"{NOMBRE_TIPO[tipo]} · {settings.empresa} · {datos['fecha']}",
                markdown_a_html(contenido),
            )
        except Exception:
            log.exception("No se pudo enviar el informe por correo")
    return {"id": informe_id, "tipo": tipo, "creado_en": creado, "contenido": contenido}


def markdown_a_html(md: str) -> str:
    """Conversión mínima para el correo (títulos, listas y negritas)."""
    salida, en_lista = [], False
    for linea in md.splitlines():
        t = html.escape(linea)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        if t.startswith("- "):
            if not en_lista:
                salida.append("<ul>")
                en_lista = True
            salida.append(f"<li>{t[2:]}</li>")
            continue
        if en_lista:
            salida.append("</ul>")
            en_lista = False
        if t.startswith("## "):
            salida.append(f"<h3>{t[3:]}</h3>")
        elif t.startswith("# "):
            salida.append(f"<h2>{t[2:]}</h2>")
        elif t.strip():
            salida.append(f"<p>{t}</p>")
    if en_lista:
        salida.append("</ul>")
    return "<div style='font-family:Segoe UI,Arial,sans-serif;font-size:14px'>" + "".join(salida) + "</div>"


SYSTEM_BORRADOR = f"""Eres la secretaria de {settings.empresa}, distribuidora de artículos de aseo.
Redacta una respuesta breve y cordial al correo, en español de Chile, firmada como "Equipo {settings.empresa}".
Usa los datos del ERP si ayudan (estado de pedido, stock). Si falta información, pídela de forma clara.
No prometas precios ni fechas que no estén en los datos: deja [completar] donde haga falta.
Entrega solo el texto del correo, sin asunto."""


def borrador(correo: dict) -> str:
    if settings.usa_claude:
        texto = claude.preguntar(
            SYSTEM_BORRADOR,
            f"Correo de {correo['de_nombre']} <{correo['de_email']}>\nAsunto: {correo['asunto']}\n\n"
            f"{correo['cuerpo']}\n\nInformación faltante detectada: {correo['info_faltante']}\n"
            f"Datos ERP: {json.dumps(correo['erp'], ensure_ascii=False)}",
            effort="low", max_tokens=2000,
        )
        if texto:
            return texto
    nombre = correo["de_nombre"].split()[0]
    pedir = (f"\n\nPara avanzar, ¿nos podrías indicar {', '.join(correo['info_faltante'])}?"
             if correo["info_faltante"] else "")
    return (f"Hola {nombre},\n\nGracias por tu correo sobre \"{correo['asunto']}\". "
            f"Ya lo estamos revisando y te respondemos a la brevedad.{pedir}\n\nSaludos,\nEquipo {settings.empresa}")
