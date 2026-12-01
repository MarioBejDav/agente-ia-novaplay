# NovaPlay: asistente de atención al cliente con IA

Nova es un proyecto de demostración para una tienda ficticia de videojuegos. Responde preguntas de clientes y ayuda al equipo a gestionar incidencias, pero no toma decisiones importantes.

## Cómo funciona

1. El cliente escribe en el chat.
2. Nova busca información en las políticas y los pedidos de ejemplo.
3. Si hay un problema que requiere seguimiento, Nova pide el correo del cliente antes de
   registrar la incidencia y preparar un borrador.
4. Una persona revisa el caso. Desde el panel privado puede abrir Gmail con el destinatario,
   el asunto y el borrador ya preparados; debe revisar el contenido y enviarlo manualmente.
   La aplicación no envía correos por sí sola.
5. Nova verifica un pedido solo si coinciden su identificador y el correo que el cliente
   proporciona. Las respuestas basadas en políticas no muestran fuentes documentales al cliente.

## Ejecutarlo

Necesitas Python. En Windows, abre una terminal en esta carpeta y ejecuta:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Edita `.env` y añade tu clave `OPENROUTER_API_KEY`. Configura también `STAFF_USERNAME` y
una contraseña única de al menos 12 caracteres en `STAFF_PASSWORD`; el panel interno no
muestra datos si las credenciales no están configuradas. Después inicia la aplicación:

```powershell
python app.py
```

Abre `http://127.0.0.1:7860` en el navegador para el chat. El panel del equipo está en
`http://127.0.0.1:7860/equipo/` y solicita inicio de sesión. Langfuse es opcional.
El panel permite buscar y filtrar casos, cambiar su estado, asignar al empleado conectado,
revisar borradores, consultar métricas agregadas y revisar las respuestas de Nova con las
valoraciones recibidas para mejorar el asistente.

## Contenido

- `app.py`: chat público y panel privado de operaciones.
- `src/storage.py`: almacenamiento SQLite y migración de los antiguos CSV/borradores.
- `src/`: agente, búsqueda de políticas, herramientas y observabilidad.
- `data/`: políticas y pedidos de ejemplo.
- `tests/`: pruebas del proyecto.

Las incidencias, borradores, métricas, valoraciones y respuestas de Nova se guardan en
`output/novaplay.sqlite3`; se conservan solo las respuestas de la IA, no los mensajes de los
clientes ni las conversaciones completas. Los pedidos y correos
de `data/pedidos.json` son ficticios y usan dominios de ejemplo. No publiques tu archivo
`.env`: contiene claves privadas y credenciales del panel.
