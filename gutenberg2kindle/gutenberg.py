"""Auxiliary functions to connect to Project Gutenberg's library"""

from contextlib import ExitStack
from io import BytesIO
from typing import Final, Optional

import requests

from gutenberg2kindle.config import (
    FORMAT_AUTO,
    FORMAT_IMAGES,
    FORMAT_NO_IMAGES,
    SETTINGS_FORMAT,
    get_config,
    get_size_limit_in_mb,
)

GUTENBERG_BOOK_WITH_IMAGES_BASE_URL: Final[
    str
] = "https://www.gutenberg.org/ebooks/{book_id}.epub.images"
GUTENBERG_BOOK_BASE_URL: Final[str] = "https://www.gutenberg.org/ebooks/{book_id}.epub"

REQUESTS_TIMEOUT: Final[int] = 10
DOWNLOAD_CHUNK_SIZE: Final[int] = 64 * 1024


class BookTooLargeError(ValueError):
    """The downloaded book exceeds the attachment size limit."""


def download_book(book_id: int) -> Optional[BytesIO]:
    """
    Given a Gutenberg book ID as an integer, and the expected format,
    fetches the content of the book into memory and returns it wrapped
    in a Bytes IO instance.
    """

    fmt = get_config(SETTINGS_FORMAT)
    assert isinstance(fmt, str)

    book_url = GUTENBERG_BOOK_BASE_URL.format(book_id=book_id)
    if fmt == FORMAT_NO_IMAGES:
        return fetch_book_from_url(book_url)

    book_with_images_url = GUTENBERG_BOOK_WITH_IMAGES_BASE_URL.format(book_id=book_id)
    if fmt == FORMAT_IMAGES:
        return fetch_book_from_url(book_with_images_url)

    if fmt == FORMAT_AUTO:
        book_or_none = fetch_book_from_url(book_with_images_url)

        if book_or_none is not None:
            return book_or_none

        return fetch_book_from_url(book_url)

    raise ValueError(f"{fmt} is an invalid format")


def fetch_book_from_url(book_url: str) -> Optional[BytesIO]:
    """
    Stream a book into memory, raising BookTooLargeError as soon as the
    downloaded content exceeds the attachment limit.
    """

    limit = get_size_limit_in_mb() * 1024 * 1024
    try:
        with ExitStack() as cleanup:
            book = cleanup.enter_context(BytesIO())
            with requests.get(
                book_url, timeout=REQUESTS_TIMEOUT, stream=True
            ) as response:
                if response.status_code != 200:
                    return None
                for chunk in response.iter_content(chunk_size=DOWNLOAD_CHUNK_SIZE):
                    if book.tell() + len(chunk) > limit:
                        raise BookTooLargeError
                    book.write(chunk)
            book.seek(0)
            cleanup.pop_all()  # The caller owns the completed book.
            return book
    except requests.RequestException:
        return None
