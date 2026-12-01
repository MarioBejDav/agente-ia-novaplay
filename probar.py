"""Prueba local SIN modelo de lenguaje: RAG y herramientas. Ejecuta: python probar.py"""
from src.rag import buscar
from src.tools import consultar_pedido, redactar_borrador, registrar_incidencia

consultas = [
    "¿cuánto tarda un envío a Canarias?",
    "quiero devolver una clave digital",
    "mis auriculares dejaron de funcionar, ¿tienen garantía?",
    "¿puedo pagar con Bizum?",
    "¿cuántos puntos necesito para el nivel oro?",
]
for q in consultas:
    r = buscar(q, k=1)
    print(f"\nP: {q}\n -> {r[0]['titulo'] if r else 'SIN RESULTADO'} ({r[0]['puntuacion'] if r else '-'})")

print(
    "\n",
    consultar_pedido.invoke(
        {"id_pedido": "NP-1002", "email": "carlos.mendez@example.com"}
    )[:120],
    "...",
)
incidencia = registrar_incidencia.invoke(
    {
        "pedido": "NP-1002",
        "email": "carlos.mendez@example.com",
        "tipo": "devolucion",
        "resumen": "prueba",
    }
)
print(incidencia)
id_incidencia = incidencia.split()[1] if incidencia.startswith("Incidencia ") else ""
if id_incidencia:
    print(
        redactar_borrador.invoke(
            {
                "id_incidencia": id_incidencia,
                "asunto": "Prueba",
                "cuerpo": "Hola",
            }
        )
    )
