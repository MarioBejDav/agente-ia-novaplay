"""Agente de atención al cliente de NovaPlay (DeepAgents + OpenRouter + Langfuse)."""
from __future__ import annotations

import os
import uuid

from dotenv import load_dotenv

load_dotenv()

from langchain_openai import ChatOpenAI

from src.observability import get_langfuse_client, redact_sensitive_text
from src.tools import HERRAMIENTAS

PROMPT = """Eres Nova, el asistente virtual de atención al cliente de NovaPlay, una tienda online
de videojuegos y periféricos gaming. Hablas en español, de tú, con tono amable, claro y breve.

REGLAS:
1. Para cualquier duda sobre normas, plazos, costes o condiciones, usa PRIMERO buscar_politicas
   y responde solo con lo que digan las políticas. Si no hay información, dilo y deriva a una persona.
   Nunca inventes datos.
2. Si el cliente da un número de pedido (NP-xxxx), usa consultar_pedido para ver su situación real
   (fecha, estado, tipo de producto, si la clave está canjeada) y combínalo con las políticas.
3. Si el cliente quiere un reembolso, tiene una clave defectuosa, reclama garantía o hay un
   problema de envío: usa registrar_incidencia (con requiere_revision_humana=True) y después
   redactar_borrador con una respuesta para el cliente.
4. TÚ NUNCA APRUEBAS reembolsos, sustituciones ni excepciones, ni prometes que se concederán.
   Di claramente que una persona del equipo revisará el caso. Puedes indicar si, según las
   políticas, el caso parece cumplir o no las condiciones.
5. Si el cliente solo pregunta, responde sin registrar nada.
6. Al terminar, resume en 2-4 líneas qué has hecho y qué pasará a continuación.
"""


def _modelo() -> ChatOpenAI:
    return ChatOpenAI(
        model=os.getenv("MODEL", "openai/gpt-4o-mini"),
        api_key=os.environ["OPENROUTER_API_KEY"],
        base_url="https://openrouter.ai/api/v1",
        temperature=0.2,
    )


def crear_agente():
    from deepagents import create_deep_agent

    try:
        return create_deep_agent(model=_modelo(), tools=HERRAMIENTAS, system_prompt=PROMPT)
    except TypeError:  # versiones antiguas de deepagents usaban "instructions"
        return create_deep_agent(model=_modelo(), tools=HERRAMIENTAS, instructions=PROMPT)


class Nova:
    def __init__(self):
        self.agente = crear_agente()
        self.session_id = f"sesion-{uuid.uuid4().hex[:8]}"

    def responder(
        self, historial: list[dict], mensaje: str, session_id: str | None = None
    ) -> str:
        mensajes = [{"role": m["role"], "content": m["content"]} for m in historial]
        mensajes.append({"role": "user", "content": mensaje})

        def ejecutar(config: dict) -> str:
            resultado = self.agente.invoke({"messages": mensajes}, config=config)
            contenido = resultado["messages"][-1].content
            if isinstance(contenido, list):
                contenido = "".join(
                    b.get("text", "") for b in contenido if isinstance(b, dict)
                )
            return contenido

        cliente_langfuse = get_langfuse_client()
        if cliente_langfuse is None:
            return ejecutar({"recursion_limit": 40})

        from langfuse import propagate_attributes
        from langfuse.langchain import CallbackHandler

        with cliente_langfuse.start_as_current_observation(
            as_type="span", name="nova-chat-turn"
        ) as span:
            span.update(
                input={"message": redact_sensitive_text(mensaje)},
                metadata={"application": "novaplay", "feature": "customer-support"},
            )
            with propagate_attributes(
                session_id=session_id or self.session_id,
                tags=["novaplay", "customer-support"],
            ):
                respuesta = ejecutar(
                    {
                        "recursion_limit": 40,
                        "callbacks": [CallbackHandler()],
                    }
                )
            span.update(output={"response": redact_sensitive_text(respuesta)})
            return respuesta
