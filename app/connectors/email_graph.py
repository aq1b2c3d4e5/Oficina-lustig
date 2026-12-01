"""Conector Microsoft 365 / Outlook vía Microsoft Graph (credenciales de aplicación).

Requisitos en Azure AD (Entra ID):
  1. Registrar una aplicación.
  2. Permisos de aplicación: Mail.Read y Mail.Send (con consentimiento de administrador).
  3. Crear un secreto de cliente y copiar tenant id, client id y secreto al .env.
"""
import re
from datetime import datetime, timezone

import httpx

from ..config import settings
from .base import EmailConnector

GRAPH = "https://graph.microsoft.com/v1.0"


class GraphConnector(EmailConnector):
    nombre = "graph"

    def __init__(self) -> None:
        self._token: str | None = None
        self._expira = 0.0

    def _auth(self) -> dict:
        ahora = datetime.now(timezone.utc).timestamp()
        if not self._token or ahora > self._expira - 60:
            r = httpx.post(
                f"https://login.microsoftonline.com/{settings.graph_tenant}/oauth2/v2.0/token",
                data={
                    "client_id": settings.graph_client_id,
                    "client_secret": settings.graph_secret,
                    "scope": "https://graph.microsoft.com/.default",
                    "grant_type": "client_credentials",
                },
                timeout=30,
            )
            r.raise_for_status()
            data = r.json()
            self._token = data["access_token"]
            self._expira = ahora + int(data.get("expires_in", 3600))
        return {"Authorization": f"Bearer {self._token}"}

    def _carpeta(self, carpeta: str, tipo: str, desde: datetime) -> list[dict]:
        campo = "receivedDateTime" if tipo == "entrada" else "sentDateTime"
        url = f"{GRAPH}/users/{settings.graph_mailbox}/mailFolders/{carpeta}/messages"
        params = {
            "$filter": f"{campo} ge {desde.strftime('%Y-%m-%dT%H:%M:%SZ')}",
            "$select": f"internetMessageId,conversationId,from,toRecipients,subject,body,{campo}",
            "$top": "100",
        }
        correos = []
        with httpx.Client(timeout=60, headers=self._auth()) as cli:
            siguiente: str | None = url
            while siguiente:
                r = cli.get(siguiente, params=params if siguiente == url else None)
                r.raise_for_status()
                data = r.json()
                for m in data.get("value", []):
                    remitente = (m.get("from") or {}).get("emailAddress", {})
                    cuerpo = (m.get("body") or {}).get("content", "")
                    if (m.get("body") or {}).get("contentType") == "html":
                        cuerpo = re.sub(r"<[^>]+>", " ", cuerpo)
                    correos.append({
                        "id": m.get("internetMessageId") or m["id"],
                        "hilo": m.get("conversationId"),
                        "carpeta": tipo,
                        "de_email": (remitente.get("address") or "").lower(),
                        "de_nombre": remitente.get("name") or "",
                        "para": ", ".join(t["emailAddress"]["address"] for t in m.get("toRecipients", [])),
                        "asunto": m.get("subject") or "",
                        "cuerpo": cuerpo[:20000],
                        "fecha": m.get(campo),
                    })
                siguiente = data.get("@odata.nextLink")
        return correos

    def obtener_correos(self, desde: datetime) -> list[dict]:
        return self._carpeta("inbox", "entrada", desde) + self._carpeta("sentitems", "enviado", desde)

    def enviar(self, para: list[str], asunto: str, cuerpo_html: str) -> None:
        r = httpx.post(
            f"{GRAPH}/users/{settings.graph_mailbox}/sendMail",
            headers=self._auth(),
            json={
                "message": {
                    "subject": asunto,
                    "body": {"contentType": "HTML", "content": cuerpo_html},
                    "toRecipients": [{"emailAddress": {"address": p}} for p in para],
                },
                "saveToSentItems": False,
            },
            timeout=30,
        )
        r.raise_for_status()
