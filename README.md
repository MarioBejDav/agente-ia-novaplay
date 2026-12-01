# NovaPlay: asistente de atención al cliente con IA

Nova es un proyecto de demostración para una tienda ficticia de videojuegos. Responde preguntas de clientes y ayuda al equipo a gestionar incidencias, pero no toma decisiones importantes.

## Cómo funciona

1. El cliente escribe en el chat.
2. Nova busca información en las políticas y los pedidos de ejemplo.
3. Si hay un problema, registra una incidencia y prepara un borrador de respuesta.
4. Una persona revisa el caso y decide qué hacer. El borrador no se envía automáticamente.

## Ejecutarlo

Necesitas Python. En Windows, abre una terminal en esta carpeta y ejecuta:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Edita `.env` y añade tu clave `OPENROUTER_API_KEY`. Después inicia la aplicación:

```powershell
python app.py
```

Abre `http://127.0.0.1:7860` en el navegador. Langfuse es opcional y sirve para observar las conversaciones.

## Contenido

- `app.py`: chat y panel de revisión humana.
- `src/`: agente, búsqueda de políticas, herramientas y observabilidad.
- `data/`: políticas y pedidos de ejemplo.
- `tests/`: pruebas del proyecto.

Los pedidos son de ejemplo. No publiques tu archivo `.env`: contiene claves privadas.
