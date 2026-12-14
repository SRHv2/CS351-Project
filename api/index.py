"""Vercel serverless entrypoint for the GridShift AI API.

Vercel's @vercel/python runtime serves the module-level ``app`` (an ASGI
application). ``vercel.json`` rewrites every incoming path to this function, so
the FastAPI app handles its own routing exactly as it does locally.

The repository root is placed on ``sys.path`` so ``from api.main import app``
can resolve the ``src`` package. The model files are read at runtime from
``models/`` and must be bundled via the ``includeFiles`` entry in vercel.json.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.main import app  # noqa: E402

__all__ = ["app"]
