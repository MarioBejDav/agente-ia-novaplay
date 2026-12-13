# NovaPlay: asistente de atención al cliente con IA

Nova es un agente de demostración para una tienda ficticia de videojuegos y periféricos. Responde consultas usando las políticas de la empresa, consulta pedidos de ejemplo y prepara incidencias y borradores para que los revise una persona.

## Cómo funciona

1. El cliente escribe en el chat.
2. Nova busca las políticas con RAG o usa herramientas para verificar el pedido y, si hace falta, el estado de una incidencia.
3. Si se necesita seguimiento, registra la incidencia y crea un borrador en la base de datos local.
4. El equipo revisa el caso desde el panel privado. El correo se abre preparado en Gmail, pero una persona debe revisarlo y enviarlo.

Nova no aprueba reembolsos, no toma decisiones de garantía y no envía correos automáticamente. Los pedidos del proyecto son ficticios.

## Ejecutarlo localmente en Windows

Abre PowerShell en esta carpeta y ejecuta:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edita `.env` y configura `OPENROUTER_API_KEY`. Para habilitar el panel privado, define también `STAFF_USERNAME` y una contraseña única de al menos 12 caracteres en `STAFF_PASSWORD`. Langfuse es opcional; para activarlo, configura sus claves pública y secreta, y la URL del servidor cuando corresponda.

Inicia la aplicación:

```powershell
python app.py
```

- Chat: <http://127.0.0.1:7860>
- Panel del equipo: <http://127.0.0.1:7860/equipo/>

Para comprobar el proyecto:

```powershell
python -m unittest discover -s tests -v
```

## Preparar el despliegue en Hugging Face Spaces

El proyecto incluye un `Dockerfile` porque la aplicación monta Gradio sobre FastAPI. Para crear un Space:

1. Crea un Space nuevo con el SDK **Docker** y copia/sube el código del proyecto, incluidos `Dockerfile` y `.dockerignore`.
2. En el `README.md` del Space añade al principio su configuración:

   ```yaml
   ---
   title: NovaPlay · Atención al cliente
   sdk: docker
   app_port: 7860
   ---
   ```

3. En los ajustes del Space añade como **secrets** `OPENROUTER_API_KEY`, `STAFF_USERNAME`, `STAFF_PASSWORD`, `LANGFUSE_PUBLIC_KEY` y `LANGFUSE_SECRET_KEY`. Usa una contraseña fuerte y exclusiva para el panel publicado. Configura `LANGFUSE_BASE_URL` y `MODEL` como variables normales.
4. Espera a que termine la construcción y prueba el chat, el panel autenticado y `/health`. El contenedor escucha en `0.0.0.0:7860`; localmente el valor predeterminado sigue siendo `127.0.0.1:7860`.
5. Copia el enlace público del Space a `docs/documento.md`. El repositorio de código de este proyecto es privado: concede acceso al profesor o cambia su visibilidad para la entrega.

El Space guarda SQLite dentro de `output/`; su contenido puede perderse cuando el contenedor se reinicia. Es un almacenamiento para la demostración, no una base de datos de producción.

### Trazas públicas de Langfuse

Configura las tres variables de Langfuse en el Space o en tu `.env` local, ejecuta al menos tres consultas diferentes con los datos ficticios y comprueba las trazas `nova-chat-turn`. Comparte las trazas desde Langfuse y pega sus enlaces en la sección de entregables de `docs/documento.md`. Revisa que no contengan información real antes de compartirlas.

## Herramientas del agente

El agente implementa cinco herramientas de LangChain (`@tool`): buscar políticas, consultar un pedido con identificador y correo, consultar una incidencia con identificador y correo, registrar incidencias y guardar borradores. Las acciones de escritura usan SQLite y requieren revisión humana cuando afectan a un cliente.

La búsqueda documental usa TF-IDF con n-gramas de caracteres; Langfuse registra trazas cuando está configurado. No se integra un servidor MCP: las herramientas son herramientas de LangChain.

## Estructura

- `app.py`: chat Gradio, indicador de respuesta, panel autenticado y endpoints.
- `src/agent.py`: prompt, modelo de OpenRouter, DeepAgents y conexión opcional a Langfuse.
- `src/tools.py`: herramientas del agente.
- `src/rag.py`: recuperación de políticas.
- `src/storage.py`: almacenamiento SQLite y migración de datos antiguos.
- `Dockerfile` y `.dockerignore`: imagen para despliegue y exclusión de secretos/datos locales del contexto Docker.
- `data/docs/`: seis documentos de políticas ficticias.
- `data/pedidos.json`: pedidos de prueba ficticios.
- `tests/`: pruebas automáticas.
- `docs/documento.md`: memoria técnica y comprobación de la rúbrica.

La aplicación local escucha en `127.0.0.1`; estas instrucciones sirven para probarla sin desplegarla. El `Dockerfile` permite crear un Space si prefieres entregar un enlace al agente. Para la entrega añade el vídeo corto y asegúrate de que el profesor puede acceder al repositorio, que actualmente es privado. En la versión completa de la Opción A compartida anteriormente también se pedían enlaces públicos a varias trazas de Langfuse; inclúyelos si ese requisito aparece en el enunciado definitivo.

La base de datos local se crea en `output/novaplay.sqlite3`. No se guardan los mensajes completos de los clientes; sí se almacenan respuestas de Nova, valoraciones, métricas e incidencias necesarias para el panel. **No publiques `.env`**: contiene claves y credenciales.
