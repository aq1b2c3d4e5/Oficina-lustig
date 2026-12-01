"""Cliente Claude compartido por el clasificador, los informes y los borradores."""
import json
import logging

import anthropic

from ..config import settings

log = logging.getLogger("oficina.claude")
_cliente: anthropic.Anthropic | None = None


def cliente() -> anthropic.Anthropic:
    global _cliente
    if _cliente is None:
        _cliente = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    return _cliente


def preguntar(system: str, mensaje: str, *, schema: dict | None = None,
              effort: str = "medium", max_tokens: int = 16000) -> str | dict | None:
    """Llama a Claude. Si se entrega `schema`, devuelve un dict validado contra él.

    Devuelve None si Claude declina la solicitud o hay un error de API; quien
    llama decide el plan B (normalmente, el clasificador por palabras clave).
    """
    output_config: dict = {"effort": effort}
    if schema:
        output_config["format"] = {"type": "json_schema", "schema": schema}
    try:
        # Respaldo del lado del servidor: si el modelo declina, otro modelo continúa.
        resp = cliente().beta.messages.create(
            model=settings.claude_model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": mensaje}],
            output_config=output_config,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.RateLimitError:
        log.warning("Límite de uso de Claude alcanzado; se reintentará en la próxima sincronización.")
        return None
    except anthropic.APIStatusError as e:
        log.error("Error de la API de Claude (%s): %s", e.status_code, e.message)
        return None
    except anthropic.APIConnectionError:
        log.error("Sin conexión con la API de Claude.")
        return None

    if resp.stop_reason == "refusal":
        log.warning("Claude declinó la solicitud.")
        return None
    texto = "".join(b.text for b in resp.content if b.type == "text")
    if schema:
        try:
            return json.loads(texto)
        except json.JSONDecodeError:
            log.error("Respuesta JSON inválida de Claude.")
            return None
    return texto
