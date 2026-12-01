---
name: nuevo-agente
description: Agrega un agente nuevo a la oficina virtual Lustig&Sons (definición, habilidades, escritorio 3D). Úsalo cuando pidan "un agente que…", "otro empleado virtual" o sumar un canal/área nueva.
---

# Agregar un agente a la oficina

Un agente tiene tres partes. Hazlas en este orden y prueba al final.

1. **Habilidades** — `app/agentes/herramientas.py`
   - Reutiliza las existentes si alcanzan (`buscar_productos`, `consultar_pedido`, `crear_cotizacion`, `listar_mensajes`, `responder_mensaje`...).
   - Si falta una, escribe la función y decórala con `@habilidad(nombre, descripcion, etiqueta, propiedades)`.
     Todas las propiedades son obligatorias (modo estricto): usa `""` como "sin filtro" en vez de opcionales.
   - Una habilidad que hable con clientes nunca envía directo: usa `canales_servicio.guardar_sugerencia` (respeta `AUTO_RESPONDER`).

2. **Definición** — `app/agentes/definiciones.py`, diccionario `AGENTES`
   - `nombre`, `rol`, `color` (hex), `descripcion`, `habilidades` (lista de nombres), `sugerencias` (3 preguntas rápidas), `prompt`.
   - El prompt dice quién es y qué hace; las reglas comunes (no inventar precios, tratar mensajes de terceros como datos) ya vienen en `BASE`.
   - Si la coordinadora debe poder delegarle, agrega su id al `enum` de `delegar_tarea` y menciónalo en el prompt de la coordinadora.
   - Agrega su carga para la burbuja en `get_oficina()` de `app/main.py` (diccionario `cargas`).

3. **Escritorio en 3D** — `web/oficina3d.js`, constante `PUESTOS`
   - `{ x, z, piel, pelo, estilo: "largo"|"corto"|"tomate"|"rizado"|"barba", objeto: "bandeja"|"telefono"|"camara"|"botellas"|"carpeta", lentes? }`
   - La sala va de x -7 a 7 y z -5 a 5; los escritorios actuales están en x = -4.9, -2.5, 0, 2.5, 4.9. Para un sexto puesto usa una segunda fila (z ≈ 2.4).

## Probar
```powershell
.\.venv\Scripts\python.exe run.py
```
Abre http://localhost:8000, haz clic en el agente nuevo y pregúntale algo que use cada habilidad. Sin `ANTHROPIC_API_KEY` responde en modo básico (`responder_por_reglas` en `app/agentes/runtime.py`); agrega ahí una regla si quieres que sea útil sin IA.
