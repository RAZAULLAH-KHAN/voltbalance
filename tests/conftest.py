import os
import tempfile

import pytest

# isolate the database and result files of the test session
_tmp = tempfile.mkdtemp(prefix="vb-test-")
os.environ.setdefault("VB_DB", os.path.join(_tmp, "test.db"))
os.environ.setdefault("VB_RESULTS", os.path.join(_tmp, "results"))


@pytest.fixture(scope="session")
def cfg():
    from voltbalance.config import load_config
    return load_config()


@pytest.fixture(scope="session")
def tmp_out():
    return os.path.join(_tmp, "ts")
