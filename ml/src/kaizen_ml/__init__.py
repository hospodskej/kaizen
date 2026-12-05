"""Kaizen ML service: models and analysis the Go backend asks for over HTTP.

The service is internal: it never talks to browsers or devices directly, only to the
backend. That keeps the public surface (auth, validation, rate limits) in one place.
"""

__version__ = "0.1.0"
