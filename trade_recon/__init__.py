"""Trade-Break Reconciliation & Exception Engine.

End-of-day reconciliation pipeline that matches an internal trade/position
ledger against custodian / counterparty confirmations, detects and classifies
breaks (exceptions), scores them by severity, and produces an audit-ready
exception report.
"""
__version__ = "1.0.0"
