"""Vercel serverless entrypoint exposing the FastAPI app."""

from report.app import app

__all__ = ["app"]
