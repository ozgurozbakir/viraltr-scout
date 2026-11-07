import gzip
import hashlib
import json
import warnings
import zipfile

import pytest

from viraltr_scout import compact
from viraltr_scout.compact import (
    CompactError,
    create_jsonl_gz,
    create_zip,
    iter_jsonl_gz,
    manifest_path,
    read_zip_member,
)

RECORDS = [{"id": 1, "title": "Çılgın kedi"}, {"id": 2, "tags": ["a", "b"]}, {"id": 3, "n": None}]


def _no_temp_left(directory):
    return not [p for p in directory.iterdir() if p.name.endswith(".tmp")]


def _flip_byte(path, offset=-20):
    data = bytearray(path.read_bytes())
    data[offset] ^= 0xFF
    path.write_bytes(bytes(data))


def _forge_manifest(target, kind, **fields):
    """Geçerli arşiv hash'li ama içeriği test için seçilmiş manifest yazar."""
    data = target.read_bytes()
    manifest = {
        "format": compact.FORMAT, "version": compact.VERSION, "kind": kind,
        "id": "0123456789abcdef0123456789abcdef", "created_at": "2026-11-07T00:00:00Z",
        "archive": target.name,
        "archive_bytes": len(data), "archive_sha256": hashlib.sha256(data).hexdigest(), **fields,
    }
    manifest_path(target).write_text(json.dumps(manifest), encoding="utf-8")


# --- JSONL.GZ ---------------------------------------------------------------


def test_jsonl_roundtrip_and_manifest(tmp_path):
    target = tmp_path / "records.jsonl.gz"
    manifest = create_jsonl_gz(target, iter(RECORDS))

    assert list(iter_jsonl_gz(target)) == RECORDS
    on_disk = json.loads(manifest_path(target).read_text(encoding="utf-8"))
    assert on_disk == manifest
    assert manifest["record_count"] == 3 and manifest["version"] == compact.VERSION
    assert manifest["archive_sha256"] == hashlib.sha256(target.read_bytes()).hexdigest()
    assert manifest["created_at"].endswith("Z")
    other = create_jsonl_gz(tmp_path / "other.jsonl.gz", RECORDS)
    assert other["id"] != manifest["id"]
    assert _no_temp_left(tmp_path)


def test_jsonl_overwrite_refused_and_existing_unchanged(tmp_path):
    target = tmp_path / "r.jsonl.gz"
    create_jsonl_gz(target, RECORDS)
    before = (target.read_bytes(), manifest_path(target).read_bytes())
    with pytest.raises(FileExistsError):
        create_jsonl_gz(target, [{"x": 1}])
    assert (target.read_bytes(), manifest_path(target).read_bytes()) == before

    orphan = tmp_path / "orphan.jsonl.gz"
    manifest_path(orphan).write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError):
        create_jsonl_gz(orphan, RECORDS)
    assert not orphan.exists()
    assert manifest_path(orphan).read_text(encoding="utf-8") == "keep"


def test_jsonl_corrupted_archive_rejected(tmp_path):
    target = tmp_path / "r.jsonl.gz"
    create_jsonl_gz(target, RECORDS)
    _flip_byte(target)
    with pytest.raises(CompactError):
        list(iter_jsonl_gz(target))


@pytest.mark.parametrize("content", [None, "{not json", '{"format": "other"}', "[]"])
def test_jsonl_missing_or_broken_manifest_rejected(tmp_path, content):
    target = tmp_path / "r.jsonl.gz"
    create_jsonl_gz(target, RECORDS)
    mpath = manifest_path(target)
    if content is None:
        mpath.unlink()
    else:
        mpath.write_text(content, encoding="utf-8")
    with pytest.raises(CompactError):
        list(iter_jsonl_gz(target))


def test_jsonl_tampered_manifest_hash_rejected(tmp_path):
    target = tmp_path / "r.jsonl.gz"
    manifest = create_jsonl_gz(target, RECORDS)
    manifest["archive_sha256"] = "0" * 64
    manifest_path(target).write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(CompactError):
        list(iter_jsonl_gz(target))


@pytest.mark.parametrize("mutate", [
    lambda m: m.pop("id"),
    lambda m: m.update(id="not-hex"),
    lambda m: m.pop("created_at"),
    lambda m: m.update(created_at="2026-11-07 00:00:00"),
    lambda m: m.update(version=True),
    lambda m: m.update(archive_sha256=m["archive_sha256"].upper()),
])
def test_jsonl_manifest_identity_fields_required(tmp_path, mutate):
    target = tmp_path / "r.jsonl.gz"
    manifest = create_jsonl_gz(target, RECORDS)
    mutate(manifest)
    manifest_path(target).write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(CompactError):
        iter_jsonl_gz(target)


@pytest.mark.parametrize("inject", [
    lambda text: text.replace('"kind"', '"kind": "zip", "kind"', 1),
    lambda text: text.replace('"record_count": 3', '"record_count": NaN', 1),
    lambda text: text.replace('"record_count": 3', '"record_count": Infinity', 1),
])
def test_jsonl_manifest_duplicate_key_and_nan_rejected(tmp_path, inject):
    target = tmp_path / "r.jsonl.gz"
    create_jsonl_gz(target, RECORDS)
    mpath = manifest_path(target)
    original = mpath.read_text(encoding="utf-8")
    changed = inject(original)
    assert changed != original
    mpath.write_text(changed, encoding="utf-8")
    with pytest.raises(CompactError):
        iter_jsonl_gz(target)


@pytest.mark.parametrize("line", [b'{"a":1,"a":2}\n', b'{"a":NaN}\n'])
def test_jsonl_record_duplicate_key_and_nan_rejected(tmp_path, line):
    target = tmp_path / "strict.jsonl.gz"
    with gzip.open(target, "wb") as gz:
        gz.write(line)
    _forge_manifest(target, "jsonl.gz", record_count=1, uncompressed_bytes=len(line),
                    uncompressed_sha256=hashlib.sha256(line).hexdigest())
    with pytest.raises(CompactError):
        list(iter_jsonl_gz(target))


def test_jsonl_limit_from_manifest(tmp_path):
    target = tmp_path / "r.jsonl.gz"
    create_jsonl_gz(target, RECORDS)
    with pytest.raises(CompactError):
        iter_jsonl_gz(target, max_uncompressed_bytes=10)


def test_jsonl_decompression_bomb_stopped_while_streaming(tmp_path):
    # Manifest küçük boyut iddia etse bile akış sınırı açılan veriyi keser.
    target = tmp_path / "bomb.jsonl.gz"
    with gzip.open(target, "wb") as gz:
        for _ in range(2000):
            gz.write(b'{"pad":"' + b"x" * 1000 + b'"}\n')
    _forge_manifest(target, "jsonl.gz", record_count=1, uncompressed_bytes=10,
                    uncompressed_sha256="0" * 64)
    with pytest.raises(CompactError, match="sınır"):
        list(iter_jsonl_gz(target, max_uncompressed_bytes=50_000))


def test_jsonl_line_limit_on_create_and_read(tmp_path):
    target = tmp_path / "long.jsonl.gz"
    with pytest.raises(CompactError):
        create_jsonl_gz(target, [{"s": "x" * (70 * 1024)}])
    assert not target.exists() and not manifest_path(target).exists()
    assert _no_temp_left(tmp_path)

    forged = tmp_path / "forged.jsonl.gz"
    with gzip.open(forged, "wb") as gz:
        gz.write(b'{"s":"' + b"x" * (70 * 1024) + b'"}\n')
    _forge_manifest(forged, "jsonl.gz", record_count=1, uncompressed_bytes=10,
                    uncompressed_sha256="0" * 64)
    with pytest.raises(CompactError, match="64 KiB"):
        list(iter_jsonl_gz(forged))


def test_jsonl_rejects_non_dict_record(tmp_path):
    target = tmp_path / "r.jsonl.gz"
    with pytest.raises(TypeError):
        create_jsonl_gz(target, [{"ok": 1}, ["not", "dict"]])
    assert not target.exists() and _no_temp_left(tmp_path)


# --- ZIP --------------------------------------------------------------------


@pytest.fixture()
def docs(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_bytes(b"alpha\n" * 100)
    (src / "b.json").write_text('{"b": 2}', encoding="utf-8")
    return {"notes/a.txt": src / "a.txt", "b.json": src / "b.json"}


def test_zip_roundtrip_single_member_and_sources_kept(tmp_path, docs):
    originals = {name: path.read_bytes() for name, path in docs.items()}
    target = tmp_path / "docs.zip"
    manifest = create_zip(target, docs)

    assert manifest["member_count"] == 2
    assert read_zip_member(target, "b.json") == originals["b.json"]
    assert read_zip_member(target, "notes/a.txt") == originals["notes/a.txt"]
    assert {n: p.read_bytes() for n, p in docs.items()} == originals
    with pytest.raises(KeyError):
        read_zip_member(target, "missing.txt")
    assert _no_temp_left(tmp_path)


def test_zip_member_size_limit(tmp_path, docs):
    target = tmp_path / "docs.zip"
    create_zip(target, docs)
    with pytest.raises(CompactError):
        read_zip_member(target, "notes/a.txt", max_bytes=10)


def test_zip_overwrite_refused(tmp_path, docs):
    target = tmp_path / "docs.zip"
    create_zip(target, docs)
    before = target.read_bytes()
    with pytest.raises(FileExistsError):
        create_zip(target, docs)
    assert target.read_bytes() == before


@pytest.mark.parametrize("bad", ["../evil.txt", "/abs.txt", "a\\b.txt", "a/../b.txt", "C:x.txt", "", "a//b"])
def test_zip_rejects_unsafe_names(tmp_path, docs, bad):
    target = tmp_path / "docs.zip"
    with pytest.raises(CompactError):
        create_zip(target, {bad: docs["b.json"]})
    assert not target.exists() and _no_temp_left(tmp_path)
    assert docs["b.json"].exists()


def test_zip_rejects_case_duplicates(tmp_path, docs):
    with pytest.raises(CompactError):
        create_zip(tmp_path / "d.zip", {"A.txt": docs["b.json"], "a.txt": docs["b.json"]})


def test_zip_read_rejects_traversal_and_forged_duplicates(tmp_path):
    target = tmp_path / "dup.zip"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with zipfile.ZipFile(target, "w") as zf:
            zf.writestr("x.txt", b"one")
            zf.writestr("x.txt", b"two")
    entry = {"name": "x.txt", "size": 3, "sha256": hashlib.sha256(b"two").hexdigest()}
    _forge_manifest(target, "zip", member_count=1, members=[entry], uncompressed_bytes=3)
    with pytest.raises(CompactError, match="yinelenen"):
        read_zip_member(target, "x.txt")
    with pytest.raises(CompactError):
        read_zip_member(target, "../x.txt")


def test_zip_corrupted_archive_or_manifest_rejected(tmp_path, docs):
    target = tmp_path / "docs.zip"
    create_zip(target, docs)
    good_manifest = manifest_path(target).read_bytes()
    manifest_path(target).unlink()
    with pytest.raises(CompactError):
        read_zip_member(target, "b.json")
    manifest_path(target).write_bytes(good_manifest)
    _flip_byte(target, offset=40)
    with pytest.raises(CompactError):
        read_zip_member(target, "b.json")


def test_zip_missing_source_leaves_nothing(tmp_path, docs):
    target = tmp_path / "docs.zip"
    bad = dict(docs, **{"gone.txt": tmp_path / "src" / "gone.txt"})
    with pytest.raises(FileNotFoundError):
        create_zip(target, bad)
    assert not target.exists() and not manifest_path(target).exists()
    assert all(p.exists() for p in docs.values()) and _no_temp_left(tmp_path)
