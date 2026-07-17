"""Specialized agents that make up the audit-evidence pipeline.

Order: control_mapping -> evidence_collector -> (policy engine) -> gap_analysis
-> attestation -> audit_pack. The orchestrator wires them together.
"""
