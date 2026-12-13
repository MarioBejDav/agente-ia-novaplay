"""NovaPlay customer chat and authenticated local staff dashboard."""
from __future__ import annotations

import html
import inspect
import logging
import os
import time
from collections.abc import Iterator
from urllib.parse import urlencode

import gradio as gr
import uvicorn
from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from src.agent import Nova
from src import storage

logger = logging.getLogger("novaplay")
_nova: Nova | None = None

STATUSES = ["Todos", *storage.STATUSES]
CATEGORIES = ["Todos", "devolucion", "clave", "garantia", "envio", "otro"]
PRIORITIES = ["Todas", *storage.PRIORITIES]
EXAMPLES = [
    "¿Cuánto tarda un envío a Canarias y cuánto cuesta?",
    "Compré la clave NP-1002 hace 4 días y no la he canjeado, quiero que me devuelvan el dinero",
    "La clave de mi pedido NP-1003 no funciona, ¿qué hago?",
    "Mi teclado del pedido NP-1004 no ha llegado todavía, ¿qué pasa?",
    "Los auriculares del pedido NP-1005 dejaron de funcionar, ¿tienen garantía?",
    "Mi pedido NP-1006 aparece como entregado, pero no lo he recibido",
]

CSS = """
:root { color-scheme: dark; }
body, .gradio-container {
    background: #0b0910 !important;
    color: #9560f0 !important;
}
.gradio-container {
    width: 100% !important; max-width: none !important; margin: 0 !important;
    box-sizing: border-box;
}
.main {
    width: 100% !important; max-width: none !important;
    padding: 16px clamp(12px, 3vw, 48px) !important;
    box-sizing: border-box;
}
.wrap { width: 100% !important; max-width: none !important; }
.gradio-container :is(h1, h2, h3, h4, p, span, label, small, strong) {
    color: #9560f0 !important;
}
.gradio-container p { color: #d0c8dc !important; }
.main, .wrap { background: transparent !important; }
#nova-hero {
    padding: 28px 34px; margin: 18px 0 22px; border-radius: 22px;
    background: radial-gradient(ellipse at 85% 0%, #482b73 0%, transparent 42%),
                linear-gradient(125deg, #17121f 0%, #211731 58%, #13111a 100%);
    border: 1px solid #39294c; box-shadow: 0 16px 45px #05040888;
}
#nova-hero h1 { font-size: 2rem; margin: 0 0 7px; color: #fff; }
#nova-hero p { color: #c8bfd7 !important; margin: 0; }
.block, .panel, .form, .contain {
    background: #14111b !important;
    border-color: #30283a !important;
}
button.primary, .gmail-button {
    background: linear-gradient(110deg, #7c3aed, #9333ea) !important;
    border: 1px solid #9a65ef !important;
    color: white !important;
}
button.primary:hover, .gmail-button:hover { filter: brightness(1.13); }
button.example {
    background: #211a2d !important; color: #eee5fa !important;
    border: 1px solid #3a2e4a !important;
}
button.example:hover { background: #30223f !important; }
.gradio-container label.float {
    background: #2a2037 !important; color: #e4d4ff !important;
    border: 1px solid #463452 !important;
}
.gradio-container label[data-testid$="-radio-label"] {
    background: #211a2d !important; color: #eee5fa !important;
    border: 1px solid #3a2e4a !important;
}
.gradio-container label[data-testid$="-radio-label"] span { color: #eee5fa !important; }
.gradio-container input[type="radio"] { accent-color: #a879ff !important; }
.gradio-container [data-testid="block-info"] {
    background: transparent !important; color: #c9b4e8 !important;
}
button.submit-button, .gradio-container button.secondary {
    background: #292232 !important; color: #f0eafa !important;
    border: 1px solid #443751 !important;
}
input, textarea, select {
    background: #100d16 !important; color: #9560f0 !important;
    border-color: #393044 !important;
}
.draft-card {
    background: #15111d; border: 1px solid #332841;
    border-radius: 16px; padding: 20px; margin: 12px 0;
}
.ai-review-card {
    background: #15111d; border: 1px solid #332841;
    border-radius: 16px; padding: 18px; margin: 12px 0;
}
.ai-response {
    white-space: pre-wrap; line-height: 1.55; margin-top: 12px;
    color: #e7e1ef;
}
.draft-meta { display:flex; justify-content:space-between; align-items:center; gap:12px; }
.review-badge { color:#e4d4ff; background:#392653; padding:5px 10px;
    border-radius:20px; font-size:.82rem; }
.draft-card h3 { margin:14px 0 6px; color:#f6efff; }
.draft-recipient, .empty-state, .muted { color:#aaa0b9 !important; }
.draft-body { white-space:pre-wrap; line-height:1.55; padding:14px; margin:12px 0;
    border-radius:10px; background:#100d16; color:#e7e1ef; }
.gmail-button { display:inline-block; text-decoration:none; font-weight:650;
    padding:10px 16px; border-radius:10px; }
.draft-warning { color:#f0b970; font-weight:600; }
.kpi-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; }
.kpi-card { background:#15111d; border:1px solid #332841; border-radius:15px; padding:17px; }
.kpi-label { color:#a99fb6; font-size:.85rem; }
.kpi-value { color:#f4edff; font-size:1.65rem; font-weight:700; margin-top:7px; }
#incidents-table {
    width: 100% !important; max-width: 1400px !important;
    margin-left: auto !important; margin-right: auto !important;
}
a { color:#c7a6ff !important; }
"""

THEME = gr.themes.Soft(
    primary_hue="violet",
    secondary_hue="purple",
    neutral_hue="slate",
)


def _get_nova() -> Nova:
    global _nova
    if _nova is None:
        _nova = Nova()
    return _nova


def chat(
    mensaje: str, historial: list[dict] | None, request: gr.Request
) -> str:
    started = time.perf_counter()
    succeeded = False
    try:
        response = _get_nova().responder(
            historial or [], mensaje, session_id=request.session_hash
        )
        succeeded = True
        session_id = request.session_hash
        if session_id:
            try:
                storage.record_chat_response(response, session_id)
            except Exception:
                logger.exception("Could not persist Nova's response for staff review")
        else:
            logger.warning("Chat request has no session ID; response cannot be rated")
        return response
    except KeyError as error:
        logger.exception("Nova is missing a required environment setting")
        return f"Falta configurar {error}. Revisa la configuración local."
    except Exception:
        logger.exception("Nova chat turn failed")
        return "No pude completar la consulta ahora. Inténtalo de nuevo o contacta con el equipo."
    finally:
        try:
            storage.record_chat_metric(
                (time.perf_counter() - started) * 1000,
                succeeded,
            )
        except Exception:
            logger.exception("Could not persist chat metrics")


def chat_con_indicador(
    mensaje: str,
    historial: list[dict] | None,
    request: gr.Request,
) -> Iterator[str]:
    yield "···"
    yield chat(mensaje, historial, request)


def enviar_valoracion(
    rating: str,
    request: gr.Request,
) -> str:
    if rating not in {"Útil", "No útil"}:
        raise gr.Error("Selecciona una valoración antes de enviarla.")
    session_id = request.session_hash
    if not session_id:
        return "No pude identificar la sesión. Envía otra consulta y vuelve a valorar."
    if storage.record_chat_feedback(session_id, rating):
        return "Gracias, tu valoración se ha guardado."
    return "Envía primero una consulta para poder valorar la respuesta."


def cargar_incidencias(
    estado: str = "Todos",
    categoria: str = "Todos",
    prioridad: str = "Todas",
    busqueda: str = "",
    desde: str | None = None,
    hasta: str | None = None,
) -> list[list[str]]:
    rows = storage.list_incidents(estado, categoria, prioridad, busqueda, desde, hasta)
    return [
        [
            row["id"],
            row["created_at"],
            row["order_id"],
            row["email"],
            row["category"],
            row["summary"],
            row["priority"],
            row["status"],
            row["assigned_to"],
        ]
        for row in rows
    ]


def cargar_borradores() -> str:
    drafts = storage.list_review_drafts()
    if not drafts:
        return '<p class="empty-state">No hay borradores pendientes.</p>'

    cards = []
    for draft in drafts:
        safe_id = html.escape(draft["id"])
        subject = html.escape(draft["subject"])
        email = draft["email"].strip()
        body = html.escape(draft["body"])
        if email:
            query = urlencode(
                {
                    "view": "cm",
                    "fs": "1",
                    "to": email,
                    "su": draft["subject"],
                    "body": draft["body"],
                }
            )
            action = (
                '<a class="gmail-button" target="_blank" rel="noopener noreferrer" '
                f'href="https://mail.google.com/mail/?{html.escape(query, quote=True)}">'
                "Revisar y abrir en Gmail</a>"
            )
            recipient = f'<p class="draft-recipient">Para: {html.escape(email)}</p>'
        else:
            action = (
                '<p class="draft-warning">Falta el correo del cliente; solicita el dato '
                "antes de responder.</p>"
            )
            recipient = '<p class="draft-recipient">Destinatario pendiente</p>'

        cards.append(
            '<article class="draft-card">'
            f'<div class="draft-meta"><strong>{safe_id}</strong>'
            f'<span class="review-badge">{html.escape(draft["status"])}</span></div>'
            f"<h3>{subject}</h3>{recipient}"
            f'<div class="draft-body">{body}</div>{action}</article>'
        )
    return "\n".join(cards)


def cargar_respuestas_chat() -> str:
    responses = storage.list_chat_responses()
    if not responses:
        return '<p class="empty-state">Todavía no hay respuestas de Nova.</p>'

    cards = []
    for item in responses:
        rating = item["rating"] or "Sin valorar"
        cards.append(
            '<article class="ai-review-card">'
            '<div class="draft-meta">'
            f'<span class="draft-recipient">{html.escape(item["created_at"])}</span>'
            f'<span class="review-badge">{html.escape(rating)}</span>'
            "</div>"
            f'<div class="ai-response">{html.escape(item["response"])}</div>'
            "</article>"
        )
    return "\n".join(cards)


def dashboard_html() -> str:
    metrics = storage.dashboard_metrics()
    ratings = metrics["positive_feedback"] + metrics["negative_feedback"]
    satisfaction = (
        f'{round(metrics["positive_feedback"] / ratings * 100)}%'
        if ratings
        else "—"
    )
    cards = [
        ("Casos registrados", metrics["total_incidents"]),
        ("Pendientes", metrics["pending_incidents"]),
        ("Cerrados", metrics["closed_incidents"]),
        ("Turnos de chat", metrics["chat_turns"]),
        ("Tiempo medio", f'{metrics["average_latency_ms"]} ms'),
        ("Errores de chat", metrics["chat_errors"]),
        ("Valoración positiva", satisfaction),
    ]
    return '<div class="kpi-grid">' + "".join(
        '<article class="kpi-card">'
        f'<div class="kpi-label">{html.escape(str(label))}</div>'
        f'<div class="kpi-value">{html.escape(str(value))}</div></article>'
        for label, value in cards
    ) + "</div>"


def actualizar_panel(
    estado: str,
    categoria: str,
    prioridad: str,
    busqueda: str,
    desde: str | None,
    hasta: str | None,
):
    rows = cargar_incidencias(estado, categoria, prioridad, busqueda, desde, hasta)
    incident_ids = [row[0] for row in rows]
    return (
        dashboard_html(),
        rows,
        cargar_borradores(),
        gr.Dropdown(choices=incident_ids, value=incident_ids[0] if incident_ids else None),
        cargar_respuestas_chat(),
    )


def cambiar_estado(
    incident_id: str,
    status: str,
    request: gr.Request,
) -> str:
    if not request.username:
        raise gr.Error("Inicia sesión con una cuenta del equipo.")
    if not incident_id:
        raise gr.Error("Selecciona una incidencia.")
    storage.update_incident_status(incident_id, status, request.username)
    return f"{incident_id}: estado actualizado a {status}."


def _customer_interface() -> gr.Blocks:
    with gr.Blocks(
        title="NovaPlay · Atención al cliente",
        fill_width=True,
    ) as interface:
        gr.HTML(
            '<header id="nova-hero"><h1>NovaPlay <span>· Atención al cliente</span></h1>'
            "<p>Respuestas claras, políticas verificadas y seguimiento humano cuando lo necesites.</p>"
            '<p class="muted"><a href="/equipo/">Acceso para el equipo</a></p></header>'
        )
        gr.Markdown(
            "Nova puede consultar políticas y pedidos. Para proteger tus datos, "
            "te pedirá el correo usado en la compra al verificar un pedido. Se guardan "
            "sus respuestas y valoraciones para revisión del equipo, no tu mensaje."
        )
        chat_args = {
            "fn": chat_con_indicador,
            "examples": EXAMPLES,
            "title": "Asistente Nova",
            "description": "Atención en español y otros idiomas · Siempre con revisión humana para incidencias",
            "api_visibility": "private",
            "show_progress": "hidden",
        }
        if "type" in inspect.signature(gr.ChatInterface).parameters:
            chat_args["type"] = "messages"
        gr.ChatInterface(**chat_args)
        gr.Markdown("### ¿Te sirvió la última respuesta?")
        with gr.Row():
            useful_rating = gr.State("Útil")
            not_useful_rating = gr.State("No útil")
            useful_button = gr.Button("👍 Útil", variant="secondary")
            not_useful_button = gr.Button("👎 No útil", variant="secondary")
        rating_result = gr.Markdown()
        useful_button.click(
            enviar_valoracion,
            inputs=[useful_rating],
            outputs=[rating_result],
        )
        not_useful_button.click(
            enviar_valoracion,
            inputs=[not_useful_rating],
            outputs=[rating_result],
        )
    return interface


def _staff_interface() -> gr.Blocks:
    with gr.Blocks(title="NovaPlay · Operaciones", fill_width=True) as interface:
        gr.HTML(
            '<header id="nova-hero"><h1>NovaPlay <span>· Centro de operaciones</span></h1>'
            "<p>Revisión segura de casos, borradores y calidad de atención.</p>"
            '<p><a href="/">Volver al chat</a></p></header>'
        )
        gr.HTML(
            value='<p class="empty-state">Inicia sesión y actualiza el panel para cargar datos.</p>',
            label="Indicadores",
        )
        with gr.Accordion("Buscar y filtrar incidencias", open=True):
            with gr.Row():
                status_filter = gr.Dropdown(
                    choices=STATUSES, value="Todos", label="Estado"
                )
                category_filter = gr.Dropdown(
                    choices=CATEGORIES, value="Todos", label="Tipo"
                )
                priority_filter = gr.Dropdown(
                    choices=PRIORITIES, value="Todas", label="Prioridad"
                )
            search = gr.Textbox(
                label="Búsqueda",
                placeholder="ID, pedido, correo o resumen",
            )
            with gr.Row():
                date_from = gr.DateTime(
                    include_time=False,
                    type="string",
                    label="Desde",
                )
                date_to = gr.DateTime(
                    include_time=False,
                    type="string",
                    label="Hasta",
                )
        columns = [
            "ID",
            "Creada",
            "Pedido",
            "Correo",
            "Tipo",
            "Resumen",
            "Prioridad",
            "Estado",
            "Responsable",
        ]
        table = gr.Dataframe(
            value=[],
            headers=columns,
            interactive=False,
            label="Incidencias",
            wrap=True,
            elem_id="incidents-table",
            min_width=1400,
            column_widths=[80, 150, 100, 220, 100, 330, 100, 140, 170],
        )
        with gr.Row():
            refresh = gr.Button("Actualizar panel", variant="secondary")
            incident = gr.Dropdown(
                choices=[],
                value=None,
                label="Caso seleccionado",
            )
            status_update = gr.Dropdown(
                choices=storage.STATUSES,
                value="En revisión",
                label="Nuevo estado",
            )
            update_button = gr.Button("Guardar estado", variant="primary")
        update_result = gr.Markdown()
        refresh_outputs = [
            gr.HTML(),
            table,
            gr.HTML(),
            incident,
            gr.HTML(),
        ]
        filters = [
            status_filter,
            category_filter,
            priority_filter,
            search,
            date_from,
            date_to,
        ]
        refresh.click(actualizar_panel, inputs=filters, outputs=refresh_outputs)
        update_button.click(
            cambiar_estado,
            inputs=[incident, status_update],
            outputs=[update_result],
        ).then(actualizar_panel, inputs=filters, outputs=refresh_outputs)

        gr.Markdown("### Borradores para revisión")
        gr.Markdown(
            "Gmail se abre con el mensaje preparado. Revisa destinatario y texto "
            "antes de enviar; NovaPlay no envía correos automáticamente."
        )
        gr.HTML(
            value='<p class="empty-state">Los borradores aparecen al actualizar el panel.</p>',
            label="Borradores",
        )
        gr.Markdown("### Respuestas de Nova y valoraciones")
        gr.Markdown(
            "Se guardan solo las respuestas de Nova y su valoración, sin el mensaje "
            "del cliente. Se muestran las 100 más recientes para revisión y mejora manual."
        )
        gr.HTML(
            value='<p class="empty-state">Actualiza el panel para cargar las respuestas.</p>',
            label="Respuestas de Nova",
        )
    return interface


def _unconfigured_staff_interface(message: str) -> gr.Blocks:
    with gr.Blocks(
        title="NovaPlay · Configuración del equipo",
        fill_width=True,
    ) as interface:
        gr.HTML(
            '<header id="nova-hero"><h1>Panel del equipo protegido</h1>'
            "<p>Configura credenciales locales para habilitar el acceso de empleados.</p>"
            f"<p>{html.escape(message)}</p>"
            '<p>Define STAFF_USERNAME y STAFF_PASSWORD (mínimo 12 caracteres) '
            "en el archivo .env y reinicia la aplicación.</p>"
            '<p><a href="/">Volver al chat</a></p></header>'
        )
    return interface


def create_application(
    staff_credentials: tuple[str, str] | None = None,
) -> FastAPI:
    if staff_credentials is None:
        username = os.getenv("STAFF_USERNAME", "").strip()
        password = os.getenv("STAFF_PASSWORD", "")
        if username and len(password) >= 12:
            staff_credentials = (username, password)

    if (
        staff_credentials
        and staff_credentials[0].strip()
        and len(staff_credentials[1]) >= 12
    ):
        staff_interface = _staff_interface()
        auth = staff_credentials
    else:
        staff_interface = _unconfigured_staff_interface(
            "El panel está bloqueado hasta que se configuren credenciales seguras."
        )
        auth = None

    application = FastAPI(title="NovaPlay")

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/equipo", include_in_schema=False)
    def staff_root_redirect() -> RedirectResponse:
        return RedirectResponse(url="/equipo/", status_code=307)

    application = gr.mount_gradio_app(
        application,
        staff_interface,
        path="/equipo",
        auth=auth,
        auth_message="Acceso exclusivo para personal autorizado.",
        theme=THEME,
        css=CSS,
        footer_links=[],
    )
    application = gr.mount_gradio_app(
        application,
        _customer_interface(),
        path="/",
        theme=THEME,
        css=CSS,
        footer_links=[],
    )
    return application


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    storage.init_db()
    uvicorn.run(
        create_application(),
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "7860")),
    )
