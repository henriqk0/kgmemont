"""Project-wide exception hierarchy."""

from __future__ import annotations


class AppBaseError(Exception):
    """Root exception for all application errors."""


class OntologyViolationError(AppBaseError):
    """Raised when an operation violates the graph ontology."""


class IngestionValidationError(AppBaseError):
    """Raised when an ingested JSON payload fails schema validation."""


class RepositoryError(AppBaseError):
    """Raised on unexpected Neo4j driver errors."""


class LLMError(AppBaseError):
    """Raised on OpenRouter API failures."""
