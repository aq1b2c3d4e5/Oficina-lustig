"""Conector IMAP/SMTP genérico (Gmail, Outlook.com, cPanel, Zimbra...)."""
import email
import imaplib
import re
import smtplib
from datetime import datetime, timezone
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime

from ..config import settings
from .base import EmailConnector


def _decodificar(valor: str | None) -> str:
    if not valor:
        return ""
    try:
        return str(make_header(decode_header(valor)))
    except Exception:
        return valor


def _texto_plano(msg: email.message.Message) -> str:
    if msg.is_multipart():
        html = ""
        for parte in msg.walk():
            if parte.get_content_disposition() == "attachment":
                continue
            tipo = parte.get_content_type()
            payload = parte.get_payload(decode=True)
            if not payload:
                continue
            texto = payload.decode(parte.get_content_charset() or "utf-8", errors="replace")
            if tipo == "text/plain":
                return texto
            if tipo == "text/html" and not html:
                html = texto
        return re.sub(r"<[^>]+>", " ", html)
    payload = msg.get_payload(decode=True) or b""
    texto = payload.decode(msg.get_content_charset() or "utf-8", errors="replace")
    if msg.get_content_type() == "text/html":
        texto = re.sub(r"<[^>]+>", " ", texto)
    return texto


def _hilo(msg: email.message.Message, message_id: str) -> str:
    refs = (msg.get("References") or "").split()
    if refs:
        return refs[0]
    return msg.get("In-Reply-To") or message_id


class ImapConnector(EmailConnector):
    nombre = "imap"

    def _leer_carpeta(self, imap: imaplib.IMAP4_SSL, carpeta: str, tipo: str, desde: datetime) -> list[dict]:
        estado, _ = imap.select(f'"{carpeta}"', readonly=True)
        if estado != "OK":
            return []
        criterio = desde.strftime("%d-%b-%Y")
        _, data = imap.search(None, f"(SINCE {criterio})")
        correos = []
        for num in data[0].split():
            _, partes = imap.fetch(num, "(BODY.PEEK[])")
            if not partes or not isinstance(partes[0], tuple):
                continue
            msg = email.message_from_bytes(partes[0][1])
            mid = (msg.get("Message-ID") or f"<{tipo}-{num.decode()}@local>").strip()
            nombre, direccion = parseaddr(_decodificar(msg.get("From")))
            try:
                fecha = parsedate_to_datetime(msg.get("Date")).astimezone(timezone.utc)
            except Exception:
                fecha = datetime.now(timezone.utc)
            correos.append({
                "id": mid,
                "hilo": _hilo(msg, mid),
                "carpeta": tipo,
                "de_email": direccion.lower(),
                "de_nombre": nombre or direccion,
                "para": _decodificar(msg.get("To")),
                "asunto": _decodificar(msg.get("Subject")),
                "cuerpo": _texto_plano(msg)[:20000],
                "fecha": fecha.isoformat(),
            })
        return correos

    def obtener_correos(self, desde: datetime) -> list[dict]:
        imap = imaplib.IMAP4_SSL(settings.imap_host, settings.imap_port)
        try:
            imap.login(settings.imap_user, settings.imap_password)
            entrada = self._leer_carpeta(imap, settings.imap_inbox, "entrada", desde)
            enviados = self._leer_carpeta(imap, settings.imap_sent, "enviado", desde)
        finally:
            try:
                imap.logout()
            except Exception:
                pass
        return entrada + enviados

    def enviar(self, para: list[str], asunto: str, cuerpo_html: str) -> None:
        msg = EmailMessage()
        msg["From"] = settings.imap_user
        msg["To"] = ", ".join(para)
        msg["Subject"] = asunto
        msg.set_content("Abre este correo en un cliente compatible con HTML.")
        msg.add_alternative(cuerpo_html, subtype="html")
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as s:
            s.starttls()
            s.login(settings.imap_user, settings.imap_password)
            s.send_message(msg)
