"""Conector ERP genérico por API REST.

Ajusta las rutas ERP_PATH_* en el .env a las de tu ERP (Defontana, Softland,
SAP Business One Service Layer, Odoo, Bsale, etc.). Si tu ERP responde con otros
nombres de campo, adapta las funciones _normalizar_* de abajo: son el único lugar
que conoce la forma de los datos del ERP.
"""
from urllib.parse import quote

import httpx

from ..config import settings
from .base import ErpConnector


class RestErpConnector(ErpConnector):
    nombre = "rest"

    def _get(self, ruta: str, valor: str) -> dict | list | None:
        url = settings.erp_base_url + ruta.replace("{id}", quote(valor, safe="@"))
        r = httpx.get(url, headers={"Authorization": f"Bearer {settings.erp_api_key}"}, timeout=20)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()

    @staticmethod
    def _primero(data):
        if isinstance(data, list):
            return data[0] if data else None
        return data

    def buscar_pedido(self, numero: str) -> dict | None:
        d = self._primero(self._get(settings.erp_path_pedido, numero))
        if not d:
            return None
        return {
            "numero": d.get("numero") or d.get("id") or numero,
            "estado": d.get("estado") or d.get("status"),
            "cliente": d.get("cliente") or d.get("customer"),
            "monto": d.get("monto") or d.get("total"),
            "fecha_despacho": d.get("fecha_despacho") or d.get("delivery_date"),
        }

    def buscar_cliente(self, email: str) -> dict | None:
        d = self._primero(self._get(settings.erp_path_cliente, email))
        if not d:
            return None
        return {
            "nombre": d.get("nombre") or d.get("name"),
            "rut": d.get("rut") or d.get("tax_id"),
            "saldo_pendiente": d.get("saldo_pendiente") or d.get("balance"),
            "ejecutivo": d.get("ejecutivo") or d.get("sales_rep"),
        }

    def buscar_proveedor(self, email: str) -> dict | None:
        d = self._primero(self._get(settings.erp_path_proveedor, email))
        if not d:
            return None
        return {
            "nombre": d.get("nombre") or d.get("name"),
            "rut": d.get("rut") or d.get("tax_id"),
            "ordenes_abiertas": d.get("ordenes_abiertas") or d.get("open_orders"),
        }

    def buscar_productos(self, texto: str) -> list[dict]:
        data = self._get(settings.erp_path_productos, texto) or []
        if isinstance(data, dict):
            data = data.get("items") or data.get("data") or [data]
        return [{
            "sku": d.get("sku") or d.get("codigo") or d.get("code"),
            "nombre": d.get("nombre") or d.get("name"),
            "formato": d.get("formato") or d.get("unidad") or "",
            "precio_neto": d.get("precio_neto") or d.get("precio") or d.get("price"),
            "stock": d.get("stock") or d.get("quantity"),
            "descripcion": d.get("descripcion") or d.get("description") or "",
        } for d in data[:10]]

    def stock_producto(self, sku: str) -> dict | None:
        d = self._primero(self._get(settings.erp_path_stock, sku))
        if not d:
            return None
        return {"sku": sku, "stock": d.get("stock") or d.get("quantity"), "bodega": d.get("bodega")}
