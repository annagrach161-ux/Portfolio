import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
import db
@pytest.fixture
def conn(tmp_path):
    c=db.connect(tmp_path/'test.db'); yield c; c.close()
