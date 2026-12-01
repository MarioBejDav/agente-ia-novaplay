import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app
import gradio as gr
from src import storage
from src.tools import (
    buscar_politicas,
    consultar_incidencia,
    redactar_borrador,
    registrar_incidencia,
)


class HumanReviewWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        self.database = root / "novaplay.sqlite3"
        self.legacy_csv = root / "incidencias.csv"
        self.legacy_drafts = root / "borradores"
        self.patches = [
            patch("src.storage.DB_PATH", self.database),
            patch("src.storage.LEGACY_CSV", self.legacy_csv),
            patch("src.storage.LEGACY_DRAFTS", self.legacy_drafts),
        ]
        for patcher in self.patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.temporary_directory.cleanup)

    def test_policy_search_result_hides_document_source(self):
        with patch(
            "src.tools.buscar",
            return_value=[
                {
                    "fuente": "devoluciones.md",
                    "titulo": "Devoluciones > Plazos",
                    "texto": "El plazo es de 14 días.",
                }
            ],
        ):
            result = buscar_politicas.invoke({"consulta": "plazo de devolución"})

        self.assertEqual(result, "El plazo es de 14 días.")
        self.assertNotIn("devoluciones.md", result)
        self.assertNotIn("Plazos", result)

    def _create_incident(self, email="cliente@example.com", summary="Solicita revisión"):
        return registrar_incidencia.invoke(
            {
                "pedido": "NP-1002",
                "email": email,
                "tipo": "devolucion",
                "resumen": summary,
            }
        )

    def test_incident_requires_a_valid_email_and_draft_uses_it(self):
        invalid = self._create_incident(email="no-es-un-correo")
        self.assertIn("Correo no válido", invalid)
        self.assertFalse(self.database.exists())

        result = self._create_incident()
        self.assertIn("INC-0001", result)
        incident = storage.get_incident("INC-0001")
        self.assertEqual(incident["email"], "cliente@example.com")
        self.assertEqual(incident["status"], "Pendiente")

        draft_result = redactar_borrador.invoke(
            {
                "id_incidencia": "INC-0001",
                "asunto": "Revisión de tu solicitud",
                "cuerpo": "Hola, revisaremos tu caso.",
            }
        )
        self.assertIn("pendiente de revisión humana", draft_result)
        draft = storage.list_review_drafts()[0]
        self.assertEqual(draft["email"], "cliente@example.com")
        self.assertEqual(draft["subject"], "Revisión de tu solicitud")

    def test_legacy_csv_and_drafts_migrate_once_without_losing_data(self):
        self.legacy_csv.write_text(
            "id,fecha,pedido,tipo,resumen,prioridad,requiere_revision_humana,estado,email\n"
            "INC-0004,2026-11-30,NP-1001,envio,Retraso,normal,sí,pendiente de revisión,ana@example.com\n",
            encoding="utf-8",
        )
        self.legacy_drafts.mkdir()
        (self.legacy_drafts / "INC-0004.md").write_text(
            "# BORRADOR (pendiente de revisión humana)\n\n"
            "**Incidencia:** INC-0004\n"
            "**Para:** ana@example.com\n"
            "**Asunto:** Seguimiento del envío\n\n"
            "Hola, estamos revisando el envío.\n",
            encoding="utf-8",
        )

        storage.init_db()
        storage.init_db()

        incident = storage.get_incident("INC-0004")
        draft = storage.list_review_drafts()[0]
        self.assertEqual(incident["email"], "ana@example.com")
        self.assertEqual(incident["status"], "Pendiente")
        self.assertEqual(draft["subject"], "Seguimiento del envío")
        self.assertIn("revisando el envío", draft["body"])
        self.assertEqual(len(storage.list_incidents()), 1)

    def test_dashboard_filters_and_status_updates(self):
        self._create_incident(summary="El paquete llegó dañado")
        self.assertEqual(len(storage.list_incidents(status="Pendiente")), 1)
        self.assertEqual(
            len(storage.list_incidents(search="llegó dañado")),
            1,
        )
        self.assertEqual(
            len(storage.list_incidents(date_from=date.today().isoformat())),
            1,
        )
        self.assertEqual(
            len(
                storage.list_incidents(
                    date_to=(date.today() - timedelta(days=1)).isoformat()
                )
            ),
            0,
        )

        storage.update_incident_status("INC-0001", "En revisión", "equipo")

        incident = storage.list_incidents(status="En revisión")[0]
        self.assertEqual(incident["assigned_to"], "equipo")
        self.assertEqual(storage.dashboard_metrics()["pending_incidents"], 1)

    def test_customer_can_check_incident_only_with_matching_email(self):
        self._create_incident()
        authorized = consultar_incidencia.invoke(
            {
                "id_incidencia": "INC-0001",
                "email": "cliente@example.com",
            }
        )
        unauthorized = consultar_incidencia.invoke(
            {
                "id_incidencia": "INC-0001",
                "email": "otra-persona@example.com",
            }
        )

        self.assertIn("Estado: Pendiente", authorized)
        self.assertIn("No se pudo verificar", unauthorized)
        self.assertNotIn("INC-0001", unauthorized)

    def test_customer_cannot_verify_legacy_incident_with_an_empty_email(self):
        self.legacy_csv.write_text(
            "id,fecha,pedido,tipo,resumen,prioridad,requiere_revision_humana,estado\n"
            "INC-0001,2026-11-30,NP-1001,envio,Retraso,normal,sí,pendiente de revisión\n",
            encoding="utf-8",
        )

        response = consultar_incidencia.invoke(
            {"id_incidencia": "INC-0001", "email": ""}
        )

        self.assertIn("No se pudo verificar", response)
        self.assertNotIn("Pendiente", response)

    def test_dashboard_tracks_chat_quality_without_storing_chat_text(self):
        storage.record_chat_metric(250.0, True)
        storage.record_chat_metric(800.0, False)
        storage.record_feedback("Útil")

        metrics = storage.dashboard_metrics()

        self.assertEqual(metrics["chat_turns"], 2)
        self.assertEqual(metrics["chat_errors"], 1)
        self.assertEqual(metrics["average_latency_ms"], 525)
        self.assertEqual(metrics["positive_feedback"], 1)

    def test_chat_response_can_be_rated_and_reviewed_without_storing_prompt(self):
        response = "La respuesta generada por Nova."
        storage.record_chat_response(response, "sesion-de-prueba")

        self.assertTrue(
            storage.record_chat_feedback(
                "sesion-de-prueba",
                "No útil",
            )
        )
        self.assertTrue(
            storage.record_chat_feedback(
                "sesion-de-prueba",
                "Útil",
            )
        )
        self.assertFalse(
            storage.record_chat_feedback(
                "otra-sesion",
                "Útil",
            )
        )

        entries = storage.list_chat_responses()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["response"], response)
        self.assertEqual(entries[0]["rating"], "Útil")
        metrics = storage.dashboard_metrics()
        self.assertEqual(metrics["positive_feedback"], 1)
        self.assertEqual(metrics["negative_feedback"], 0)

    def test_customer_rating_targets_latest_assistant_response(self):
        response = "Respuesta de Nova."
        storage.record_chat_response(response, "sesion-de-prueba")

        result = app.enviar_valoracion(
            "Útil",
            gr.Request(session_hash="sesion-de-prueba"),
        )

        self.assertIn("se ha guardado", result)
        self.assertEqual(storage.list_chat_responses()[0]["rating"], "Útil")

    def test_chat_persists_only_the_generated_response(self):
        response = "Respuesta generada."
        nova = SimpleNamespace(responder=Mock(return_value=response))

        with patch("app._get_nova", return_value=nova):
            result = app.chat(
                "Mensaje privado del cliente.",
                [],
                SimpleNamespace(session_hash="sesion-de-prueba"),
            )

        self.assertEqual(result, response)
        entries = storage.list_chat_responses()
        self.assertEqual([entry["response"] for entry in entries], [response])
        self.assertNotIn("Mensaje privado del cliente.", str(entries))

    def test_staff_response_review_escapes_generated_html(self):
        storage.record_chat_response(
            "<script>alert('no')</script>",
            "sesion-de-prueba",
        )
        storage.record_chat_feedback(
            "sesion-de-prueba",
            "Útil",
        )

        panel = app.cargar_respuestas_chat()

        self.assertIn("&lt;script&gt;", panel)
        self.assertIn("Útil", panel)
        self.assertNotIn("<script>", panel)

    def test_staff_status_change_requires_an_authenticated_user(self):
        self._create_incident()

        with self.assertRaises(gr.Error):
            app.cambiar_estado(
                "INC-0001",
                "Cerrado",
                SimpleNamespace(username=None),
            )
        response = app.cambiar_estado(
            "INC-0001",
            "En revisión",
            SimpleNamespace(username="equipo"),
        )

        self.assertIn("estado actualizado", response)
        self.assertEqual(storage.get_incident("INC-0001")["assigned_to"], "equipo")

    def test_review_panel_creates_safe_prefilled_gmail_link(self):
        self._create_incident()
        redactar_borrador.invoke(
            {
                "id_incidencia": "INC-0001",
                "asunto": "Revisión & respuesta",
                "cuerpo": "<script>alert('no')</script>",
            }
        )

        panel = app.cargar_borradores()

        self.assertIn("cliente@example.com", panel)
        self.assertIn("Revisar y abrir en Gmail", panel)
        self.assertIn("https://mail.google.com/mail/", panel)
        self.assertIn("Revisión &amp; respuesta", panel)
        self.assertIn("&lt;script&gt;", panel)
        self.assertNotIn("<script>", panel)


if __name__ == "__main__":
    unittest.main()
