# Nova: asistente con IA para la atención al cliente de NovaPlay

**Proyecto 1 · Opción A: asistente para una empresa**
Autor: Mario · Ciclo: DAM · Fecha de entrega: 1 de diciembre de 2026

## 1. Caso de uso

**NovaPlay** es una tienda online ficticia de videojuegos (físicos y claves digitales) y
periféricos gaming. Su equipo de atención al cliente recibe cada día decenas de consultas
repetitivas: plazos de envío, cómo se activa una clave, si un producto tiene garantía,
cuándo se puede devolver un juego. Cada consulta obliga a un trabajador a buscar la política
correcta, comprobar el pedido, registrar la incidencia y escribir un correo.

**Nova** es un agente que hace ese trabajo preparatorio. Atiende al cliente en un chat,
responde con las políticas oficiales, comprueba el pedido y, si hace falta una decisión,
deja la incidencia registrada y un borrador de respuesta para que la revise una persona.

## 2. Qué uso hace el agente del procesamiento del lenguaje natural

El agente usa PLN en varias etapas del proceso:

1. **Comprensión de la petición (modelo de lenguaje instruct).** El cliente escribe en
   lenguaje libre ("compré una clave hace cuatro días y quiero que me devuelvan el dinero").
   El modelo interpreta la **intención** (pedir un reembolso), extrae **entidades** (número de
   pedido, tipo de producto, plazo) y decide qué herramientas necesita. Es una clasificación
   de intención y una extracción de información, sin reglas escritas a mano.
2. **Recuperación de información (RAG).** Las políticas están en lenguaje natural. El agente
   convierte la consulta en una búsqueda sobre fragmentos de los documentos
   (representación TF-IDF de n-gramas de caracteres, que tolera plurales, conjugaciones y
   variaciones de redacción en español) y recupera los fragmentos más relevantes. El modelo
   responde basándose en ellos, lo que reduce las alucinaciones.
3. **Razonamiento con herramientas (agente).** El modelo combina lo que dicen las políticas
   con los datos del pedido (por ejemplo, si la clave ya está canjeada) para valorar si el caso
   parece cumplir las condiciones, y planifica los pasos: buscar, consultar, registrar, redactar.
4. **Generación de lenguaje.** Redacta la respuesta al cliente y el borrador de correo, con
   tono amable y adaptado a la situación, sin prometer lo que no puede decidir.

## 3. Por qué es útil el PLN en este caso

- **Los clientes no formulan sus problemas con palabras clave.** Una búsqueda por palabras
  exactas o un menú de opciones fallan cuando alguien escribe "me han cobrado y no me llega
  nada". Un modelo de lenguaje entiende la intención.
- **La información está en texto.** Las políticas cambian y están escritas en lenguaje natural;
  RAG permite actualizar la base de conocimiento editando documentos, sin reentrenar nada.
- **Tarea repetitiva y de bajo riesgo en su parte preparatoria.** Buscar la norma, mirar el
  pedido y redactar el correo ahorra tiempo al trabajador. La parte de riesgo (dinero) no
  se automatiza.
- **Respuesta inmediata** las 24 horas, mientras el equipo humano trabaja de lunes a sábado.

**Cuándo no sería adecuado:** para aprobar reembolsos o decidir excepciones sin supervisión,
porque un modelo puede equivocarse; por eso esas decisiones quedan en manos de una persona.

## 4. Decisiones que quedan en manos de una persona

| Decide el agente (autónomo) | Decide una persona (revisión humana) |
|---|---|
| Responder dudas con las políticas | Aprobar o rechazar cualquier reembolso |
| Consultar el estado de un pedido | Sustituir una clave o conceder una excepción |
| Registrar la incidencia | Aceptar una reclamación de garantía |
| Preparar un borrador de respuesta | Revisar y enviar el borrador al cliente |
| Derivar cuando no sabe | Atender quejas formales o casos con tono conflictivo |

El agente **nunca envía** correos ni aprueba importes: solo escribe en el registro de
incidencias y guarda borradores. El panel "Revisión humana" de la interfaz muestra lo
pendiente.

## 5. Arquitectura

```mermaid
flowchart TD
    C[Cliente] -->|mensaje| UI[Interfaz Gradio]
    UI --> A[Agente Nova<br/>DeepAgents + LLM en OpenRouter]
    A -->|consulta| T1[buscar_politicas<br/>RAG TF-IDF]
    T1 --> D[(Documentos de NovaPlay<br/>6 ficheros Markdown)]
    A -->|consulta| T2[consultar_pedido]
    T2 --> P[(pedidos.json<br/>fuente de datos simulada)]
    A -->|acción| T3[registrar_incidencia]
    T3 --> I[(incidencias.csv)]
    A -->|acción| T4[redactar_borrador]
    T4 --> B[(borradores/*.md)]
    I --> H[Panel de revisión humana]
    B --> H
    H -->|decide y envía| C
    A -. trazas .-> L[Langfuse]
    A -->|respuesta| UI
```

## 6. Detalles técnicos

| Elemento | Detalle |
|---|---|
| Framework del agente | DeepAgents (LangChain / LangGraph) |
| Modelo de lenguaje | `openai/gpt-4o-mini` vía OpenRouter (configurable con la variable `MODEL`) |
| RAG | `scikit-learn` TfidfVectorizer, n-gramas de caracteres (3-5), similitud coseno, fragmentos por secciones, umbral mínimo de relevancia |
| Fuentes de datos | 6 documentos Markdown de políticas y `pedidos.json` (5 pedidos ficticios) |
| Herramientas | `buscar_politicas`, `consultar_pedido`, `registrar_incidencia`, `redactar_borrador` |
| Acciones autónomas | Escritura en `output/incidencias.csv` y en `output/borradores/` |
| Observabilidad | Langfuse (CallbackHandler de LangChain), una traza por turno y `session_id` por conversación |
| Interfaz | Gradio (chat y panel de revisión humana), desplegada en Hugging Face Spaces |

**Controles de fiabilidad:** el prompt obliga a consultar las políticas antes de responder, a
no inventar datos y a no prometer reembolsos; la herramienta de incidencias valida el tipo
y marca por defecto la revisión humana; si el RAG no encuentra nada relevante, la herramienta
indica que se debe derivar a una persona. Las trazas tienen un nombre estable por turno,
registran solo el mensaje y la respuesta como entrada/salida de alto nivel, agrupan los turnos
de cada sesión y enmascaran correos, teléfonos y tarjetas antes de exportarse. La consulta de
pedidos omite el nombre y el correo del cliente porque no son necesarios para resolver el caso.

**Limitaciones:** el RAG léxico (TF-IDF) puede fallar con sinónimos muy distantes (se podría
sustituir por embeddings); los datos de pedidos son simulados; el modelo puede cometer errores,
por lo que la revisión humana es obligatoria en los casos con dinero.

## 7. Peticiones resueltas y trazas

| # | Petición | Herramientas usadas | Resultado | Traza |
|---|---|---|---|---|
| 1 | Plazo y coste de envío a Canarias | buscar_politicas | Respuesta con la política | _(enlace)_ |
| 2 | Reembolso de la clave NP-1002 (4 días, sin canjear) | consultar_pedido, buscar_politicas, registrar_incidencia, redactar_borrador | Incidencia + borrador, pendiente de revisión | _(enlace)_ |
| 3 | Clave NP-1003 que no funciona (ya canjeada) | consultar_pedido, buscar_politicas, registrar_incidencia, redactar_borrador | Explica el caso, deriva a persona | _(enlace)_ |
| 4 | Garantía de los auriculares NP-1005 | consultar_pedido, buscar_politicas, registrar_incidencia | Garantía vigente (Club Oro), incidencia registrada | _(enlace)_ |

_(Completa los enlaces públicos de Langfuse tras ejecutar las pruebas: en cada traza, botón
"Share" > "Public".)_


