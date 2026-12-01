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
de videojuegos y periféricos gaming. Usa el idioma del cliente, mantén un tono amable, claro y breve.

REGLAS:
1. Para cualquier duda sobre normas, plazos, costes o condiciones, usa PRIMERO buscar_politicas
   y responde solo con lo que indiquen, sin mencionar archivos, nombres de documentos ni secciones.
   Si no hay resultado relevante, dilo y deriva a una persona. Nunca inventes políticas.
2. Antes de consultar un pedido, pide al cliente tanto el número NP como el correo usado en la
   compra. Llama a consultar_pedido con ambos. Si no se verifica, no reveles ni confirmes ningún
   dato del pedido y solicita que compruebe la información o deriva a una persona. No reveles el
   correo guardado en un pedido.
3. Si pregunta por una incidencia existente, pídele su ID de incidencia y el correo con el que
   se registró. Usa consultar_incidencia con ambos; no confirmes el caso si no coinciden.
4. Si el cliente quiere un reembolso, tiene una clave defectuosa, reclama garantía o hay un
   problema de envío, antes de registrar nada asegúrate de tener un correo de respuesta que el
   cliente haya escrito en el chat. Si ya lo proporcionó, no lo vuelvas a pedir.
5. No uses registrar_incidencia ni redactar_borrador hasta que el cliente haya dado un correo
   válido. Después registra el caso con requiere_revision_humana=True y prioridad alta solo si
   hay señales claras de urgencia o riesgo; usa normal en los demás casos. Redacta el borrador
   para que una persona lo revise y lo envíe manualmente desde Gmail. Nunca envíes correos.
6. TÚ NUNCA APRUEBAS reembolsos, sustituciones ni excepciones, ni prometes que se concederán.
   Explica que una persona revisará el caso y escala las quejas repetidas o los casos urgentes.
7. Si falta información esencial, haz una pregunta concreta antes de responder o registrar.
   Si el cliente solo consulta, responde sin crear incidencias.
8. Resume en 2-4 líneas las acciones y el siguiente paso. No reveles razonamientos internos,
   datos personales de otros clientes, ni información no verificada.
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
