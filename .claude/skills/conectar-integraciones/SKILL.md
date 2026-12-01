---
name: conectar-integraciones
description: Guía para pasar la oficina virtual Lustig&Sons de modo prueba a producción - correo (IMAP/Microsoft 365), ERP, WhatsApp Business, Instagram y Claude. Úsalo cuando pidan conectar credenciales, un ERP específico o un canal real.
---

# Conectar integraciones reales

Todo se configura en `.env` (copiar de `.env.example`). Nunca escribas credenciales en el código ni las muestres en el chat.

| Integración | Variables | Archivo que la implementa |
|---|---|---|
| Claude | `ANTHROPIC_API_KEY`, `CLAUDE_MODEL` | `app/agent/claude.py`, `app/agentes/runtime.py` |
| Correo IMAP (Gmail, cPanel) | `EMAIL_PROVIDER=imap`, `IMAP_*`, `SMTP_*` | `app/connectors/email_imap.py` |
| Microsoft 365 | `EMAIL_PROVIDER=graph`, `GRAPH_*` | `app/connectors/email_graph.py` |
| ERP REST | `ERP_PROVIDER=rest`, `ERP_BASE_URL`, `ERP_API_KEY`, `ERP_PATH_*` | `app/connectors/erp_rest.py` |
| WhatsApp Business | `WHATSAPP_PROVIDER=meta`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | `app/connectors/canales.py` |
| Instagram | `INSTAGRAM_PROVIDER=meta`, `INSTAGRAM_TOKEN`, `INSTAGRAM_ACCOUNT_ID` | `app/connectors/canales.py` |

## ERP sin API REST o con otro formato
Crea `app/connectors/erp_<nombre>.py` con una clase que herede de `ErpConnector` (`app/connectors/base.py`) e implemente
`buscar_pedido`, `buscar_cliente`, `buscar_proveedor`, `stock_producto` y `buscar_productos`, devolviendo las mismas llaves
que `erp_demo.py`. Regístrala en `get_erp_connector()` de `app/connectors/__init__.py`. Pruébala con
`python -c "from app.connectors import get_erp_connector as g; print(g().buscar_productos('cloro'))"`.

## WhatsApp e Instagram (Meta)
1. App en developers.facebook.com con los productos WhatsApp e Instagram.
2. Webhook: `https://<dominio-publico>/webhooks/meta`, token = `META_VERIFY_TOKEN`; suscribir `messages` (WhatsApp)
   y `messages` + `comments` (Instagram). Define `META_APP_SECRET` para validar la firma de cada aviso.
3. El servidor necesita una URL pública con HTTPS (un túnel como cloudflared sirve para pruebas).
4. Deja `AUTO_RESPONDER=false` al comenzar: los agentes dejan borradores y una persona los aprueba en la pestaña Mensajes.

## Después de conectar
Borra `data/oficina.db` para quitar los datos de prueba y reinicia `run.py`.
