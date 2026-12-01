"""WhatsApp Business (Cloud API) e Instagram (Messaging API) de Meta.

Recepción: Meta llama al webhook /webhooks/meta con cada mensaje nuevo.
Envío: se usa la Graph API con el token de cada canal.
En modo demo no se envía nada: solo se registra la respuesta.
"""
import logging
from datetime import datetime, timedelta, timezone

import httpx

from ..config import settings

log = logging.getLogger("oficina.canales")
GRAPH = "https://graph.facebook.com"


def proveedor(canal: str) -> str:
    return settings.whatsapp_provider if canal == "whatsapp" else settings.instagram_provider


def enviar(canal: str, contacto: str, texto: str) -> None:
    if proveedor(canal) != "meta":
        log.info("[demo] %s a %s: %s", canal, contacto, texto[:80])
        return
    v = settings.meta_api_version
    if canal == "whatsapp":
        url = f"{GRAPH}/{v}/{settings.whatsapp_phone_id}/messages"
        token = settings.whatsapp_token
        cuerpo = {"messaging_product": "whatsapp", "to": contacto, "type": "text", "text": {"body": texto}}
    else:
        url = f"{GRAPH}/{v}/{settings.instagram_account_id}/messages"
        token = settings.instagram_token
        cuerpo = {"recipient": {"id": contacto}, "message": {"text": texto}}
    r = httpx.post(url, headers={"Authorization": f"Bearer {token}"}, json=cuerpo, timeout=30)
    r.raise_for_status()


def leer_webhook(payload: dict) -> list[dict]:
    """Convierte el JSON del webhook de Meta en mensajes entrantes."""
    mensajes = []
    obj = payload.get("object")
    for entry in payload.get("entry", []):
        if obj == "whatsapp_business_account":
            for cambio in entry.get("changes", []):
                v = cambio.get("value", {})
                nombres = {c["wa_id"]: c.get("profile", {}).get("name") for c in v.get("contacts", [])}
                for m in v.get("messages", []):
                    texto = (m.get("text") or {}).get("body") or f"[{m.get('type', 'mensaje')}]"
                    mensajes.append({
                        "id": m["id"], "canal": "whatsapp", "tipo": "mensaje", "contacto": m["from"],
                        "nombre": nombres.get(m["from"]) or m["from"], "texto": texto,
                        "fecha": datetime.fromtimestamp(int(m["timestamp"]), timezone.utc).isoformat(),
                    })
        elif obj == "instagram":
            for ev in entry.get("messaging", []):
                msg = ev.get("message") or {}
                if msg.get("is_echo") or not msg.get("text"):
                    continue
                mensajes.append({
                    "id": msg["mid"], "canal": "instagram", "tipo": "mensaje",
                    "contacto": ev["sender"]["id"], "nombre": ev["sender"]["id"], "texto": msg["text"],
                    "fecha": datetime.fromtimestamp(ev["timestamp"] / 1000, timezone.utc).isoformat(),
                })
            for cambio in entry.get("changes", []):
                if cambio.get("field") == "comments":
                    v = cambio["value"]
                    mensajes.append({
                        "id": v["id"], "canal": "instagram", "tipo": "comentario",
                        "contacto": v.get("from", {}).get("id", ""), "nombre": "@" + v.get("from", {}).get("username", ""),
                        "texto": v.get("text", ""), "fecha": datetime.now(timezone.utc).isoformat(),
                    })
    return mensajes


# ---------------------------------------------------------------------------
# Datos de ejemplo
# ---------------------------------------------------------------------------
_DEMO = [
    ("whatsapp", "mensaje", "+56987654321", "Rosa Contreras", "Hola! tienen cloro gel? cuanto sale la caja?", 0.4),
    ("whatsapp", "mensaje", "+56976543210", "Minimarket El Sol", "Buenas, necesito 3 cajas de papel higiénico jumbo y 2 bidones de lavaloza de 5 litros. Me cotizan con despacho a Maipú?", 1.5),
    ("whatsapp", "mensaje", "+56965432109", "Jaime Pizarro", "en qué va mi pedido PED-10488? me dijeron que llegaba hoy", 2.2),
    ("whatsapp", "mensaje", "+56954321098", "Hostal Las Rocas", "Hola, ¿el desinfectante de amonio sirve para superficies de cocina? ¿tiene registro ISP?", 5),
    ("whatsapp", "mensaje", "+56943210987", "Daniela M.", "Tienen guantes de nitrilo talla M? necesito 5 cajas urgente", 7),
    ("whatsapp", "mensaje", "+56932109876", "Colegio San Marcos", "Buenos días, queremos ser clientes. ¿Qué documentos necesitan para abrir cuenta con crédito a 30 días?", 20),
    ("whatsapp", "mensaje", "+56921098765", "Pedro Tapia", "Hacen despacho a regiones? estoy en Rancagua", 26),
    ("instagram", "mensaje", "1784001", "@limpiezaconfe", "Hola!! venden al detalle o solo por mayor? 🙏", 0.8),
    ("instagram", "comentario", "1784002", "@mama_organizada", "¿Este limpiapisos se puede usar en piso flotante?", 1.2),
    ("instagram", "mensaje", "1784003", "@cafeteria.aroma", "Hola, buscamos proveedor de toalla interfoliada y jabón de manos para nuestra cafetería. ¿Precios?", 3),
    ("instagram", "comentario", "1784004", "@juanito_r", "Pésima atención, mi pedido llegó incompleto y nadie responde 😡", 4),
    ("instagram", "mensaje", "1784005", "@hotelboutique.valpo", "¿Tienen catálogo en PDF? Somos un hotel de 20 habitaciones", 9),
    ("instagram", "comentario", "1784006", "@clean.lovers", "Me encanta el aroma del lavaloza limón 🍋", 12),
    ("instagram", "mensaje", "1784007", "@sanitizados.cl", "Quiero cotizar 20 bidones de alcohol gel, ¿hay stock?", 30),
]


def mensajes_demo() -> list[dict]:
    ahora = datetime.now(timezone.utc)
    return [{
        "id": f"demo-{canal}-{i}", "canal": canal, "tipo": tipo, "contacto": contacto, "nombre": nombre,
        "texto": texto, "fecha": (ahora - timedelta(hours=horas)).isoformat(),
    } for i, (canal, tipo, contacto, nombre, texto, horas) in enumerate(_DEMO)]
