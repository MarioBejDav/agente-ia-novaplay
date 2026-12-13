# Proyecto 1 · Opción A: agente de atención al cliente para NovaPlay

**Autor:** Mario · **Ciclo:** DAM · **Fecha de entrega:** 15 de diciembre de 2026
**Repositorio:** <https://github.com/MarioBejDav/agente-ia-novaplay> (actualmente privado)

## 1. Resumen y problema de empresa

NovaPlay es una tienda ficticia de videojuegos y periféricos. Su equipo recibe consultas repetitivas sobre envíos, devoluciones, claves digitales, garantías y pedidos. Para resolverlas, una persona tiene que localizar la política correcta, comprobar los datos, registrar el caso y preparar una respuesta.

**Nova** es un agente conversacional que prepara ese trabajo. Busca información en las políticas, verifica pedidos, registra incidencias y redacta borradores. Una persona conserva el control de las decisiones que pueden afectar al cliente: Nova no aprueba reembolsos, no concede excepciones y no envía correos.

## 2. Qué hace el agente

1. El cliente describe su consulta en lenguaje natural desde el chat.
2. Nova interpreta la petición y decide qué información o herramientas necesita.
3. Para preguntas sobre condiciones comerciales, busca fragmentos relevantes de las políticas.
4. Antes de consultar un pedido, pide su identificador y el correo que el cliente utilizó en la compra. Antes de registrar una incidencia, pide un correo válido para responder.
5. Si hace falta seguimiento, registra la incidencia y prepara un borrador en la base local.
6. El equipo revisa el caso desde el panel protegido. Puede cambiar su estado, asignarlo al empleado conectado y abrir el borrador en Gmail para revisarlo y enviarlo manualmente.

El cliente puede consultar también una incidencia existente si facilita el identificador y el mismo correo de contacto. Si la verificación no coincide, el agente no revela el estado ni los datos del caso.

## 3. Uso del procesamiento del lenguaje natural

El agente usa PLN en cuatro partes:

1. **Comprensión de lenguaje libre.** El modelo interpreta la intención (por ejemplo, consultar un envío o pedir una devolución), identifica datos mencionados como el número de pedido y selecciona los pasos y herramientas pertinentes. No depende de que el cliente elija una categoría de un menú.
2. **Recuperación de información (RAG).** La consulta se compara con fragmentos de las políticas. Nova recibe esos fragmentos como contexto para contestar sobre las condiciones de la empresa.
3. **Uso de herramientas.** El modelo puede pedir una consulta de datos o una acción de escritura. Las herramientas comprueban los datos y aplican validaciones antes de responder.
4. **Generación de lenguaje.** El modelo formula una respuesta breve en el idioma del cliente y, en los casos que requieren seguimiento, redacta un borrador para revisión humana.

No se entrena un modelo propio ni se usa un clasificador separado. El modelo de lenguaje instruccional, el prompt y las herramientas guían la interpretación y el flujo de trabajo.

## 4. Por qué el PLN es útil y qué límites tiene

- Los clientes expresan el mismo problema de muchas maneras. La comprensión del lenguaje natural permite atender peticiones abiertas en vez de exigir palabras clave o formularios rígidos.
- Las políticas están escritas en texto. RAG permite actualizarlas editando documentos Markdown sin volver a entrenar el modelo.
- La combinación de búsqueda, consulta de datos y redacción reduce trabajo repetitivo y deja al equipo una incidencia organizada.
- La generación de lenguaje permite responder de manera comprensible y contextualizada.

El PLN es adecuado aquí para **buscar, resumir y preparar** trabajo. No debe tomar decisiones económicas o de garantía: un modelo puede interpretar mal una política o un pedido. Por ello, reembolsos, sustituciones, excepciones y envío del correo requieren intervención humana. Los datos de pedidos son ficticios y no existe conexión con una tienda real.

## 5. RAG y fuentes de datos

### Políticas

Las políticas están en seis documentos Markdown de `data/docs/`: devoluciones, claves digitales, garantías, envíos, programa NovaPlay Club y reglas de atención.

`src/rag.py` divide cada documento en fragmentos por encabezados `##`. Construye una matriz TF-IDF con `TfidfVectorizer` usando n-gramas de caracteres de 3 a 5 caracteres (`char_wb`). Para cada consulta calcula similitud coseno y devuelve como máximo cinco fragmentos que superan el umbral 0,08. Los n-gramas ayudan con variaciones morfológicas y errores leves de escritura en español, pero el método sigue siendo léxico: puede no reconocer sinónimos alejados.

La herramienta `buscar_politicas` entrega al modelo el texto recuperado. Si no encuentra resultados suficientes, indica que no se invente la política y se derive la consulta. La respuesta al cliente no revela nombres de ficheros ni títulos internos.

### Pedidos y persistencia

- `data/pedidos.json` contiene 13 pedidos ficticios con productos, fechas, estados y correos de ejemplo. La consulta requiere que coincidan el identificador y el correo; la herramienta no devuelve el nombre ni el correo guardado del cliente.
- `output/novaplay.sqlite3` se crea localmente y contiene incidencias, borradores, métricas agregadas y respuestas de Nova con sus valoraciones.
- `src/storage.py` migra una sola vez los CSV y borradores del formato antiguo, si existen.

## 6. Herramientas del agente

Las herramientas están definidas en `src/tools.py` con `@tool` de LangChain y se entregan a `create_deep_agent`. Por tanto, **sí se usan tools**: son parte central del agente y una de ellas realiza acciones de escritura, como exige la Opción A.

| Herramienta | Función | Tipo |
|---|---|---|
| `buscar_politicas` | Recupera fragmentos de las seis políticas. | Consulta RAG |
| `consultar_pedido` | Verifica identificador y correo; devuelve solo los datos necesarios del pedido. | Consulta de datos |
| `consultar_incidencia` | Verifica ID de incidencia y correo antes de mostrar el estado. | Consulta de datos |
| `registrar_incidencia` | Valida correo, categoría y prioridad y crea un caso pendiente de revisión en SQLite. | Acción autónoma |
| `redactar_borrador` | Guarda el asunto y cuerpo asociados a una incidencia válida con revisión humana. | Acción autónoma |

El agente no puede aprobar una devolución ni enviar un mensaje. El panel del equipo prepara un enlace de Gmail con el borrador, pero el empleado debe comprobarlo y pulsar enviar.

## 7. Arquitectura

```mermaid
flowchart TD
    C[Cliente] -->|Consulta en lenguaje natural| UI[Chat Gradio]
    UI --> A[Agente Nova<br/>DeepAgents y modelo vía OpenRouter]
    A -->|buscar_politicas| R[RAG TF-IDF]
    R --> D[(6 documentos Markdown)]
    A -->|consultar_pedido<br/>ID y correo| P[(pedidos.json ficticio)]
    A -->|consultar_incidencia<br/>ID y correo| DB[(SQLite local)]
    A -->|registrar_incidencia| DB
    A -->|redactar_borrador| DB
    DB --> H[Panel de equipo autenticado]
    H -->|Revisar, asignar y cambiar estado| DB
    H -->|Abrir borrador para revisión manual| G[Gmail]
    A -. Trazas opcionales .-> L[Langfuse]
    A -->|Respuesta| UI
```

## 8. Detalles técnicos

| Elemento | Implementación |
|---|---|
| Agente | DeepAgents sobre LangChain/LangGraph; el agente recibe las herramientas de `src/tools.py`. |
| Modelo | OpenRouter. El modelo se configura con `MODEL`; el código usa `openai/gpt-4o-mini` como valor alternativo y `.env.example` propone `openrouter/free`. |
| Parámetros | Temperatura 0,2 y límite de recursión 40 en la ejecución del agente. |
| RAG | scikit-learn, TF-IDF de n-gramas de caracteres (3–5), similitud coseno, fragmentos por sección y umbral 0,08. |
| Interfaz | Gradio montado en FastAPI. Chat público y panel de equipo con autenticación. |
| Persistencia | SQLite en `output/novaplay.sqlite3`; los pedidos de demostración se leen de JSON. |
| Observabilidad | Langfuse opcional, con un span `nova-chat-turn` por turno, etiquetas de sesión y callbacks de LangChain. |
| Pruebas | `python -m unittest discover -s tests -v`. Las pruebas cubren acceso al panel, herramientas, privacidad, persistencia, migración y flujos de revisión; no sustituyen una demostración con el proveedor real del modelo. |

## 9. Supervisión humana, seguridad y privacidad

- Cada incidencia creada requiere revisión humana y empieza como `Pendiente`.
- Solo personal autenticado puede ver el panel de operaciones. El estado y el empleado asignado se actualizan desde allí.
- El borrador no se envía automáticamente. El empleado revisa su destinatario y contenido en Gmail antes de enviarlo.
- La base local no guarda el historial completo ni el mensaje del cliente; guarda la respuesta de Nova, su sesión y valoración, métricas e información necesaria para gestionar incidencias.
- Si Langfuse está configurado, la aplicación envía una traza por turno y aplica filtros para correos, teléfonos y números que parecen tarjetas válidas. Este filtrado reduce la exposición, pero no garantiza detectar todos los datos sensibles; no deben introducirse datos reales en la demostración.
- `.env` contiene claves y credenciales y no debe subirse al repositorio.

## 10. Cómo probar y demostrar tres tareas distintas

Configura `.env`, instala dependencias como indica el README y ejecuta `python app.py`. El chat local queda en `http://127.0.0.1:7860`; el panel del equipo, en `http://127.0.0.1:7860/equipo/`.

Guion sugerido, usando únicamente los datos ficticios del proyecto:

1. **Consulta de política (RAG):** «¿Cuánto tarda un envío a Canarias y cuánto cuesta?»
2. **Consulta de pedido:** «¿Dónde está el pedido NP-1004? El correo usado en la compra es javier.soto@example.com».
3. **Acción y revisión humana:** «Quiero que reviséis el problema de mi pedido NP-1004; mi correo es javier.soto@example.com». Comprueba que se crea una incidencia y un borrador pendiente, y que el equipo puede abrir el borrador para revisarlo.
4. **Consulta autenticada de incidencia:** usa el ID generado en el paso anterior con el mismo correo para comprobar que solo se revela el estado si coinciden ambos datos.

Las consultas reales al modelo pueden variar; hay que ejecutar estas interacciones, comprobar sus resultados y guardar trazas compartibles de los casos exitosos. `python probar.py` prueba directamente RAG y herramientas, pero también crea una incidencia y un borrador de prueba en la base local.

## 11. Comprobación frente a la rúbrica de la Opción A

| Criterio | Evidencia actual | Qué falta para demostrarlo en la entrega |
|---|---|---|
| 3a — Caracterizar el uso del PLN (10 pt) | Explicado en las secciones 3, 5 y 8: comprensión de la petición, RAG, herramientas y generación. | Ninguna mejora técnica obligatoria; revisar que el profesor pueda acceder al documento. |
| 3d — Explicar utilidad y decisiones humanas (10 pt) | Sección 4 y controles de la sección 9 describen la tarea, utilidad, límites y revisión humana. | Ninguna mejora técnica obligatoria; revisar acceso al documento. |
| 3g — Diseño (2 pt) | Arquitectura, modelo, RAG, datos, herramientas y almacenamiento están descritos; el código implementa RAG, acciones y trazas Langfuse opcionales. | Configurar Langfuse y mostrar trazas reales para probar la observabilidad. |
| 3g — Tareas (2 pt) | El agente ofrece consultas de políticas, consulta de pedido, gestión de incidencias y consulta de estado. | Ejecutar correctamente al menos tres peticiones distintas y enlazar trazas públicas que las evidencien. Las pruebas unitarias no sustituyen esas trazas. |
| 3g — Aplicación (6 pt) | Hay chat Gradio y panel de operaciones; la aplicación se ejecuta localmente, tiene pruebas y el README explica cómo probarla. También hay un `Dockerfile` para quien prefiera desplegarla. | Grabar el vídeo de demostración. El enunciado citado permite entregar instrucciones para probar la app en lugar de un enlace desplegado. |

### Entregables que aún deben completarse

- **Repositorio:** <https://github.com/MarioBejDav/agente-ia-novaplay>. Es privado; invita al profesor o cambia la visibilidad para que pueda corregirlo.
- **Agente desplegado o instrucciones para probarlo:** las instrucciones locales están en el README; no hace falta desplegarlo si se acepta la alternativa citada. Si se prefiere un enlace público, el README explica cómo preparar un Space con Docker.
- **Vídeo corto con varias interacciones:** pendiente de grabar y enlazar.
- **Varias trazas públicas de Langfuse:** el texto completo de la Opción A compartido anteriormente las pedía; confirma si también aparecen en la versión definitiva y, si es así, genera, comparte y enlaza varias trazas. No se inventan enlaces en este documento.

## 12. Tecnologías del curso que se usan y que no

Se usan DeepAgents, herramientas de LangChain (`@tool`), RAG y la integración con Langfuse. **No se implementa un servidor MCP ni se usan skills como parte del runtime del agente.** En el apartado específico de la Opción A esos elementos no aparecen como requisitos mínimos; sí son obligatorios la búsqueda documental, al menos una acción autónoma y trazas de observabilidad. Conviene confirmar con el profesor si espera MCP o skills adicionales por haberlos mencionado en la introducción general.

El proyecto corresponde a la Opción A: no implementa los bucles de evaluación y mejora de la Opción B.

## 13. Limitaciones conocidas

- Los pedidos y políticas son datos de demostración; no hay conexión con sistemas reales de NovaPlay.
- TF-IDF puede no recuperar bien sinónimos o consultas muy alejadas de la redacción de la política.
- Las respuestas de un modelo pueden ser incorrectas. Las validaciones y la revisión humana reducen el riesgo, pero no lo eliminan.
- Langfuse es opcional en el código; sin claves configuradas no se generan trazas.
- El valor predeterminado es local (`127.0.0.1`); el contenedor Docker usa `0.0.0.0:7860`. Aún hay que desplegarlo y probarlo en un servicio público antes de afirmar que está publicado.
