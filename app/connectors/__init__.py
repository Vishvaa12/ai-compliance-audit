"""Mock enterprise connectors.

Each connector implements the same interface (see base.BaseConnector) and
returns realistic sample evidence for a governance event. Swapping in a live
ServiceNow / Jira / SIEM client means replacing these classes only.
"""

from .base import BaseConnector
from .servicenow import ServiceNowConnector
from .jira import JiraConnector
from .cicd import CICDConnector
from .model_registry import ModelRegistryConnector
from .data_catalog import DataCatalogConnector

# The orchestrator iterates this list to collect all evidence.
ALL_CONNECTORS: list[BaseConnector] = [
    ServiceNowConnector(),
    JiraConnector(),
    CICDConnector(),
    ModelRegistryConnector(),
    DataCatalogConnector(),
]
