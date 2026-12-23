import os
from tempfile import TemporaryDirectory

_test_dir = TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{_test_dir.name}/kaal-test.db"
os.environ["DEMO"] = "true"
os.environ["ADMIN_PASSWORD"] = "local-demo"


def pytest_sessionfinish(session, exitstatus):
    from backend.db import engine

    engine.dispose()
    _test_dir.cleanup()
