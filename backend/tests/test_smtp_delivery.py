import unittest
from email.message import EmailMessage
from unittest.mock import patch

from app.services import identity_service


class SmtpDeliveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous = {
            "host": identity_service.settings.smtp_host,
            "port": identity_service.settings.smtp_port,
            "tls": identity_service.settings.smtp_use_tls,
            "ssl": identity_service.settings.smtp_use_ssl,
            "username": identity_service.settings.smtp_username,
            "password": identity_service.settings.smtp_password,
        }
        identity_service.settings.smtp_host = "smtp.example.test"
        identity_service.settings.smtp_port = 465
        identity_service.settings.smtp_use_tls = True
        identity_service.settings.smtp_use_ssl = True
        identity_service.settings.smtp_username = "mailer"
        identity_service.settings.smtp_password = "secret"

    def tearDown(self) -> None:
        identity_service.settings.smtp_host = self.previous["host"]
        identity_service.settings.smtp_port = self.previous["port"]
        identity_service.settings.smtp_use_tls = self.previous["tls"]
        identity_service.settings.smtp_use_ssl = self.previous["ssl"]
        identity_service.settings.smtp_username = self.previous["username"]
        identity_service.settings.smtp_password = self.previous["password"]

    def test_implicit_tls_uses_smtp_ssl_without_starttls(self) -> None:
        with patch("app.services.identity_service.smtplib.SMTP_SSL") as smtp_ssl:
            client = smtp_ssl.return_value.__enter__.return_value
            identity_service._send_smtp_message(EmailMessage())
        smtp_ssl.assert_called_once_with("smtp.example.test", 465, timeout=10)
        client.starttls.assert_not_called()
        client.login.assert_called_once_with("mailer", "secret")
        client.send_message.assert_called_once()
