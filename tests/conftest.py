import pytest
from reeferscan.workflow import Session

@pytest.fixture(scope='session')
def session():
    return Session()
