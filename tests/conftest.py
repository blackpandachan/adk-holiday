import pytest


@pytest.fixture(autouse=True)
def _local_outputs(tmp_path, monkeypatch):
    """Keep test runs from writing into ./out and from picking up real credentials."""
    monkeypatch.setenv("FESTIVE_OUTPUT_DIR", str(tmp_path / "out"))
    monkeypatch.setenv("FESTIVE_FAKE_IMAGES", "1")
