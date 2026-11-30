from django.test import TestCase, override_settings
from unittest.mock import patch

from core.models import Applicant, Application, Notification, Office, Stage
from core.services import MeTicketGateway, get_gateway, send_notification


class MeTicketGatewayTests(TestCase):
    def setUp(self):
        self.office = Office.objects.create(code="MGC", name="Mangochi", district="Mangochi")
        self.stage = Stage.objects.create(
            key="received", order=10, name="Received",
            applicant_text_en="Received.", applicant_text_ny="Lalandiridwa.",
        )
        self.applicant = Applicant.objects.create(
            national_id="1234567890123", first_name="Chisomo",
            surname="Banda", phone="+265991234567",
        )
        self.application = Application.objects.create(
            tracking_code="MW-MGC-2026-00001", applicant=self.applicant,
            office=self.office, current_stage=self.stage,
        )
        self.notification = Notification.objects.create(
            application=self.application, channel="sms", to=self.applicant.phone,
            template_key="received", body="Hi", status="queued",
        )

    @override_settings(PASTNS_SMS_GATEWAY="meticket", METICKET_API_KEY="key", METICKET_SENDER_ID="sender")
    def test_get_gateway_returns_meticket_gateway(self):
        from core.services import MeTicketGateway

        self.assertIsInstance(get_gateway(), MeTicketGateway)

    @override_settings(METICKET_API_KEY="", METICKET_SENDER_ID="sender")
    def test_missing_credentials_returns_failed(self):
        result = MeTicketGateway().send(self.notification)
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error, "MeTicket credentials or sender ID are not configured.")

    @override_settings(
        METICKET_API_KEY="secret", METICKET_SENDER_ID="PASTNS",
        METICKET_BASE_URL="https://smpp.meticketmw.com", METICKET_CARRIER="",
    )
    def test_valid_response_sends_payload_and_returns_sent(self):
        from unittest.mock import patch

        with patch("core.services.requests.post") as mock_post:
            mock_post.return_value.raise_for_status.return_value = None
            mock_post.return_value.json.return_value = {
                "SMSMessageData": {"Recipients": [{"statusCode": 101, "messageId": "b675ffdc-1234"}]}
            }
            result = MeTicketGateway().send(self.notification)

        self.assertEqual(result.status, "sent")
        self.assertEqual(result.provider_ref, "b675ffdc-1234")
        self.assertEqual(
            mock_post.call_args.args[0],
            "https://smpp.meticketmw.com/api/messaging/send",
        )
        self.assertEqual(
            mock_post.call_args.kwargs["headers"]["Authorization"],
            "ApiKey secret",
        )
        self.assertEqual(
            mock_post.call_args.kwargs["json"],
            {"to": self.applicant.phone, "from": "PASTNS", "message": "Hi"},
        )
        self.assertEqual(mock_post.call_args.kwargs["timeout"], 12)

    @override_settings(
        PASTNS_SMS_GATEWAY="meticket", METICKET_API_KEY="secret",
        METICKET_SENDER_ID="PASTNS", METICKET_BASE_URL="https://smpp.meticketmw.com",
    )
    def test_http_error_triggers_exponential_backoff(self):
        import requests

        with patch("core.services.requests.post", side_effect=requests.exceptions.HTTPError("429 Throttled")):
            send_notification(self.notification)

        self.notification.refresh_from_db()
        self.assertEqual(self.notification.status, "failed")
        self.assertEqual(self.notification.retry_count, 1)
        self.assertIsNotNone(self.notification.next_retry_at)

    @override_settings(SMS_CALLBACK_TOKEN="callback-secret")
    def test_meticket_dlr_delivered(self):
        Notification.objects.filter(pk=self.notification.pk).update(provider_ref="meticket-ref-1")
        response = self.client.post(
            "/api/sms/delivery/",
            {"provider_ref": "meticket-ref-1", "stat": "DELIVRD"},
            content_type="application/json",
            HTTP_X_CALLBACK_TOKEN="callback-secret",
        )
        self.assertEqual(response.status_code, 200)
        self.notification.refresh_from_db()
        self.assertEqual(self.notification.status, "delivered")

    @override_settings(SMS_CALLBACK_TOKEN="callback-secret")
    def test_meticket_dlr_failed(self):
        Notification.objects.filter(pk=self.notification.pk).update(provider_ref="meticket-ref-1")
        response = self.client.post(
            "/api/sms/delivery/",
            {"provider_ref": "meticket-ref-1", "stat": "UNDELIV"},
            content_type="application/json",
            HTTP_X_CALLBACK_TOKEN="callback-secret",
        )
        self.assertEqual(response.status_code, 200)
        self.notification.refresh_from_db()
        self.assertEqual(self.notification.status, "failed")
