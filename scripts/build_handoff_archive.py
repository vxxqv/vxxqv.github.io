"""Build the byte-reproducible ZIP for the single-cell handoff guide."""

from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo


GUIDE = Path(__file__).resolve().parents[1] / "guides" / "single-cell-handoff"
ARCHIVE = "single-cell-handoff-fixture.zip"
SOURCE_FILES = ("LICENSE", "README.md", "export-candidates.R", "replay.py", "requirements.txt")
FIXTURE_SUFFIXES = frozenset({".h5ad", ".rds", ".json", ".mtx", ".tsv"})


def source_paths(root):
    yield from (root / name for name in SOURCE_FILES)
    yield from (path for path in (root / "examples").rglob("*")
                if path.is_file() and path.suffix in FIXTURE_SUFFIXES)


def build(guide=GUIDE):
    sources = guide / "files"
    archive = guide / ARCHIVE
    with ZipFile(archive, "w", compression=ZIP_STORED) as bundle:
        paths = sorted(source_paths(sources), key=lambda path: path.relative_to(sources).as_posix())
        for path in paths:
            name = path.relative_to(sources).as_posix()
            entry = ZipInfo(f"single-cell-handoff/{name}", (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            data = path.read_bytes()
            if name in SOURCE_FILES:
                data = data.replace(b"\r\n", b"\n")
            bundle.writestr(entry, data)
    digest = sha256(archive.read_bytes()).hexdigest()
    (guide / "SHA256SUMS.txt").write_text(f"{digest}  {ARCHIVE}\n", encoding="ascii", newline="\n")
    return digest


if __name__ == "__main__":
    print(build())
