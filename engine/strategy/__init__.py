"""Strategy framework (S3-01): the strategy base, the risk client contract and the guards.

Strategies only emit signals (ADR-003). ``risk_client`` and ``guards`` are pure: they import
neither Freqtrade nor pandas, use Decimal only, and are tested by the normal test suite.
``base`` is the thin Freqtrade adapter; it is imported only inside the pinned Freqtrade image,
so this package does not import it.
"""
