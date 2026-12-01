"""Herramientas del agente de NovaPlay.

- buscar_politicas      -> RAG sobre los documentos de la empresa
- consultar_pedido      -> consulta pedidos de ejemplo con verificación de correo
- registrar_incidencia  -> persiste casos para revisión humana
- redactar_borrador     -> guarda una respuesta pendiente de revisión
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from langchain_core.tools import tool

from src import storage
from src.rag import buscar

RAIZ = Path(__file__).resolve().parent.parent
PEDIDOS = RAIZ / "data" / "pedidos.json"
TIPOS = {"devolucion", "clave", "garantia", "envio", "otro"}
PRIORIDADES = {"baja", "normal", "alta"}
EMAIL_RE = re.compile(
    r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+"
)


@tool
def buscar_politicas(consulta: str) -> str:
    """Busca en las políticas de NovaPlay (devoluciones, claves digitales, garantía,
    envíos, programa Club, FAQ y reglas de atención). Úsala SIEMPRE antes de
    responder una duda sobre normas, plazos, costes o condiciones.

    Args:
        consulta: la pregunta o tema a buscar, en español.
    """
    resultados = buscar(consulta)
    if not resultados:
        return "Sin resultados relevantes en las políticas. No inventes la respuesta: deriva a una persona."
    return "\n\n".join(r["texto"] for r in resultados)


@tool
def consultar_pedido(id_pedido: str, email: str) -> str:
    """Consulta un pedido solo después de comprobar el identificador y el correo asociado.
    Pide ambos datos al cliente antes de usarla. Nunca reveles cuál de los dos datos no coincide.

    Args:
        id_pedido: identificador del pedido, por ejemplo "NP-1001".
        email: correo que el cliente afirma haber usado para ese pedido.
    """
    pedidos = json.loads(PEDIDOS.read_text(encoding="utf-8"))
    for p in pedidos:
        if p["id_pedido"].lower() == id_pedido.strip().lower():
            if not email.strip() or p["email"].casefold() != email.strip().casefold():
                return "No se pudo verificar el pedido. Comprueba el número y el correo registrado."
            datos_necesarios = {
                campo: p[campo]
                for campo in (
                    "id_pedido",
                    "fecha_compra",
                    "estado",
                    "total",
                    "club",
                    "lineas",
                )
            }
            return json.dumps(datos_necesarios, ensure_ascii=False, indent=2)
    return "No se pudo verificar el pedido. Comprueba el número y el correo registrado."


@tool
def consultar_incidencia(id_incidencia: str, email: str) -> str:
    """Consulta el estado de una incidencia solo si coinciden su ID y correo de contacto.

    Args:
        id_incidencia: identificador entregado al cliente, por ejemplo "INC-0007".
        email: correo que el cliente proporcionó al abrir el caso.
    """
    incidencia = storage.get_incident(id_incidencia.strip().upper())
    correo = email.strip()
    if (
        not incidencia
        or not EMAIL_RE.fullmatch(correo)
        or incidencia["email"].casefold() != correo.casefold()
    ):
        return "No se pudo verificar la incidencia. Comprueba el identificador y el correo."
    return (
        f"Estado: {incidencia['status']}. "
        f"Última actualización: {incidencia['updated_at']}."
    )


@tool
def registrar_incidencia(
    pedido: str,
    email: str,
    tipo: str,
    resumen: str,
    prioridad: str = "normal",
) -> str:
    """Registra una incidencia en la base local para revisión humana.
    Úsala cuando el cliente pida un reembolso, tenga una clave defectuosa, reclame garantía
    o haya un problema de envío. Toda incidencia requiere revisión humana.

    Args:
        pedido: número de pedido, o "sin pedido" si no hay.
        email: correo confirmado por el cliente para responderle.
        tipo: uno de devolucion, clave, garantia, envio, otro.
        resumen: descripción breve del problema y lo que pide el cliente.
        prioridad: baja, normal o alta.
    """
    email = email.strip()
    if not EMAIL_RE.fullmatch(email):
        return "Correo no válido. Pídele al cliente una dirección de correo válida; no se ha registrado la incidencia."
    tipo = tipo.strip().lower()
    if tipo not in TIPOS:
        return f"Tipo no válido: {tipo}. Usa uno de: {', '.join(sorted(TIPOS))}."
    prioridad = prioridad.strip().lower()
    if prioridad not in PRIORIDADES:
        return "Prioridad no válida. Usa baja, normal o alta."
    id_inc = storage.create_incident(
        pedido,
        email,
        tipo,
        resumen,
        prioridad.capitalize(),
        True,
    )
    return f"Incidencia {id_inc} registrada (pendiente de revisión humana)."


@tool
def redactar_borrador(id_incidencia: str, asunto: str, cuerpo: str) -> str:
    """Guarda un borrador de correo para el cliente. NO se envía: un agente humano lo revisa antes.
    Úsala después de registrar una incidencia que requiera revisión.

    Args:
        id_incidencia: identificador devuelto por registrar_incidencia, p. ej. "INC-0003".
        asunto: asunto del correo.
        cuerpo: texto del correo, tono amable, de tú, sin prometer reembolsos ni plazos no publicados.
    """
    if not re.fullmatch(r"INC-\d{4,}", id_incidencia):
        return "Identificador de incidencia no válido."
    incidencia = storage.get_incident(id_incidencia)
    if not incidencia:
        return f"No existe la incidencia {id_incidencia}."
    if not EMAIL_RE.fullmatch(incidencia["email"]):
        return "La incidencia no tiene un correo válido. Pídeselo al cliente antes de crear el borrador."
    if not incidencia["human_review_required"]:
        return "Solo se pueden crear borradores para incidencias pendientes de revisión humana."
    storage.save_draft(id_incidencia, asunto, cuerpo)
    return f"Borrador de {id_incidencia} guardado. Queda pendiente de revisión humana; no se ha enviado nada al cliente."


HERRAMIENTAS = [
    buscar_politicas,
    consultar_pedido,
    consultar_incidencia,
    registrar_incidencia,
    redactar_borrador,
]
