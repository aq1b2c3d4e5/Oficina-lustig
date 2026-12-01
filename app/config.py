"""Configuración central, leída desde .env."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _env(key: str, default: str = "") -> str:
    return os.getenv(key, default).strip()


def _int(key: str, default: int) -> int:
    try:
        return int(_env(key, str(default)))
    except ValueError:
        return default


class Settings:
    empresa = _env("EMPRESA_NOMBRE", "Lustig&Sons")
    zona_horaria = _env("ZONA_HORARIA", "America/Santiago")
    dominio_interno = _env("DOMINIO_INTERNO", "lustigsons.cl").lower()

    anthropic_api_key = _env("ANTHROPIC_API_KEY")
    claude_model = _env("CLAUDE_MODEL", "claude-opus-5-5")

    email_provider = _env("EMAIL_PROVIDER", "demo").lower()
    imap_host = _env("IMAP_HOST")
    imap_port = _int("IMAP_PORT", 993)
    imap_user = _env("IMAP_USER")
    imap_password = _env("IMAP_PASSWORD")
    imap_inbox = _env("IMAP_FOLDER_INBOX", "INBOX")
    imap_sent = _env("IMAP_FOLDER_SENT", "Sent")
    smtp_host = _env("SMTP_HOST")
    smtp_port = _int("SMTP_PORT", 587)

    graph_tenant = _env("GRAPH_TENANT_ID")
    graph_client_id = _env("GRAPH_CLIENT_ID")
    graph_secret = _env("GRAPH_CLIENT_SECRET")
    graph_mailbox = _env("GRAPH_MAILBOX")

    email_dias_atras = _int("EMAIL_DIAS_ATRAS", 14)

    erp_provider = _env("ERP_PROVIDER", "demo").lower()
    erp_base_url = _env("ERP_BASE_URL").rstrip("/")
    erp_api_key = _env("ERP_API_KEY")
    erp_path_pedido = _env("ERP_PATH_PEDIDO", "/api/pedidos/{id}")
    erp_path_cliente = _env("ERP_PATH_CLIENTE", "/api/clientes?email={id}")
    erp_path_proveedor = _env("ERP_PATH_PROVEEDOR", "/api/proveedores?email={id}")
    erp_path_stock = _env("ERP_PATH_STOCK", "/api/productos/{id}/stock")

    informe_hora_manana = _env("INFORME_HORA_MANANA", "08:00")
    informe_hora_tarde = _env("INFORME_HORA_TARDE", "17:30")
    sync_cada_minutos = _int("SYNC_CADA_MINUTOS", 15)
    informe_destinatarios = [d.strip() for d in _env("INFORME_DESTINATARIOS").split(",") if d.strip()]

    sla_horas = {
        "alta": _int("SLA_ALTA", 4),
        "media": _int("SLA_MEDIA", 24),
        "baja": _int("SLA_BAJA", 48),
    }

    erp_path_productos = _env("ERP_PATH_PRODUCTOS", "/api/productos?q={id}")

    # Canales de Meta (WhatsApp Business Cloud API e Instagram Messaging)
    whatsapp_provider = _env("WHATSAPP_PROVIDER", "demo").lower()
    whatsapp_token = _env("WHATSAPP_TOKEN")
    whatsapp_phone_id = _env("WHATSAPP_PHONE_NUMBER_ID")
    instagram_provider = _env("INSTAGRAM_PROVIDER", "demo").lower()
    instagram_token = _env("INSTAGRAM_TOKEN")
    instagram_account_id = _env("INSTAGRAM_ACCOUNT_ID")
    meta_verify_token = _env("META_VERIFY_TOKEN", "lustig-verifica")
    meta_api_version = _env("META_API_VERSION", "v21.0")
    meta_app_secret = _env("META_APP_SECRET")
    # false = el agente deja un borrador y una persona lo aprueba (recomendado)
    auto_responder = _env("AUTO_RESPONDER", "false").lower() in ("1", "true", "si", "sí")

    puerto = _int("PUERTO", 8000)
    db_path = BASE_DIR / "data" / "oficina.db"

    @property
    def usa_claude(self) -> bool:
        return bool(self.anthropic_api_key)


settings = Settings()
