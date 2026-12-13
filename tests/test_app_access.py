import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
from src import storage


class ApplicationAccessTests(unittest.TestCase):
    def test_chat_streams_typing_indicator_before_response(self):
        request = object()
        with patch("app.chat", return_value="Respuesta") as respond:
            stream = app.chat_con_indicador("Hola", [], request)

            self.assertEqual(next(stream), "···")
            respond.assert_not_called()
            self.assertEqual(next(stream), "Respuesta")

        respond.assert_called_once_with("Hola", [], request)

    def test_customer_chat_is_public_and_staff_panel_requires_login(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            with (
                patch("src.storage.DB_PATH", root / "novaplay.sqlite3"),
                patch("src.storage.LEGACY_CSV", root / "incidencias.csv"),
                patch("src.storage.LEGACY_DRAFTS", root / "borradores"),
            ):
                storage.create_incident(
                    "NP-1001",
                    "private-customer@example.com",
                    "envio",
                    "Pedido de prueba",
                    "Normal",
                    True,
                )
                application = app.create_application(
                    ("staff", "local-test-password-123")
                )
                with TestClient(application) as client:
                    self.assertEqual(client.get("/health").status_code, 200)
                    self.assertEqual(client.get("/").status_code, 200)
                    redirect = client.get("/equipo", follow_redirects=False)
                    self.assertEqual(redirect.status_code, 307)
                    self.assertEqual(redirect.headers["location"], "/equipo/")
                    staff_page = client.get("/equipo/")
                    self.assertEqual(staff_page.status_code, 200)
                    self.assertNotIn(
                        "private-customer@example.com", staff_page.text
                    )
                    self.assertEqual(client.get("/equipo/config").status_code, 401)
                    login_response = client.post(
                        "/equipo/login",
                        data={
                            "username": "staff",
                            "password": "local-test-password-123",
                        },
                    )
                    self.assertEqual(login_response.status_code, 200)
                    self.assertTrue(login_response.json()["success"])
                    staff_config = client.get("/equipo/config")
                    self.assertEqual(staff_config.status_code, 200)
                    self.assertIn("Respuestas de Nova", staff_config.text)
                    staff_response = client.get(
                        "/equipo/",
                    )

        self.assertEqual(staff_response.status_code, 200)

    def test_staff_panel_displays_no_case_data_until_credentials_are_configured(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            database = Path(temporary_directory) / "novaplay.sqlite3"
            with patch("src.storage.DB_PATH", database):
                application = app.create_application()
                with TestClient(application) as client:
                    response = client.get("/equipo/")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("private-customer@example.com", response.text)


if __name__ == "__main__":
    unittest.main()
