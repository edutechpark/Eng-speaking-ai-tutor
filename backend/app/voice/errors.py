"""Shared exception types for voice providers."""
from __future__ import annotations


class ProviderNotConfigured(RuntimeError):
    """The provider was selected but credentials/SDK are missing.

    Raised at *call time* (not import time) so the module stays importable
    in tests and CI without optional SDKs installed.
    """


class ProviderUnavailable(RuntimeError):
    """The provider's SDK is installed and configured but the call failed."""
