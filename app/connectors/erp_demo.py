"""ERP de demostración con datos ficticios coherentes con la bandeja demo."""
import random
import unicodedata

from .base import ErpConnector

ESTADOS = ["En preparación", "Despachado", "En ruta", "Entregado", "Pendiente de pago"]
CLIENTES = {
    "compras@hotelcostanera.cl": ("Hotel Costanera SpA", "76.123.456-7", 1_250_000, "Carla Soto"),
    "abastecimiento@clinicasanagustin.cl": ("Clínica San Agustín", "77.888.120-3", 0, "Carla Soto"),
    "administracion@colegiolosandes.cl": ("Colegio Los Andes", "65.432.100-K", 340_000, "Luis Herrera"),
    "pedidos@minimarketdonpepe.cl": ("Minimarket Don Pepe", "12.345.678-9", 89_000, "Luis Herrera"),
    "operaciones@limpiezatotal.cl": ("Limpieza Total Ltda.", "78.901.234-5", 2_430_000, "Carla Soto"),
    "compras@restaurantelaolla.cl": ("Restaurante La Olla", "76.555.444-1", 0, "Luis Herrera"),
    "logistica@edificioscentro.cl": ("Administración Edificios Centro", "76.777.333-2", 610_000, "Carla Soto"),
}
PROVEEDORES = {
    "ventas@quimicadelpacifico.cl": ("Química del Pacífico S.A.", "96.111.222-3", 3),
    "facturacion@papeleraaustral.cl": ("Papelera Austral Ltda.", "79.333.444-5", 2),
    "comercial@plasticosandes.cl": ("Plásticos Andes SpA", "76.999.000-1", 1),
    "despachos@rapimov.cl": ("Transportes Rapimov", "77.222.111-0", 0),
}

# sku, nombre, formato, precio neto (CLP), stock, descripción
CATALOGO = [
    ("CL-900", "Cloro gel", "Botella 900 ml, caja de 12", 1290, 640, "Cloro gel 5% con aroma a limón. Desinfecta y blanquea baños y cocinas."),
    ("CL-5L", "Cloro concentrado", "Bidón 5 L", 3990, 210, "Hipoclorito de sodio 5%. Uso institucional, rinde hasta 50 L diluido."),
    ("DT-3000", "Detergente líquido", "Bidón 3 L", 5490, 380, "Detergente para ropa de alta concentración, apto lavadora industrial."),
    ("LV-750", "Lavaloza concentrado", "Botella 750 ml, caja de 12", 1190, 820, "Lavaloza aroma limón, alto poder desengrasante."),
    ("LV-5L", "Lavaloza concentrado", "Bidón 5 L", 6290, 95, "Formato institucional para restaurantes y casinos."),
    ("DS-AQ5", "Desinfectante amonio cuaternario", "Bidón 5 L", 8990, 150, "Amonio cuaternario de 5ª generación, registro ISP. Ideal clínicas y colegios."),
    ("DS-AER", "Desinfectante en aerosol", "Lata 360 cc, caja de 12", 2490, 0, "Elimina 99,9% de virus y bacterias. Aroma lavanda."),
    ("PH-JUM", "Papel higiénico jumbo", "Rollo 500 m, pack de 4", 7990, 430, "Hoja doble, para dispensador jumbo."),
    ("PH-HD", "Papel higiénico hoja doble", "Pack de 48 rollos de 30 m", 11990, 260, "Uso doméstico y oficinas."),
    ("TI-250", "Toalla interfoliada", "Caja de 20 paquetes x 250", 14990, 175, "Toalla de manos hoja simple, blanca."),
    ("TA-200", "Toalla de papel en rollo", "Rollo 200 m, pack de 6", 9490, 310, "Para dispensador de toalla en rollo."),
    ("BB-80110", "Bolsas de basura 80x110", "Paquete de 10, caja de 10", 4590, 900, "Bolsa negra reforzada, 100 litros."),
    ("BB-5070", "Bolsas de basura 50x70", "Paquete de 10, caja de 20", 2990, 1200, "Bolsa negra estándar, 40 litros."),
    ("GN-M", "Guantes de nitrilo talla M", "Caja de 100", 5990, 40, "Guante azul sin polvo, desechable."),
    ("GN-L", "Guantes de nitrilo talla L", "Caja de 100", 5990, 120, "Guante azul sin polvo, desechable."),
    ("JB-5L", "Jabón líquido de manos", "Bidón 5 L", 5990, 260, "Jabón neutro con glicerina, para dispensador."),
    ("AL-GEL", "Alcohol gel 70%", "Bidón 5 L", 9990, 140, "Alcohol gel con aloe vera, registro ISP."),
    ("LP-PIS", "Limpiapisos", "Bidón 5 L", 4290, 330, "Limpiapisos aroma lavanda, no deja residuos."),
]


def _norm(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def _producto(p: tuple) -> dict:
    return {"sku": p[0], "nombre": p[1], "formato": p[2], "precio_neto": p[3], "stock": p[4], "descripcion": p[5]}


class DemoErpConnector(ErpConnector):
    nombre = "demo"

    def buscar_pedido(self, numero: str) -> dict | None:
        rng = random.Random(numero)
        return {
            "numero": numero,
            "estado": rng.choice(ESTADOS),
            "monto": rng.randint(150, 3200) * 1000,
            "fecha_despacho": f"{rng.randint(1, 28):02d}/{rng.randint(10, 12):02d}",
        }

    def buscar_cliente(self, email: str) -> dict | None:
        c = CLIENTES.get(email)
        if not c:
            return None
        return {"nombre": c[0], "rut": c[1], "saldo_pendiente": c[2], "ejecutivo": c[3]}

    def buscar_proveedor(self, email: str) -> dict | None:
        p = PROVEEDORES.get(email)
        if not p:
            return None
        return {"nombre": p[0], "rut": p[1], "ordenes_abiertas": p[2]}

    def stock_producto(self, sku: str) -> dict | None:
        for p in CATALOGO:
            if p[0] == sku.upper():
                return {"sku": p[0], "stock": p[4], "bodega": "Bodega central"}
        return None

    def buscar_productos(self, texto: str) -> list[dict]:
        palabras = [w for w in _norm(texto).split() if len(w) > 2]
        if not palabras:
            return [_producto(p) for p in CATALOGO]
        puntaje = []
        for p in CATALOGO:
            heno = _norm(" ".join(map(str, p)))
            n = sum(1 for w in palabras if w in heno or w.rstrip("s") in heno)
            if n:
                puntaje.append((n, p))
        puntaje.sort(key=lambda x: -x[0])
        return [_producto(p) for _, p in puntaje[:8]]
