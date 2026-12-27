"""Unit tests for the email helper module"""

from email import message_from_bytes
from email.message import Message
from io import BytesIO
from unittest.mock import patch

import pytest

from gutenberg2kindle import config, email


def test_create_base_email() -> None:
    """Unit tests to check that the base email is created properly"""

    sender_email = "sender@example.com"
    kindle_email = "kindle@example.com"

    message = email.create_base_email(sender_email, kindle_email)
    text = message.as_string()

    assert "Content-Type: multipart/mixed" in text
    assert "From: sender@example.com" in text
    assert "To: kindle@example.com" in text
    assert "Subject: Your Project Gutenberg ebook!" in text
    assert "- Sent with gutenberg2kindle. Happy reading!" in text


def test_bytes_to_mb() -> None:
    """Unit test to check that the bytes to MB calculation is done properly"""

    assert email.bytes_to_mb(0) == 0
    assert email.bytes_to_mb(1) == 1
    assert email.bytes_to_mb(1024) == 1
    assert email.bytes_to_mb(1025) == 1
    assert email.bytes_to_mb(1048576) == 1
    assert email.bytes_to_mb(1048577) == 2
    assert email.bytes_to_mb(10485760) == 10
    assert email.bytes_to_mb(10485761) == 11
    assert email.bytes_to_mb(104857600) == 100


def test_is_valid_file_size(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unit test to check if the function that checks the file size works properly"""

    # setting up config
    monkeypatch.setitem(config.settings, config.SETTINGS_SIZE_LIMIT_IN_MB, 10)

    # testing with a file that is too big
    assert not email.is_valid_file_size(BytesIO(b"0" * 10485761))

    # testing with a file that is small enough
    assert email.is_valid_file_size(BytesIO(b"0" * 1048576))


def test_send_binary_attachment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep binary EPUB data intact and use SMTP line endings for byte messages."""
    monkeypatch.setitem(
        config.settings, config.SETTINGS_SMTP_SERVER, "mail.example.org"
    )
    monkeypatch.setitem(config.settings, config.SETTINGS_SMTP_PORT, 587)
    monkeypatch.setitem(config.settings, config.SETTINGS_SENDER_EMAIL, "a@example.org")
    monkeypatch.setitem(config.settings, config.SETTINGS_KINDLE_EMAIL, "b@example.org")
    data = bytes(range(256)) * 4
    with patch("smtplib.SMTP") as smtp, patch("ssl.create_default_context"):
        assert email.send_book(123, BytesIO(data), "test")

    server = smtp.return_value.__enter__.return_value
    server.sendmail.assert_called_once()
    message = server.sendmail.call_args.args[2]
    assert isinstance(message, bytes)
    assert b"\n" not in message.replace(b"\r\n", b"")
    attachment = message_from_bytes(message).get_payload(1)
    assert isinstance(attachment, Message)
    assert attachment.get_filename() == "123.epub"
    assert attachment.get_payload(decode=True) == data
