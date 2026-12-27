"""Generic document-extension registry.

Livefile core renders extension actions/assets without knowing the domain.
"""
from __future__ import annotations

from . import active_dev


def for_document(path: str):
    return active_dev.context_for(path)


def register(app, db_path) -> None:
    active_dev.register(app, db_path)
