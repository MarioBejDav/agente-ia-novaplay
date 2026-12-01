"""Herramientas (tools) del agente de NovaPlay.

- buscar_politicas      -> RAG sobre los documentos de la empresa
- consultar_pedido      -> consulta una fuente de datos externa (simulada)
- registrar_incidencia  -> ACCIÓN: escribe en un registro CSV
- redactar_borrador     -> ACCIÓN: guarda un borrador de respuesta para revisión humana
"""
from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

from langchain_core.tools import tool

from src.rag import buscar

RAIZ = Path(__file__).resolve().parent.parent
PEDIDOS = RAIZ / "data" / "pedidos.json"
SALIDA = RAIZ / "output"
INCIDENCIAS = SALIDA / "incidencias.csv"
BORRADORES = SALIDA / "borradores"

CAMPOS = ["id", "fecha", "pedido", "tipo", "resumen", "prioridad", "requiere_revision_humana", "estado"]
TIPOS = {"devolucion", "clave", "garantia", "envio", "otro"}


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
    return "\n\n".join(
        f"[{r['fuente']} | {r['titulo']}]\n{r['texto']}" for r in resultados
    )


@tool
def consultar_pedido(id_pedido: str) -> str:
    """Consulta los datos operativos de un pedido (fecha, estado, líneas, importe y nivel Club).
    Úsala cuando el cliente mencione un número de pedido tipo NP-1001.

    Args:
        id_pedido: identificador del pedido, por ejemplo "NP-1001".
    """
    pedidos = json.loads(PEDIDOS.read_text(encoding="utf-8"))
    for p in pedidos:
        if p["id_pedido"].lower() == id_pedido.strip().lower():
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
    return f"No existe ningún pedido con el identificador {id_pedido}."


@tool
def registrar_incidencia(
    pedido: str,
    tipo: str,
    resumen: str,
    prioridad: str = "normal",
    requiere_revision_humana: bool = True,
) -> str:
    """Registra una incidencia en el sistema de atención al cliente (acción real: escribe en un CSV).
    Úsala cuando el cliente pida un reembolso, tenga una clave defectuosa, reclame garantía
    o haya un problema de envío. Las incidencias con reembolso, garantía, clave o queja
    DEBEN llevar requiere_revision_humana=True.

    Args:
        pedido: número de pedido, o "sin pedido" si no hay.
        tipo: uno de devolucion, clave, garantia, envio, otro.
        resumen: descripción breve del problema y lo que pide el cliente.
        prioridad: baja, normal o alta.
        requiere_revision_humana: True si una persona debe decidir.
    """
    tipo = tipo.strip().lower()
    if tipo not in TIPOS:
        return f"Tipo no válido: {tipo}. Usa uno de: {', '.join(sorted(TIPOS))}."
    SALIDA.mkdir(exist_ok=True)
    existe = INCIDENCIAS.exists()
    n = 1
    if existe:
        with INCIDENCIAS.open(encoding="utf-8") as f:
            n = sum(1 for _ in f)  # cabecera + filas = siguiente número
    id_inc = f"INC-{n:04d}"
    with INCIDENCIAS.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        if not existe:
            w.writeheader()
        w.writerow(
            {
                "id": id_inc,
                "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "pedido": pedido,
                "tipo": tipo,
                "resumen": resumen,
                "prioridad": prioridad,
                "requiere_revision_humana": "sí" if requiere_revision_humana else "no",
                "estado": "pendiente de revisión" if requiere_revision_humana else "abierta",
            }
        )
    return f"Incidencia {id_inc} registrada (estado: {'pendiente de revisión humana' if requiere_revision_humana else 'abierta'})."


@tool
def redactar_borrador(id_incidencia: str, asunto: str, cuerpo: str) -> str:
    """Guarda un borrador de correo para el cliente. NO se envía: un agente humano lo revisa antes.
    Úsala después de registrar una incidencia que requiera revisión.

    Args:
        id_incidencia: identificador devuelto por registrar_incidencia, p. ej. "INC-0003".
        asunto: asunto del correo.
        cuerpo: texto del correo, tono amable, de tú, sin prometer reembolsos ni plazos no publicados.
    """
    BORRADORES.mkdir(parents=True, exist_ok=True)
    ruta = BORRADORES / f"{id_incidencia}.md"
    ruta.write_text(
        f"# BORRADOR (pendiente de revisión humana)\n\n**Incidencia:** {id_incidencia}\n"
        f"**Asunto:** {asunto}\n\n{cuerpo}\n",
        encoding="utf-8",
    )
    return f"Borrador guardado en {ruta.name}. Queda pendiente de revisión humana; no se ha enviado nada al cliente."


HERRAMIENTAS = [buscar_politicas, consultar_pedido, registrar_incidencia, redactar_borrador]
