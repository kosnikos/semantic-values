from pathlib import Path

import pytest
import yaml

from conftest import make_source
from semval.cli import main
from semval.sampling.sample import doc_text_path, write_manifest
from semval.tagging.runfiles import load_sample
from weighting_fixtures import pool

CATS = {
    "nd": "national_daily",
    "co": "commentary",
    "cm": "culture_magazine",
    "ro": "regional_other",
}


@pytest.fixture
def dirs(tmp_path: Path) -> dict[str, Path]:
    d = {k: tmp_path / k for k in ("pool", "samples", "raw", "weights")}
    manifest = pool({"nd": 60, "co": 40, "cm": 20, "ro": 10})
    manifest = manifest.model_copy(update={"name": "pool-t"})
    write_manifest(manifest, d["pool"])
    for doc in manifest.documents:
        path = doc_text_path(d["raw"], doc.id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("text", encoding="utf-8")
    sources = [make_source(id=sid, country="GB", category=c) for sid, c in CATS.items()]
    d["sources"] = tmp_path / "sources.yaml"
    d["sources"].write_text(yaml.safe_dump(sources), encoding="utf-8")
    d["weights"].mkdir()
    setup = Path("data/weights/category-mix-v1.yaml").read_text(encoding="utf-8")
    (d["weights"] / "category-mix-v1.yaml").write_text(setup, encoding="utf-8")
    return d


def args(d: dict[str, Path], *extra: str) -> list[str]:
    return [
        "sample-weighted",
        "--pool", "pool-t",
        "--weights", "category-mix-v1",
        "--per-year", "20",
        "--name", "w-t",
        "--pool-dir", str(d["pool"]),
        "--samples-dir", str(d["samples"]),
        "--raw-dir", str(d["raw"]),
        "--weights-dir", str(d["weights"]),
        "--sources", str(d["sources"]),
        *extra,
    ]  # fmt: skip


def test_cli_writes_sample_and_weights(dirs, capsys):
    assert main(args(dirs)) == 0
    assert (dirs["samples"] / "w-t.yaml").exists()
    weights = yaml.safe_load((dirs["samples"] / "weights" / "w-t.yaml").read_text(encoding="utf-8"))
    assert weights["seed"] == 20261207
    assert weights["n"] == 20
    assert weights["allocation"]["counts"]["GB:2010"]["nd"] == 8  # cap 0.4 * 20
    assert "GB 2010" in capsys.readouterr().out
    assert [p.name for p in dirs["samples"].glob("*.yaml")] == ["w-t.yaml"]


def test_written_sample_loads_with_load_sample(dirs):
    assert main(args(dirs)) == 0
    sample = load_sample("w-t", dirs["samples"])
    assert len(sample.documents) == 20
    text = (dirs["samples"] / "w-t.yaml").read_text(encoding="utf-8")
    assert "title:" not in text


def test_cli_dry_run_writes_nothing(dirs):
    assert main(args(dirs, "--dry-run")) == 0
    assert not dirs["samples"].exists() or not any(dirs["samples"].iterdir())


def test_cli_missing_text_exits_1(dirs, capsys):
    for p in dirs["raw"].rglob("nd__*.txt"):
        p.unlink()
    assert main(args(dirs)) == 1
    assert "missing" in capsys.readouterr().out
    assert not (dirs["samples"] / "w-t.yaml").exists()
