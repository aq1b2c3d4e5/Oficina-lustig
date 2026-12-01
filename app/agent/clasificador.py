"""Análisis de cada correo: categoría, prioridad, resumen, info faltante y acciones."""
import re

from ..config import settings
from . import claude

CATEGORIAS = ["cliente", "proveedor", "trabajador", "incidencia", "otro"]

SYSTEM = f"""Eres la secretaria virtual de {settings.empresa}, empresa chilena que distribuye artículos de aseo
(cloro, detergentes, papel higiénico, toallas, desinfectantes, bolsas, guantes) a hoteles, clínicas,
colegios, restaurantes, minimarkets y empresas de limpieza.

Analiza el correo que te entregan y clasifícalo:
- cliente: cotizaciones, pedidos, consultas de estado, facturación hacia clientes, fichas técnicas.
- proveedor: facturas recibidas, confirmaciones de despacho, listas de precios, documentación que piden.
- trabajador: correos de personal interno (dominio {settings.dominio_interno}) con solicitudes de RR.HH.,
  permisos, vacaciones, licencias, anticipos, EPP o informes internos.
- incidencia: cualquier problema operativo que requiera acción correctiva, venga de quien venga:
  productos dañados, reclamos, errores de factura, quiebres de stock, retrasos, fallas de equipos,
  diferencias de inventario, accidentes. Una incidencia tiene prioridad sobre las demás categorías.
- otro: publicidad, boletines, notificaciones automáticas sin acción.

Prioridad: alta si hay riesgo de perder una venta, un cliente molesto, operación detenida o plazo de hoy;
media si requiere gestión en el día o mañana; baja si es informativo o sin urgencia.

info_faltante: datos que faltan para poder resolver la solicitud (ej. "número de licencia",
"dirección de despacho", "fecha requerida", "fotos del daño", "condiciones de pago").
Deja la lista vacía si no falta nada. acciones: pasos concretos y breves para el equipo.
Escribe todo en español de Chile, claro y breve."""

SCHEMA = {
    "type": "object",
    "properties": {
        "categoria": {"type": "string", "enum": CATEGORIAS},
        "subcategoria": {"type": "string", "description": "Ej: cotización, pedido, reclamo, factura, vacaciones"},
        "prioridad": {"type": "string", "enum": ["alta", "media", "baja"]},
        "resumen": {"type": "string", "description": "Una o dos frases"},
        "requiere_respuesta": {"type": "boolean"},
        "info_faltante": {"type": "array", "items": {"type": "string"}},
        "acciones": {"type": "array", "items": {"type": "string"}},
        "entidades": {
            "type": "object",
            "properties": {
                "empresa": {"type": "string"},
                "pedidos": {"type": "array", "items": {"type": "string"}},
                "ordenes_compra": {"type": "array", "items": {"type": "string"}},
                "facturas": {"type": "array", "items": {"type": "string"}},
                "productos_sku": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["empresa", "pedidos", "ordenes_compra", "facturas", "productos_sku"],
            "additionalProperties": False,
        },
    },
    "required": ["categoria", "subcategoria", "prioridad", "resumen", "requiere_respuesta",
                 "info_faltante", "acciones", "entidades"],
    "additionalProperties": False,
}


def analizar(correo: dict) -> dict:
    if settings.usa_claude:
        mensaje = (
            f"De: {correo['de_nombre']} <{correo['de_email']}>\n"
            f"Asunto: {correo['asunto']}\nFecha: {correo['fecha']}\n\n{correo['cuerpo'][:8000]}"
        )
        res = claude.preguntar(SYSTEM, mensaje, schema=SCHEMA, effort="low", max_tokens=2000)
        if isinstance(res, dict):
            res["motor"] = "claude"
            return res
    res = analizar_por_reglas(correo)
    res["motor"] = "reglas"
    return res


# ---------------------------------------------------------------------------
# Plan B sin IA: reglas por palabras clave. Útil para probar y si la API falla.
# ---------------------------------------------------------------------------
REGLAS_INCIDENCIA = ["reclamo", "rotos", "rotas", "mal estado", "falla", "urgente", "panne", "retras", "atras",
                     "quiebre", "diferencia de inventario", "error", "dañad", "filtración", "accidente"]
REGLAS_OTRO = ["webinar", "boletín", "newsletter", "date de baja", "suscrib", "promoción"]
SUBCATS = [
    ("cotiz", "cotización"), ("pedido nuevo", "pedido"), ("estado pedido", "estado de pedido"),
    ("factura", "factura"), ("ficha técnica", "ficha técnica"), ("vacaciones", "vacaciones"),
    ("licencia", "licencia médica"), ("anticipo", "anticipo"), ("epp", "EPP"),
    ("lista de precios", "lista de precios"), ("despacho", "despacho"), ("informe", "informe interno"),
    ("documentación", "documentación"), ("reclamo", "reclamo"), ("grúa", "equipo con falla"),
    ("inventario", "inventario"), ("panne", "reparto"), ("quiebre", "quiebre de stock"),
]
FALTANTES = [
    ("licencia", "número de licencia", lambda t: not re.search(r"n[°º]?\s*\d{5,}", t)),
    ("cotiz", "dirección de despacho", lambda t: "direcci" not in t),
    ("pedido nuevo", "orden de compra", lambda t: "oc-" not in t),
    ("reclamo", "cantidad exacta afectada", lambda t: not re.search(r"\d+ (bidones|cajas|unidades)", t)),
    ("anticipo", "monto solicitado", lambda t: "$" not in t),
    ("mejorar el precio", "volumen comprometido", lambda t: True),
    ("vacaciones", "visto bueno de jefatura", lambda t: True),
]


def analizar_por_reglas(correo: dict) -> dict:
    texto = f"{correo['asunto']} {correo['cuerpo']}".lower()
    dominio = correo["de_email"].split("@")[-1]

    if any(k in texto for k in REGLAS_OTRO):
        categoria = "otro"
    elif any(k in texto for k in REGLAS_INCIDENCIA):
        categoria = "incidencia"
    elif dominio == settings.dominio_interno:
        categoria = "trabajador"
    elif any(k in texto for k in ["adjuntamos factura", "oc ", "oc-", "lista de precios", "despachada",
                                  "certificado de vigencia"]):
        categoria = "proveedor"
    else:
        categoria = "cliente"

    sub = next((s for k, s in SUBCATS if k in texto), "general")
    if categoria == "incidencia" or "urgente" in texto or "hoy" in texto:
        prioridad = "alta"
    elif categoria == "otro" or sub in ("informe interno", "lista de precios"):
        prioridad = "baja"
    else:
        prioridad = "media"

    faltante = [f for clave, f, cond in FALTANTES if clave in texto and cond(texto)]
    requiere = categoria != "otro" and sub not in ("informe interno", "lista de precios")

    acciones = {
        "cliente": ["Revisar stock y precios en el ERP", "Responder al cliente"],
        "proveedor": ["Registrar en el ERP", "Confirmar recepción al proveedor"],
        "trabajador": ["Derivar a administración / RR.HH.", "Responder al trabajador"],
        "incidencia": ["Asignar responsable", "Informar al afectado plazo de solución"],
        "otro": [],
    }[categoria]

    return {
        "categoria": categoria,
        "subcategoria": sub,
        "prioridad": prioridad,
        "resumen": max(correo["cuerpo"].strip().split("\n\n"), key=len)[:220],
        "requiere_respuesta": requiere,
        "info_faltante": faltante,
        "acciones": acciones,
        "entidades": {
            "empresa": correo["de_nombre"],
            "pedidos": re.findall(r"PED-\d+", correo["asunto"] + " " + correo["cuerpo"]),
            "ordenes_compra": re.findall(r"OC-\d+", correo["asunto"] + " " + correo["cuerpo"]),
            "facturas": re.findall(r"factura n[°º]\s*(\d+)", texto),
            "productos_sku": [s for s in re.findall(r"\b[A-Z]{2}-[A-Z0-9]{2,6}\b", correo["cuerpo"])
                              if not s.startswith("OC-")],
        },
    }
