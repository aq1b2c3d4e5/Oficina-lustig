"""Correo de demostración: genera una bandeja realista de los últimos días.

Los correos se generan de forma determinista por fecha, así cada día aparecen
correos nuevos y las sincronizaciones no duplican nada.
"""
import random
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from ..config import settings
from .base import EmailConnector

DOM = settings.dominio_interno

CLIENTES = [
    ("compras@hotelcostanera.cl", "Marcela Rojas"),
    ("abastecimiento@clinicasanagustin.cl", "Rodrigo Fuentes"),
    ("administracion@colegiolosandes.cl", "Patricia Vergara"),
    ("pedidos@minimarketdonpepe.cl", "José Ramírez"),
    ("operaciones@limpiezatotal.cl", "Andrea Paredes"),
    ("compras@restaurantelaolla.cl", "Felipe Castro"),
    ("logistica@edificioscentro.cl", "Claudia Morales"),
]
PROVEEDORES = [
    ("ventas@quimicadelpacifico.cl", "Química del Pacífico"),
    ("facturacion@papeleraaustral.cl", "Papelera Austral"),
    ("comercial@plasticosandes.cl", "Plásticos Andes"),
    ("despachos@rapimov.cl", "Transportes Rapimov"),
]
TRABAJADORES = [
    (f"jorge.munoz@{DOM}", "Jorge Muñoz"),
    (f"carla.soto@{DOM}", "Carla Soto"),
    (f"pedro.lagos@{DOM}", "Pedro Lagos"),
    (f"valentina.diaz@{DOM}", "Valentina Díaz"),
    (f"luis.herrera@{DOM}", "Luis Herrera"),
]
PRODUCTOS = [
    ("CL-900", "cloro gel 900 ml"),
    ("DT-3000", "detergente líquido 3 L"),
    ("PH-JUM", "papel higiénico jumbo"),
    ("TI-250", "toalla interfoliada"),
    ("LV-750", "lavaloza 750 ml"),
    ("DS-AQ5", "desinfectante amonio cuaternario 5 L"),
    ("BB-80110", "bolsas de basura 80x110"),
    ("GN-M", "guantes de nitrilo talla M"),
]

# (tipo_remitente, asunto, cuerpo, probabilidad_de_respuesta)
ESCENARIOS = [
    ("cliente", "Cotización {producto}",
     "Hola, buenos días.\n\nNecesitamos cotizar {cantidad} unidades de {producto} ({sku}) para el próximo mes. "
     "¿Nos pueden enviar precio con despacho incluido y plazo de entrega?\n\nSaludos,\n{nombre}", 0.7),
    ("cliente", "Pedido nuevo",
     "Estimados,\n\nQueremos hacer un pedido de {cantidad} cajas de {producto}. Por favor confirmar disponibilidad.\n\n{nombre}", 0.6),
    ("cliente", "Consulta estado pedido {pedido}",
     "Hola, ¿me pueden indicar en qué estado va el pedido {pedido}? Lo necesitamos para el viernes.\n\nGracias,\n{nombre}", 0.65),
    ("cliente", "Reclamo: producto en mal estado pedido {pedido}",
     "Buenas tardes,\n\nEn el pedido {pedido} llegaron 6 bidones de {producto} rotos y con filtración. "
     "Adjunto fotos. Necesitamos reposición urgente o nota de crédito.\n\n{nombre}", 0.5),
    ("cliente", "Factura con error",
     "Hola,\n\nLa factura del pedido {pedido} viene con un monto distinto a la orden de compra {oc}. "
     "Favor revisar y reemitir.\n\n{nombre}", 0.55),
    ("cliente", "Solicitud de ficha técnica",
     "Estimados, ¿pueden enviarnos la ficha técnica y hoja de seguridad del {producto}? La pide nuestro prevencionista.\n\n{nombre}", 0.8),
    ("cliente", "Re: Cotización",
     "Gracias por la cotización. Nos interesa, pero necesitamos saber si pueden mejorar el precio por volumen. "
     "No indicaron condiciones de pago.\n\n{nombre}", 0.5),
    ("proveedor", "Factura N° {factura}",
     "Estimados,\n\nAdjuntamos factura N° {factura} por ${monto} correspondiente a la {oc}. Vence en 30 días.\n\nSaludos cordiales,\n{nombre}", 0.3),
    ("proveedor", "Confirmación despacho {oc}",
     "Junto con saludar, confirmamos que la {oc} será despachada el {dia}. Favor confirmar horario de recepción en bodega.\n\n{nombre}", 0.6),
    ("proveedor", "Actualización lista de precios",
     "Estimado cliente,\n\nInformamos que a partir del próximo mes nuestra lista de precios tendrá un alza de 4,5%. "
     "Adjuntamos nueva lista.\n\n{nombre}", 0.2),
    ("proveedor", "Quiebre de stock {producto}",
     "Hola,\n\nLes informamos que tenemos quiebre de stock de materia prima para {producto}. "
     "La {oc} se atrasará aprox. 10 días. ¿Desean mantener el pedido o reemplazar por otro formato?\n\n{nombre}", 0.55),
    ("proveedor", "Documentación pendiente",
     "Estimados, para liberar el pago anticipado necesitamos su certificado de vigencia y la OC firmada.\n\n{nombre}", 0.5),
    ("trabajador", "Solicitud de vacaciones",
     "Hola,\n\nQuiero solicitar vacaciones del {dia} por 5 días hábiles. Quedo atento a la aprobación.\n\nSaludos,\n{nombre}", 0.75),
    ("trabajador", "Licencia médica",
     "Buenos días, les informo que estaré con licencia médica por 3 días. Envío el número de licencia más tarde.\n\n{nombre}", 0.6),
    ("trabajador", "Solicitud de anticipo",
     "Hola, quería pedir un anticipo de sueldo para este mes. ¿Con quién lo veo?\n\n{nombre}", 0.6),
    ("trabajador", "Reposición de EPP",
     "Necesitamos guantes y mascarillas nuevas para el personal de bodega, se acabaron los de talla M.\n\n{nombre}", 0.65),
    ("trabajador", "Informe de ventas semanal",
     "Adjunto informe de ventas de la semana. Cerramos 12% sobre la meta en la zona centro.\n\n{nombre}", 0.2),
    ("incidencia_trab", "Grúa horquilla con falla",
     "Urgente: la grúa horquilla de bodega 2 no enciende desde esta mañana. Tenemos 3 camiones esperando descarga.\n\n{nombre}", 0.7),
    ("incidencia_trab", "Diferencia de inventario",
     "En el conteo de hoy aparecen {cantidad} unidades menos de {producto} ({sku}) respecto del sistema. Necesito autorización para ajustar.\n\n{nombre}", 0.55),
    ("incidencia_trab", "Camión de reparto en panne",
     "El camión de la ruta sur quedó en panne. Hay 8 entregas que no alcanzaremos a hacer hoy, entre ellas el pedido {pedido}.\n\n{nombre}", 0.6),
    ("incidencia_prov", "Retraso en despacho {oc}",
     "Informamos que por problemas en ruta la entrega de la {oc} se retrasa hasta mañana.\n\n{nombre}", 0.4),
    ("otro", "Webinar: tendencias en limpieza industrial 2027",
     "Te invitamos a nuestro webinar gratuito. Inscríbete en el enlace.", 0.0),
    ("otro", "Tu boletín semanal",
     "Novedades del rubro, ofertas y más. Si no quieres recibir estos correos, date de baja.", 0.0),
]

PESOS = {
    "cliente": 9, "proveedor": 5, "trabajador": 5, "incidencia_trab": 3,
    "incidencia_prov": 2, "otro": 2,
}

RESPUESTAS = [
    "Hola {nombre_corto}, recibido. Lo revisamos y te confirmamos a la brevedad.\n\nSaludos,\nEquipo Lustig&Sons",
    "Estimado/a {nombre_corto}, gracias por escribir. Adjuntamos lo solicitado.\n\nSaludos,\nLustig&Sons",
    "Hola {nombre_corto}, ya está gestionado. Cualquier cosa nos avisas.\n\nLustig&Sons",
]


def _remitente(rng: random.Random, tipo: str) -> tuple[str, str]:
    if tipo == "cliente":
        return rng.choice(CLIENTES)
    if tipo in ("proveedor", "incidencia_prov"):
        return rng.choice(PROVEEDORES)
    if tipo in ("trabajador", "incidencia_trab"):
        return rng.choice(TRABAJADORES)
    return ("noticias@portalaseo.cl", "Portal Aseo Profesional")


class DemoEmailConnector(EmailConnector):
    nombre = "demo"

    def obtener_correos(self, desde: datetime) -> list[dict]:
        tz = ZoneInfo(settings.zona_horaria)
        ahora = datetime.now(timezone.utc)
        hoy = ahora.astimezone(tz).date()
        dias = max(1, (hoy - desde.astimezone(tz).date()).days + 1)
        tipos = list(PESOS)
        pesos = list(PESOS.values())
        correos: list[dict] = []

        for delta in range(dias - 1, -1, -1):
            dia = hoy - timedelta(days=delta)
            rng = random.Random(dia.toordinal() * 7919)
            n = rng.randint(0, 2) if dia.weekday() >= 5 else rng.randint(4, 8)
            for i in range(n):
                tipo = rng.choices(tipos, pesos)[0]
                opciones = [e for e in ESCENARIOS if e[0] == tipo]
                _, asunto, cuerpo, p_resp = rng.choice(opciones)
                email_, nombre = _remitente(rng, tipo)
                sku, producto = rng.choice(PRODUCTOS)
                datos = {
                    "producto": producto, "sku": sku,
                    "cantidad": rng.choice([24, 48, 60, 100, 120, 200]),
                    "pedido": f"PED-{rng.randint(10400, 10520)}",
                    "oc": f"OC-{rng.randint(3300, 3399)}",
                    "factura": rng.randint(88000, 89999),
                    "monto": f"{rng.randint(180, 4800) * 1000:,}".replace(",", "."),
                    "dia": (dia + timedelta(days=rng.randint(2, 12))).strftime("%d/%m"),
                    "nombre": nombre,
                }
                hora = rng.randint(7, 19)
                local = datetime(dia.year, dia.month, dia.day, hora, rng.randint(0, 59), tzinfo=tz)
                fecha = local.astimezone(timezone.utc)
                if fecha > ahora:
                    continue
                mid = f"<demo-{dia.isoformat()}-{i}@{DOM}>"
                correos.append({
                    "id": mid, "hilo": mid, "carpeta": "entrada",
                    "de_email": email_, "de_nombre": nombre, "para": f"contacto@{DOM}",
                    "asunto": asunto.format(**datos), "cuerpo": cuerpo.format(**datos),
                    "fecha": fecha.isoformat(),
                })
                # ¿Se respondió? Más probable mientras más antiguo es el correo.
                edad_h = (ahora - fecha).total_seconds() / 3600
                prob = min(0.95, p_resp + (0.25 if edad_h > 72 else 0))
                if p_resp > 0 and rng.random() < prob:
                    resp_fecha = fecha + timedelta(hours=rng.choice([0.5, 1, 2, 3, 5, 8, 20, 30]))
                    if resp_fecha <= ahora:
                        correos.append({
                            "id": f"<demo-resp-{dia.isoformat()}-{i}@{DOM}>", "hilo": mid,
                            "carpeta": "enviado", "de_email": f"contacto@{DOM}", "de_nombre": "Lustig&Sons",
                            "para": email_, "asunto": "Re: " + asunto.format(**datos),
                            "cuerpo": rng.choice(RESPUESTAS).format(nombre_corto=nombre.split()[0]),
                            "fecha": resp_fecha.isoformat(),
                        })
        return correos

    def enviar(self, para: list[str], asunto: str, cuerpo_html: str) -> None:
        print(f"[demo] Informe '{asunto}' se enviaría a: {', '.join(para)}")
