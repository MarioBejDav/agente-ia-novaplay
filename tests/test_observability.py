import json
import unittest
from types import SimpleNamespace

from langfuse.types import OtelSpanIdentifier

from src.observability import _mask_otel_spans, redact_sensitive_text
from src.tools import consultar_pedido


class SensitiveDataRedactionTests(unittest.TestCase):
    def test_redacts_contact_and_payment_data(self):
        message = "Escríbeme a ana@example.com o al +34 612 345 678; tarjeta 4111 1111 1111 1111"

        redacted = redact_sensitive_text(message)

        self.assertNotIn("ana@example.com", redacted)
        self.assertNotIn("612 345 678", redacted)
        self.assertNotIn("4111 1111 1111 1111", redacted)
        self.assertIn("[EMAIL REDACTADO]", redacted)
        self.assertIn("[TELÉFONO REDACTADO]", redacted)
        self.assertIn("[TARJETA REDACTADA]", redacted)

    def test_preserves_order_ids_and_non_sensitive_text(self):
        message = "Consulta el pedido NP-1002 y el envío a Canarias."

        self.assertEqual(redact_sensitive_text(message), message)

    def test_masks_sensitive_values_in_exported_spans(self):
        identifier = OtelSpanIdentifier(trace_id="1" * 32, span_id="2" * 16)
        span = SimpleNamespace(
            attributes={
                "input": "ana@example.com +34 612 345 678 4111 1111 1111 1111",
                "model": "gpt-4o-mini",
            }
        )

        result = _mask_otel_spans(params=SimpleNamespace(spans={identifier: span}))
        masked = result.span_patches[identifier].set_attributes

        self.assertNotIn("ana@example.com", masked["input"])
        self.assertNotIn("612 345 678", masked["input"])
        self.assertNotIn("4111 1111 1111 1111", masked["input"])
        self.assertNotIn("model", masked)

    def test_order_lookup_omits_customer_identity(self):
        order = json.loads(
            consultar_pedido.invoke(
                {
                    "id_pedido": "NP-1002",
                    "email": "carlos.mendez@example.com",
                }
            )
        )

        self.assertNotIn("cliente", order)
        self.assertNotIn("email", order)
        self.assertEqual(order["id_pedido"], "NP-1002")

    def test_order_lookup_rejects_an_unmatched_email_without_leaking_order_data(self):
        response = consultar_pedido.invoke(
            {"id_pedido": "NP-1002", "email": "attacker@example.com"}
        )

        self.assertIn("No se pudo verificar", response)
        self.assertNotIn("NP-1002", response)
        self.assertNotIn("24.99", response)


if __name__ == "__main__":
    unittest.main()
