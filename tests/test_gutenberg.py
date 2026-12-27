"""Unit tests for the helper functions that connect to Project Gutenberg"""

from collections.abc import Iterator
from io import BytesIO
from unittest.mock import Mock

import pytest
import requests

from gutenberg2kindle import cli, config, gutenberg
from gutenberg2kindle.config import FORMAT_AUTO, FORMAT_IMAGES, FORMAT_NO_IMAGES


def _response(content: bytes, status_code: int = 200) -> requests.Response:
    """Use requests' own streaming and context-manager implementations."""
    response = requests.Response()
    response.status_code = status_code
    response.raw = BytesIO(content)
    return response


def test_fetch_book_from_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Unit test for the function that downloads a book's content
    from the book's URL.
    """

    # error
    error = _response(b"", status_code=500)
    monkeypatch.setattr("requests.get", lambda *_args, **_kwargs: error)
    book_response_1 = gutenberg.fetch_book_from_url(
        "https://www.gutenberg.org/ebooks/1.kindle"
    )
    assert book_response_1 is None
    assert error.raw.closed

    # success
    monkeypatch.setattr(
        "requests.get",
        lambda *_args, **_kwargs: _response(b"book content", status_code=200),
    )
    book_response_2 = gutenberg.fetch_book_from_url(
        "https://www.gutenberg.org/ebooks/1.kindle"
    )
    assert book_response_2 is not None
    assert book_response_2.read() == b"book content"


def test_streamed_size_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """Allow exactly the configured limit and stop on the first byte over."""
    monkeypatch.setitem(config.settings, config.SETTINGS_SIZE_LIMIT_IN_MB, 1)
    limit = b"x" * 1024**2
    oversized = _response(b"")

    def chunks(chunk_size: int) -> Iterator[bytes]:
        assert chunk_size > 0
        yield limit
        yield b"!"
        pytest.fail("Read past the first oversized chunk")

    monkeypatch.setattr(oversized, "iter_content", chunks)
    get = Mock(side_effect=[_response(limit), oversized])
    monkeypatch.setattr("requests.get", get)
    book = gutenberg.fetch_book_from_url("https://example.org/book")
    assert book is not None
    with book:
        assert book.read() == limit
    with pytest.raises(gutenberg.BookTooLargeError):
        gutenberg.fetch_book_from_url("https://example.org/oversized")
    assert get.call_args.kwargs["stream"] is True
    assert oversized.raw.closed


def test_interrupted_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    """Discard a partial download and release its connection."""
    response = _response(b"")

    def chunks(chunk_size: int) -> Iterator[bytes]:
        yield b"x" * chunk_size
        raise requests.ConnectionError("interrupted")

    monkeypatch.setattr(response, "iter_content", chunks)
    monkeypatch.setattr("requests.get", lambda *_args, **_kwargs: response)
    assert gutenberg.fetch_book_from_url("https://example.org/book") is None
    assert response.raw.closed


def test_oversized_download_skips_to_next_book(
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture
) -> None:
    """A size rejection must not stop the batch or trigger a format retry."""
    monkeypatch.setitem(config.settings, config.SETTINGS_FORMAT, config.FORMAT_AUTO)
    monkeypatch.setitem(config.settings, config.SETTINGS_SIZE_LIMIT_IN_MB, 1)
    monkeypatch.setattr("getpass.getpass", lambda _: "test")
    get = Mock(side_effect=[_response(b"x" * (1024**2 + 1)), _response(b"small book")])
    monkeypatch.setattr("requests.get", get)
    send = Mock(return_value=True)
    monkeypatch.setattr(cli, "send_book", send)

    cli.handle_book_download([1234, 5678], ignore_errors=False)

    assert get.call_count == 2
    send.assert_called_once()
    assert send.call_args.args[0] == 5678
    assert send.call_args.args[1].closed
    out, _ = capfd.readouterr()
    assert "Book `1234` could not be sent, please check its file size." in out
    assert "Book `5678` sent!" in out


def test_download_book(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Unit test for the function that downloads a book's content
    from the book's ID, determining the file to download from the set
    format.
    """

    monkeypatch.setattr(
        "requests.get",
        lambda url, *_args, **_kwargs: _response(
            (b"image book content" if ".images" in url else b"book content"),
            status_code=200,
        ),
    )
    book_id = 1234

    # no images
    monkeypatch.setattr(gutenberg, "get_config", lambda _: FORMAT_NO_IMAGES)
    book_response_1 = gutenberg.download_book(book_id)
    assert book_response_1 is not None
    assert book_response_1.read() == b"book content"

    # images
    monkeypatch.setattr(gutenberg, "get_config", lambda _: FORMAT_IMAGES)
    book_response_2 = gutenberg.download_book(book_id)
    assert book_response_2 is not None
    assert book_response_2.read() == b"image book content"

    # auto, image available
    monkeypatch.setattr(gutenberg, "get_config", lambda _: FORMAT_AUTO)
    book_response_3 = gutenberg.download_book(book_id)
    assert book_response_3 is not None
    assert book_response_3.read() == b"image book content"

    # auto, image not available
    monkeypatch.setattr(
        "requests.get",
        lambda url, *_args, **_kwargs: _response(
            (b"image book content" if ".images" in url else b"book content"),
            status_code=(500 if ".images" in url else 200),
        ),
    )
    book_response_3 = gutenberg.download_book(book_id)
    assert book_response_3 is not None
    assert book_response_3.read() == b"book content"

    # invalid format
    monkeypatch.setattr(gutenberg, "get_config", lambda _: "INVALID_FORMAT")
    with pytest.raises(ValueError, match="INVALID_FORMAT is an invalid format"):
        gutenberg.download_book(book_id)
