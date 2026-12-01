# Oficina virtual Lustig&Sons

Una secretaria virtual que lee el correo de la empresa, clasifica cada mensaje
(cliente, proveedor, trabajador, incidencia u otro), detecta qué falta por
responder y qué información falta, cruza los datos con el ERP y deja dos
informes al día (mañana y tarde) en un dashboard con gráficos.

Funciona de inmediato en **modo prueba** con correos y ERP de ejemplo. Para
pasarlo a producción solo se completan las credenciales en `.env`.

## Puesta en marcha

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env        # luego edita .env
.\.venv\Scripts\python.exe run.py
```

Abre http://localhost:8000 (la oficina en 3D). El dashboard también está
directo en http://localhost:8000/dashboard.

## La oficina

Una sala en 3D (Three.js) con cinco agentes en sus escritorios. Arrastra para
girar y usa la rueda para acercar.

| Agente | Rol | Habilidades |
|---|---|---|
| Michelle | Coordinadora | Panorama de correo y canales, reparte tareas al equipo, sigue tareas, informe |
| Michelle | Secretaria de correo | Bandeja, buscar/leer correos, marcar estados, borradores, informe, revisar correo |
| Andrés | WhatsApp | Leer y responder mensajes, catálogo, pedidos, cotizaciones |
| Andrés | Instagram | DM y comentarios, catálogo, cotizaciones, ideas de contenido |
| Michelle | Productos | Catálogo, stock, pedidos, fichas de clientes, cotizaciones |

- **Clic en un agente:** abre su chat. Puedes preguntarle o *encargarle una
  tarea*, que hace en segundo plano. La burbuja sobre su cabeza muestra su carga
  o "Trabajando".
- **Clic en la pizarra:** la cámara vuela hacia ella y abre el dashboard con
  todos los gráficos. La pizarra misma muestra los números del día en vivo.
- **Clic en el corcho:** muestra todas las tareas, con su resultado.
- **Pestaña Mensajes (los dos Andrés: WhatsApp e Instagram):** cada consulta de WhatsApp o
  Instagram con su respuesta sugerida. Puedes **aprobar y enviar**, editarla o
  ignorarla. Con `AUTO_RESPONDER=false` (por defecto) nada se envía sin
  aprobación.

Sin `ANTHROPIC_API_KEY` los agentes funcionan en *modo básico*: responden con
datos reales (catálogo, pendientes, pedidos), pero no redactan ni razonan.

## Skills de Claude Code incluidas

En `.claude/skills/` hay dos skills para seguir construyendo con Claude Code:

- `nuevo-agente`: pasos para sumar un agente (habilidades, definición y escritorio 3D).
- `conectar-integraciones`: cómo pasar correo, ERP, WhatsApp, Instagram y Claude a producción.

## Qué hace

| Función | Detalle |
|---|---|
| Lectura del correo | Cada 15 min (`SYNC_CADA_MINUTOS`), bandeja de entrada y enviados |
| Clasificación | Tipo, subtipo, prioridad, resumen, datos faltantes, acciones sugeridas, pedidos/OC/facturas/SKU detectados |
| Seguimiento | Sin responder, esperando información, respondido, resuelto. Plazo por prioridad (`SLA_*`) y marca de vencido |
| ERP | Trae cliente/proveedor, estado de pedidos y stock de los productos mencionados |
| Informes | 08:00 y 17:30 de lunes a sábado; también a pedido. Se pueden enviar por correo (`INFORME_DESTINATARIOS`) |
| Borradores | Redacta una respuesta para cada correo, pidiendo los datos que faltan |
| Dashboard | KPIs, parte del día, cola "Atender ahora", volumen diario por tipo, abiertos por tipo, antigüedad, tiempo de respuesta, ranking de remitentes, bandeja filtrable y detalle con la conversación |

## Conectar lo real

**Claude (IA):** agrega `ANTHROPIC_API_KEY`. Sin clave funciona con un
clasificador por palabras clave, menos preciso. Modelo por defecto:
`claude-opus-5-5` (cámbialo con `CLAUDE_MODEL`). Las llamadas tienen activado el
respaldo automático del servidor (`fallbacks: "default"`): si el modelo declina
una solicitud, otro modelo la completa.

**Correo**, elige uno:
- `EMAIL_PROVIDER=imap`: Gmail, Outlook.com, cPanel, Zimbra. En Gmail usa una
  *contraseña de aplicación* y `IMAP_FOLDER_SENT=[Gmail]/Enviados`.
- `EMAIL_PROVIDER=graph`: Microsoft 365. Registra una app en Entra ID con
  permisos de aplicación `Mail.Read` y `Mail.Send`.

**ERP:** `ERP_PROVIDER=rest`, `ERP_BASE_URL`, `ERP_API_KEY` y las rutas
`ERP_PATH_*`. Si tu ERP usa otros nombres de campo, ajusta
`app/connectors/erp_rest.py` (es el único archivo que conoce su formato). Para
un ERP sin API REST, crea una clase que herede de `ErpConnector` en
`app/connectors/base.py` y regístrala en `app/connectors/__init__.py`.

**WhatsApp e Instagram (Meta):** `WHATSAPP_PROVIDER=meta` / `INSTAGRAM_PROVIDER=meta`
con sus tokens. Configura el webhook de tu app de Meta en
`https://TU-DOMINIO/webhooks/meta` con `META_VERIFY_TOKEN`, y define
`META_APP_SECRET` para validar la firma. Cada mensaje nuevo llega a la oficina y el
agente del canal deja una respuesta sugerida.

Al cambiar de modo prueba a correo real, borra `data/oficina.db` para empezar
con una bandeja limpia.

## Estructura

```
app/
  config.py              lectura de .env
  db.py                  SQLite (data/oficina.db)
  main.py                API + servidor del dashboard
  scheduler.py           sincronización e informes programados
  agent/
    clasificador.py      análisis de cada correo (Claude o reglas)
    seguimiento.py       sincronización, ERP y estados
    metricas.py          indicadores del dashboard
    informes.py          informes mañana/tarde y borradores
    claude.py            cliente de Claude
  connectors/            correo (demo, IMAP, Graph) y ERP (demo, REST)
web/                     dashboard (HTML, CSS, JS + Chart.js)
```

## API

| Método | Ruta | Uso |
|---|---|---|
| GET | `/api/estado` | Conexiones, última revisión, próximos informes |
| POST | `/api/sincronizar` | Revisar el correo ahora |
| GET | `/api/metricas?dias=14` | Indicadores y series de los gráficos |
| GET | `/api/correos?estado=abiertos&categoria=cliente` | Bandeja filtrada |
| GET | `/api/correos/{id}/hilo` | Detalle y conversación |
| PATCH | `/api/correos/{id}` | `{"estado": "resuelto"}` (o `auto` para volver al cálculo automático) |
| POST | `/api/correos/{id}/borrador` | Redactar respuesta |
| GET/POST | `/api/informes` | Listar / generar (`{"tipo": "manual", "enviar": false}`) |

## Para dejarlo corriendo siempre

En un servidor o PC encendido: crea una tarea en el Programador de tareas de
Windows que ejecute `.venv\Scripts\python.exe run.py` al iniciar sesión, o
usa NSSM para instalarlo como servicio.
