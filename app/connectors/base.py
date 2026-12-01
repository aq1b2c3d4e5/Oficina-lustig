"""Interfaces que debe cumplir cualquier conector.

Para conectar otro proveedor de correo o ERP, crea una clase que herede de
EmailConnector / ErpConnector, implementa sus métodos y regístrala en
connectors/__init__.py.
"""
from abc import ABC, abstractmethod
from datetime import datetime


class EmailConnector(ABC):
    nombre = "base"

    @abstractmethod
    def obtener_correos(self, desde: datetime) -> list[dict]:
        """Devuelve correos recibidos y enviados desde `desde` (UTC).

        Cada correo es un dict con las llaves:
          id, hilo, carpeta ('entrada'|'enviado'), de_email, de_nombre,
          para, asunto, cuerpo, fecha (ISO-8601 UTC)
        """

    @abstractmethod
    def enviar(self, para: list[str], asunto: str, cuerpo_html: str) -> None:
        """Envía un correo (se usa para despachar los informes)."""


class ErpConnector(ABC):
    nombre = "base"

    @abstractmethod
    def buscar_pedido(self, numero: str) -> dict | None: ...

    @abstractmethod
    def buscar_cliente(self, email: str) -> dict | None: ...

    @abstractmethod
    def buscar_proveedor(self, email: str) -> dict | None: ...

    @abstractmethod
    def stock_producto(self, sku: str) -> dict | None: ...

    def buscar_productos(self, texto: str) -> list[dict]:
        """Busca en el catálogo. Cada producto: sku, nombre, formato, precio_neto, stock, descripcion."""
        return []
