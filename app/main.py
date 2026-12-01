"""API y servidor del dashboard."""
import logging
import threading
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db, scheduler
from .agent import informes, metricas, seguimiento
from .config import BASE_DIR, settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
WEB = BASE_DIR / "web"


def _arranque() -> None:
    from .agentes import canales_servicio
    canales_servicio.sembrar_demo()
    seguimiento.sincronizar()
    with db.conectar() as c:
        hay = c.execute("SELECT COUNT(*) FROM informes").fetchone()[0]
    if not hay:
        informes.generar("manana", enviar=False)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    threading.Thread(target=_arranque, daemon=True).start()
    scheduler.iniciar()
    yield
    scheduler.planificador.shutdown(wait=False)


app = FastAPI(title=f"Oficina virtual {settings.empresa}", lifespan=lifespan)


@app.get("/api/estado")
def estado():
    return {
        "empresa": settings.empresa,
        "correo": settings.email_provider,
        "erp": settings.erp_provider,
        "claude": settings.usa_claude,
        "modelo": settings.claude_model if settings.usa_claude else None,
        "ultima_sync": seguimiento.ultima_sync,
        "proximas": scheduler.proximas_ejecuciones(),
        "horarios": {"manana": settings.informe_hora_manana, "tarde": settings.informe_hora_tarde},
        "sla": settings.sla_horas,
        "sync_cada_minutos": settings.sync_cada_minutos,
        "zona_horaria": settings.zona_horaria,
    }


@app.post("/api/sincronizar")
def sincronizar():
    return seguimiento.sincronizar()


@app.get("/api/metricas")
def get_metricas(dias: int = 14):
    return metricas.calcular(max(1, min(dias, 60)))


@app.get("/api/correos")
def get_correos(dias: int = 14, estado: str | None = None, categoria: str | None = None):
    lista = metricas.correos_entrada(max(1, min(dias, 60)))
    if estado == "abiertos":
        lista = [c for c in lista if c["estado"] in metricas.ABIERTOS]
    elif estado == "vencidos":
        lista = [c for c in lista if c["vencido"]]
    elif estado:
        lista = [c for c in lista if c["estado"] == estado]
    if categoria:
        lista = [c for c in lista if c["categoria"] == categoria]
    for c in lista:
        c["cuerpo"] = c["cuerpo"][:400]
    return lista


def _correo(correo_id: str) -> dict:
    with db.conectar() as c:
        row = c.execute("SELECT * FROM correos WHERE id=?", (correo_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Ese correo ya no está en la bandeja.")
    d = db.fila_a_dict(row)
    d.update(seguimiento.vencimiento(d))
    d["remitente"] = metricas.nombre_remitente(d)
    return d


@app.get("/api/correos/{correo_id:path}/hilo")
def get_hilo(correo_id: str):
    d = _correo(correo_id)
    with db.conectar() as c:
        rows = c.execute("SELECT id, carpeta, de_nombre, de_email, asunto, cuerpo, fecha FROM correos "
                         "WHERE hilo=? ORDER BY fecha", (d["hilo"],)).fetchall()
    return {"correo": d, "hilo": [dict(r) for r in rows]}


class CambioEstado(BaseModel):
    estado: Literal["pendiente", "esperando_info", "respondido", "resuelto", "informativo", "auto"]
    nota: str | None = None


@app.patch("/api/correos/{correo_id:path}")
def patch_correo(correo_id: str, cambio: CambioEstado):
    _correo(correo_id)
    with db.conectar() as c:
        if cambio.estado == "auto":
            c.execute("UPDATE correos SET estado_manual=0, nota=COALESCE(?, nota) WHERE id=?", (cambio.nota, correo_id))
        else:
            c.execute("UPDATE correos SET estado=?, estado_manual=1, nota=COALESCE(?, nota) WHERE id=?",
                      (cambio.estado, cambio.nota, correo_id))
    seguimiento.recalcular_estados()
    return _correo(correo_id)


@app.post("/api/correos/{correo_id:path}/borrador")
def post_borrador(correo_id: str):
    d = _correo(correo_id)
    texto = informes.borrador(d)
    with db.conectar() as c:
        c.execute("UPDATE correos SET borrador=? WHERE id=?", (texto, correo_id))
    return {"borrador": texto}


@app.get("/api/informes")
def get_informes(limite: int = 20):
    with db.conectar() as c:
        rows = c.execute("SELECT id, tipo, creado_en, contenido FROM informes ORDER BY id DESC LIMIT ?",
                         (limite,)).fetchall()
    return [dict(r) for r in rows]


class NuevoInforme(BaseModel):
    tipo: Literal["manana", "tarde", "manual"] = "manual"
    enviar: bool = False


@app.post("/api/informes")
def post_informe(body: NuevoInforme):
    seguimiento.sincronizar()
    return informes.generar(body.tipo, enviar=body.enviar)


# ===================== Oficina: agentes, tareas y canales =====================
from fastapi import BackgroundTasks, Request  # noqa: E402
from fastapi.responses import PlainTextResponse  # noqa: E402

from .agentes import canales_servicio, runtime  # noqa: E402
from .agentes.definiciones import AGENTES, publico  # noqa: E402
from .connectors import canales  # noqa: E402


def _agente(agente_id: str) -> str:
    if agente_id not in AGENTES:
        raise HTTPException(404, "Ese agente no trabaja en esta oficina.")
    return agente_id


@app.get("/api/agentes")
def get_agentes():
    return [publico(a) for a in AGENTES]


class MensajeChat(BaseModel):
    texto: str


@app.get("/api/agentes/{agente_id}/chat")
def get_chat(agente_id: str):
    return runtime.historial(_agente(agente_id))


@app.post("/api/agentes/{agente_id}/chat")
def post_chat(agente_id: str, body: MensajeChat):
    if not body.texto.strip():
        raise HTTPException(400, "Escribe un mensaje.")
    return runtime.conversar(_agente(agente_id), body.texto.strip())


@app.post("/api/agentes/{agente_id}/tareas")
def post_tarea(agente_id: str, body: MensajeChat):
    if not body.texto.strip():
        raise HTTPException(400, "Describe la tarea.")
    return runtime.encargar_tarea(_agente(agente_id), body.texto.strip())


@app.get("/api/tareas")
def get_tareas():
    return runtime.tareas()


def _pendientes_canal() -> dict:
    with db.conectar() as c:
        filas = c.execute("SELECT canal, COUNT(*) FROM mensajes_canal WHERE direccion='entrante' "
                          "AND estado IN ('pendiente','borrador') GROUP BY canal").fetchall()
    return {f[0]: f[1] for f in filas}


@app.get("/api/oficina")
def get_oficina():
    m = metricas.calcular(14)
    k = m["kpi"]
    canal = _pendientes_canal()
    lista_tareas = runtime.tareas(12)
    abiertas = sum(1 for t in lista_tareas if t["estado"] in ("pendiente", "en_curso"))
    with db.conectar() as c:
        cot_hoy = c.execute("SELECT COUNT(*) FROM cotizaciones WHERE creado_en >= date('now')").fetchone()[0]
    cargas = {
        "coordinadora": (abiertas, "tareas abiertas"),
        "correo": (k["sin_responder"], "sin responder"),
        "whatsapp": (canal.get("whatsapp", 0), "por responder"),
        "instagram": (canal.get("instagram", 0), "por responder"),
        "productos": (cot_hoy, "cotizaciones hoy"),
    }
    vol = m["volumen_diario"]
    return {
        "agentes": [{**publico(a), "ocupado": runtime.ocupado(a), "carga": cargas[a][0], "carga_texto": cargas[a][1]}
                    for a in AGENTES],
        "pizarra": {
            "kpi": k,
            "canales": canal,
            "dias": vol["dias"],
            "totales": [sum(vol["series"][cat][i] for cat in vol["series"]) for i in range(len(vol["dias"]))],
        },
        "tareas": lista_tareas[:6],
        "claude": settings.usa_claude,
    }


@app.get("/api/mensajes")
def get_mensajes(canal: str | None = None, estado: str | None = None):
    return canales_servicio.listar(canal, estado)


@app.post("/api/mensajes/{mid}/sugerir")
def post_sugerir(mid: str):
    m = canales_servicio.obtener(mid)
    if not m:
        raise HTTPException(404, "Ese mensaje ya no existe.")
    if settings.usa_claude:
        instruccion = (f"Redacta la respuesta al mensaje {mid} de {m['nombre']} por {m['canal']}: \"{m['texto']}\". "
                       "Verifica datos con tus habilidades y guárdala con responder_mensaje.")
        runtime._marcar(m["canal"], +1)
        try:
            runtime._correr(m["canal"], [{"role": "user", "content": runtime._contexto() + instruccion}])
        finally:
            runtime._marcar(m["canal"], -1)
    else:
        canales_servicio.guardar_sugerencia(mid, canales_servicio.sugerencia_por_reglas(m))
    return canales_servicio.obtener(mid)


@app.post("/api/mensajes/{mid}/enviar")
def post_enviar(mid: str, body: MensajeChat):
    try:
        return canales_servicio.enviar_respuesta(mid, body.texto.strip())
    except ValueError as e:
        raise HTTPException(404, str(e))
    except Exception as e:
        raise HTTPException(502, f"El canal rechazó el envío: {e}")


@app.post("/api/mensajes/{mid}/ignorar")
def post_ignorar(mid: str):
    canales_servicio.marcar(mid, "ignorado")
    return {"ok": True}


# Webhook de Meta (WhatsApp Business e Instagram)
@app.get("/webhooks/meta")
def verificar_webhook(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and p.get("hub.verify_token") == settings.meta_verify_token:
        return PlainTextResponse(p.get("hub.challenge", ""))
    raise HTTPException(403, "Token de verificación incorrecto.")


@app.post("/webhooks/meta")
async def recibir_webhook(request: Request, tareas_fondo: BackgroundTasks):
    cuerpo = await request.body()
    if settings.meta_app_secret:  # verifica que el aviso venga realmente de Meta
        import hashlib
        import hmac
        firma = "sha256=" + hmac.new(settings.meta_app_secret.encode(), cuerpo, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(firma, request.headers.get("X-Hub-Signature-256", "")):
            raise HTTPException(403, "Firma inválida.")
    import json as _json
    nuevos = canales_servicio.guardar_entrantes(canales.leer_webhook(_json.loads(cuerpo or b"{}")))
    for mid in nuevos:  # el agente del canal prepara la respuesta apenas llega el mensaje
        tareas_fondo.add_task(post_sugerir, mid)
    return {"recibidos": len(nuevos)}


app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.get("/")
def oficina():
    return FileResponse(WEB / "oficina.html")


@app.get("/dashboard")
def dashboard():
    return FileResponse(WEB / "index.html")
