import subprocess
import sys
import tomllib
from pathlib import Path


def configured_book(directory: Path) -> Path | None:
    config = directory / "config.toml"
    try:
        with config.open("rb") as file:
            settings = tomllib.load(file).get("gnucash", {})
    except FileNotFoundError:
        settings = {}
    if not isinstance(settings, dict):
        raise ValueError("Expected a [gnucash] table in config.toml.")  # noqa: TRY004 -- invalid config value
    if "book" in settings:
        name = settings["book"]
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Expected a file path for gnucash.book in config.toml.")
        book = (directory / name).resolve()
        if not book.is_file():
            raise ValueError(f"GnuCash book not found: {book}")
        return book
    return None


def open_gnucash(directory: Path) -> Path | None:
    if sys.platform != "darwin":
        raise ValueError("Opening GnuCash is supported on macOS.")
    book = configured_book(directory)
    command = ["/usr/bin/open", "-a", "GnuCash"]
    if book is not None:
        # Pass the book as GnuCash startup argv, including when another instance is open.
        command = ["/usr/bin/open", "-n", "-a", "GnuCash", "--args", str(book)]
    if subprocess.run(command, check=False).returncode:
        raise OSError("macOS could not open GnuCash.")
    return book
