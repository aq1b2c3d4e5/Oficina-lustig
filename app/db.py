"""Almacenamiento local en SQLite (no requiere instalar nada)."""
import json
import sqlite3
from contextlib import contextmanager

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS correos (
    id TEXT PRIMARY KEY,               -- Message-ID
    hilo TEXT,                          -- id de conversación
    carpeta TEXT NOT NULL,              -- 'entrada' | 'enviado'
    de_email TEXT, de_nombre TEXT,
    para TEXT,
    asunto TEXT, cuerpo TEXT,
    fecha TEXT NOT NULL,                -- ISO-8601 UTC
    analizado INTEGER DEFAULT 0,
    categoria TEXT,                     -- cliente | proveedor | trabajador | incidencia | otro
    subcategoria TEXT,
    prioridad TEXT,                     -- alta | media | baja
    resumen TEXT,
    requiere_respuesta INTEGER DEFAULT 0,
    info_faltante TEXT DEFAULT '[]',    -- JSON
    acciones TEXT DEFAULT '[]',         -- JSON
    entidades TEXT DEFAULT '{}',        -- JSON
    erp TEXT DEFAULT '{}',              -- JSON con datos traídos del ERP
    estado TEXT DEFAULT 'pendiente',    -- pendiente | esperando_info | respondido | resuelto | informativo
    estado_manual INTEGER DEFAULT 0,    -- 1 si un humano fijó el estado
    respondido_en TEXT,
    nota TEXT,
    borrador TEXT
);
CREATE INDEX IF NOT EXISTS idx_correos_hilo ON correos(hilo);
CREATE INDEX IF NOT EXISTS idx_correos_fecha ON correos(fecha);

CREATE TABLE IF NOT EXISTS informes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo TEXT NOT NULL,                 -- manana | tarde | manual
    creado_en TEXT NOT NULL,
    contenido TEXT NOT NULL,            -- Markdown
    datos TEXT DEFAULT '{}'
);

-- Conversación de cada agente con el equipo
CREATE TABLE IF NOT EXISTS chat (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agente TEXT NOT NULL,
    rol TEXT NOT NULL,                  -- user | assistant
    contenido TEXT NOT NULL,
    herramientas TEXT DEFAULT '[]',     -- habilidades usadas para responder
    tarea_id INTEGER,
    creado_en TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_agente ON chat(agente, id);

-- Tareas encargadas a los agentes (por personas o por la coordinadora)
CREATE TABLE IF NOT EXISTS tareas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agente TEXT NOT NULL,
    descripcion TEXT NOT NULL,
    estado TEXT DEFAULT 'pendiente',    -- pendiente | en_curso | completada | error
    resultado TEXT,
    origen TEXT DEFAULT 'persona',
    creado_en TEXT NOT NULL,
    terminado_en TEXT
);

-- Mensajes de WhatsApp e Instagram
CREATE TABLE IF NOT EXISTS mensajes_canal (
    id TEXT PRIMARY KEY,
    canal TEXT NOT NULL,                -- whatsapp | instagram
    tipo TEXT DEFAULT 'mensaje',        -- mensaje | comentario
    contacto TEXT NOT NULL,             -- teléfono o id de usuario
    nombre TEXT,
    texto TEXT NOT NULL,
    direccion TEXT NOT NULL,            -- entrante | saliente
    fecha TEXT NOT NULL,
    estado TEXT DEFAULT 'pendiente',    -- pendiente | borrador | respondido | ignorado
    sugerencia TEXT
);
CREATE INDEX IF NOT EXISTS idx_mc_canal ON mensajes_canal(canal, fecha);

CREATE TABLE IF NOT EXISTS cotizaciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente TEXT NOT NULL,
    items TEXT NOT NULL,                -- JSON
    neto INTEGER, iva INTEGER, total INTEGER,
    canal TEXT,
    creado_en TEXT NOT NULL
);
"""

JSON_COLS = ("info_faltante", "acciones", "entidades", "erp")


def init_db() -> None:
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    with conectar() as c:
        c.executescript(SCHEMA)


@contextmanager
def conectar():
    con = sqlite3.connect(settings.db_path)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def fila_a_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    for col in JSON_COLS:
        if col in d and isinstance(d[col], str):
            try:
                d[col] = json.loads(d[col])
            except json.JSONDecodeError:
                d[col] = [] if col in ("info_faltante", "acciones") else {}
    for col in ("analizado", "requiere_respuesta", "estado_manual"):
        if col in d:
            d[col] = bool(d[col])
    return d


def guardar_correo_crudo(c: sqlite3.Connection, m: dict) -> bool:
    """Inserta un correo si no existe. Devuelve True si es nuevo."""
    cur = c.execute(
        """INSERT OR IGNORE INTO correos (id, hilo, carpeta, de_email, de_nombre, para, asunto, cuerpo, fecha)
           VALUES (:id, :hilo, :carpeta, :de_email, :de_nombre, :para, :asunto, :cuerpo, :fecha)""",
        m,
    )
    return cur.rowcount > 0


def guardar_analisis(c: sqlite3.Connection, correo_id: str, a: dict) -> None:
    c.execute(
        """UPDATE correos SET analizado=1, categoria=?, subcategoria=?, prioridad=?, resumen=?,
           requiere_respuesta=?, info_faltante=?, acciones=?, entidades=?, erp=? WHERE id=?""",
        (
            a["categoria"], a.get("subcategoria", ""), a["prioridad"], a.get("resumen", ""),
            int(bool(a.get("requiere_respuesta"))),
            json.dumps(a.get("info_faltante", []), ensure_ascii=False),
            json.dumps(a.get("acciones", []), ensure_ascii=False),
            json.dumps(a.get("entidades", {}), ensure_ascii=False),
            json.dumps(a.get("erp", {}), ensure_ascii=False),
            correo_id,
        ),
    )
