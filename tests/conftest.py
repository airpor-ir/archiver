import json

import pytest

from board_archive.store import Archive


@pytest.fixture
def make_archive(tmp_path):
    def make(iata="MHD"):
        root = tmp_path / iata
        root.mkdir(exist_ok=True)
        (root / "airport.json").write_text(json.dumps({"iata": iata}))
        return Archive(root)

    return make
