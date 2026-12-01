"""Conectores de correo y ERP. Se elige el proveedor según .env."""
from ..config import settings


def get_email_connector():
    if settings.email_provider == "imap":
        from .email_imap import ImapConnector
        return ImapConnector()
    if settings.email_provider == "graph":
        from .email_graph import GraphConnector
        return GraphConnector()
    from .email_demo import DemoEmailConnector
    return DemoEmailConnector()


def get_erp_connector():
    if settings.erp_provider == "rest":
        from .erp_rest import RestErpConnector
        return RestErpConnector()
    from .erp_demo import DemoErpConnector
    return DemoErpConnector()
