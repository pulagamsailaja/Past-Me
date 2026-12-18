import os

# Set before the app is imported. Fake values: no test talks to Supabase.
os.environ.setdefault("SUPABASE_URL", "https://example.supabase.co")
os.environ.setdefault("SUPABASE_ANON_KEY", "test-anon-key")
os.environ["LOAD_MODEL_ON_STARTUP"] = "false"  # tests must not need torch or the model

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:  # `with` runs the startup lifespan
        yield test_client
