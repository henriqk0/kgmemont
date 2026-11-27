"""Neo4j repository layer.

All Cypher queries are isolated in this package. No Cypher strings may
appear in service, API, or agent layers.
"""
from app.repositories.base import BaseRepository
from app.repositories.ingestion_repo import IngestionRepository
from app.repositories.job_repo import IngestionJobRepository
from app.repositories.ontology_repo import OntologyRepository

__all__ = [
    "BaseRepository",
    "IngestionJobRepository",
    "IngestionRepository",
    "OntologyRepository",
]
