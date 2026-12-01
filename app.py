"""Interfaz Gradio de Nova (NovaPlay). Ejecuta: python app.py"""
from __future__ import annotations

import csv
import inspect
from pathlib import Path

import gradio as gr

from src.agent import Nova
from src.tools import BORRADORES, INCIDENCIAS

_nova: Nova | None = None


def _get_nova() -> Nova:
    global _nova
    if _nova is None:
        _nova = Nova()
    return _nova


def chat(mensaje, historial, request: gr.Request):
    try:
        return _get_nova().responder(
            historial or [], mensaje, session_id=request.session_hash
        )
    except KeyError as e:
        return f"Falta configurar la variable de entorno {e}. Revisa el archivo .env."
    except Exception as e:  # noqa: BLE001 - mostramos el error en la demo
        return f"Ha ocurrido un error: {e}"


def cargar_incidencias():
    if not INCIDENCIAS.exists():
        return []
    with INCIDENCIAS.open(encoding="utf-8") as f:
        return [list(fila.values()) for fila in csv.DictReader(f)]


def cargar_borradores():
    if not BORRADORES.exists():
        return "Todavía no hay borradores."
    ficheros = sorted(Path(BORRADORES).glob("*.md"))
    if not ficheros:
        return "Todavía no hay borradores."
    return "\n\n---\n\n".join(f.read_text(encoding="utf-8") for f in ficheros)


CABECERAS = ["id", "fecha", "pedido", "tipo", "resumen", "prioridad", "revisión humana", "estado"]

EJEMPLOS = [
    "¿Cuánto tarda un envío a Canarias y cuánto cuesta?",
    "Compré la clave NP-1002 hace 4 días y no la he canjeado, quiero que me devuelvan el dinero",
    "La clave de mi pedido NP-1003 no funciona, ¿qué hago?",
    "Mi teclado del pedido NP-1004 no ha llegado todavía, ¿qué pasa?",
    "Los auriculares del pedido NP-1005 dejaron de funcionar, ¿tienen garantía?",
]

with gr.Blocks(title="Nova · Atención al cliente de NovaPlay") as demo:
    gr.Markdown("# 🎮 Nova · Atención al cliente de NovaPlay\nAsistente con IA. Las decisiones sobre reembolsos y garantías las toma siempre una persona.")
    with gr.Tab("Chat con Nova"):
        parametros_chat = {"fn": chat, "examples": EJEMPLOS}
        if "type" in inspect.signature(gr.ChatInterface).parameters:
            parametros_chat["type"] = "messages"
        gr.ChatInterface(**parametros_chat)
    with gr.Tab("Revisión humana"):
        gr.Markdown("Panel del equipo: incidencias registradas por el agente y borradores pendientes de revisar.")
        tabla = gr.Dataframe(headers=CABECERAS, interactive=False, label="Incidencias")
        borradores = gr.Markdown()
        gr.Button("🔄 Actualizar").click(lambda: (cargar_incidencias(), cargar_borradores()), None, [tabla, borradores])

if __name__ == "__main__":
    demo.launch()
