"""Compact Storage (SYS-004): standart kütüphaneli JSONL.GZ ve ZIP arşiv katmanı.

Her arşivin yanında ``<ad>.manifest.json`` bulunur. Okuyucular manifest eksik/bozuksa,
arşiv boyutu veya SHA-256 uyuşmazsa çalışmaz. Mevcut arşiv/manifest üzerine yazılmaz
(FileExistsError). Kaynak dosyalar yalnızca okunur, hiçbir durumda silinmez.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import tempfile
import uuid
import zipfile
import zlib
from collections.abc import Iterable, Iterator, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

FORMAT = "viraltr-compact"
VERSION = 1
MAX_LINE_BYTES = 64 * 1024
DEFAULT_MAX_UNCOMPRESSED = 32 * 1024 * 1024
DEFAULT_MAX_MEMBER = 1024 * 1024
MAX_MANIFEST_BYTES = 4 * 1024 * 1024
_CHUNK = 64 * 1024


class CompactError(ValueError):
    """Bozuk, eksik, sınırı aşan veya geçersiz arşiv/manifest."""


def manifest_path(target: Path) -> Path:
    target = Path(target)
    return target.with_name(target.name + ".manifest.json")


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


_HEX32 = re.compile(r"[0-9a-f]{32}\Z")
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_STAMP = "%Y-%m-%dT%H:%M:%SZ"


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and _HEX64.fullmatch(value) is not None


def _is_utc_stamp(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        datetime.strptime(value, _STAMP)
    except ValueError:
        return False
    return True


def _unique_pairs(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise CompactError(f"Yinelenen JSON anahtarı: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise CompactError(f"Geçersiz JSON sabiti: {value}")


def _strict_json(text: str | bytes) -> Any:
    """Yinelenen anahtar ve NaN/Infinity içeren JSON'u reddeder."""
    try:
        return json.loads(text, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CompactError(f"Geçersiz JSON: {exc}") from None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _refuse_existing(target: Path) -> None:
    for path in (target, manifest_path(target)):
        if os.path.lexists(path):
            raise FileExistsError(f"Var olan dosyanın üzerine yazılmaz: {path}")


def _temp_in(target: Path) -> Path:
    fd, name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    os.close(fd)
    return Path(name)


def _unlink_quiet(path: Path) -> None:
    """Yalnızca bu modülün oluşturduğu geçici dosyalar için kullanılır."""
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


def _publish(tmp_archive: Path, tmp_manifest: Path, target: Path) -> None:
    """os.link ile üzerine yazmadan yerleştirir; tamamlanma işareti olan manifest en son gelir."""
    os.link(tmp_archive, target)  # hedef varsa FileExistsError, mevcut dosya değişmez
    try:
        os.link(tmp_manifest, manifest_path(target))
    except BaseException:
        # Yalnızca bu çağrının az önce oluşturduğu bağlantı geri alınır.
        try:
            if os.path.samefile(tmp_archive, target):
                os.unlink(target)
        except OSError:
            pass
        raise


def _finalize(target: Path, tmp_archive: Path, kind: str, fields: dict) -> dict:
    manifest = {
        "format": FORMAT,
        "version": VERSION,
        "kind": kind,
        "id": uuid.uuid4().hex,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "archive": target.name,
        "archive_bytes": tmp_archive.stat().st_size,
        "archive_sha256": _sha256_file(tmp_archive),
        **fields,
    }
    tmp_manifest = _temp_in(target)
    try:
        text = json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        tmp_manifest.write_text(text, encoding="utf-8")
        _publish(tmp_archive, tmp_manifest, target)
    finally:
        _unlink_quiet(tmp_manifest)
    return manifest


def _load_manifest(target: Path, kind: str) -> dict:
    mpath = manifest_path(target)
    try:
        with open(mpath, "rb") as fh:
            raw = fh.read(MAX_MANIFEST_BYTES + 1)
    except FileNotFoundError:
        raise CompactError(f"Manifest yok: {mpath}") from None
    if len(raw) > MAX_MANIFEST_BYTES:
        raise CompactError("Manifest boyut sınırını aşıyor")
    try:
        manifest = _strict_json(raw.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise CompactError(f"Manifest bozuk: {exc}") from None
    if (
        not isinstance(manifest, dict)
        or manifest.get("format") != FORMAT
        or type(manifest.get("version")) is not int
        or manifest["version"] != VERSION
        or manifest.get("kind") != kind
        or manifest.get("archive") != target.name
        or not _is_count(manifest.get("archive_bytes"))
        or not _is_sha256(manifest.get("archive_sha256"))
        or not isinstance(manifest.get("id"), str)
        or not _HEX32.fullmatch(manifest["id"])
        or not _is_utc_stamp(manifest.get("created_at"))
    ):
        raise CompactError("Manifest biçimi, türü, kimliği, tarihi veya arşiv adı geçersiz")
    if target.stat().st_size != manifest["archive_bytes"]:
        raise CompactError("Arşiv boyutu manifestle uyuşmuyor")
    if _sha256_file(target) != manifest["archive_sha256"]:
        raise CompactError("Arşiv SHA-256 manifestle uyuşmuyor")
    return manifest


# --- JSONL.GZ ---------------------------------------------------------------


def _iter_lines(path: Path, max_bytes: int) -> Iterator[bytes]:
    total = 0
    try:
        with gzip.open(path, "rb") as gz:
            while line := gz.readline(MAX_LINE_BYTES + 1):
                total += len(line)
                if total > max_bytes:
                    raise CompactError(f"Açılan veri sınırı aşıldı ({max_bytes} bayt)")
                if len(line) > MAX_LINE_BYTES or not line.endswith(b"\n"):
                    raise CompactError("Satır 64 KiB sınırını aşıyor veya kesik")
                yield line
    except (OSError, EOFError, zlib.error) as exc:
        raise CompactError(f"gzip akışı bozuk: {exc}") from None


def _decode_record(line: bytes) -> dict:
    record = _strict_json(line)
    if not isinstance(record, dict):
        raise CompactError("JSONL kaydı nesne (dict) olmalı")
    return record


def create_jsonl_gz(target: Path, records: Iterable[dict]) -> dict:
    target = Path(target)
    _refuse_existing(target)
    tmp = _temp_in(target)
    try:
        count = total = 0
        digest = hashlib.sha256()
        with open(tmp, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
            for record in records:
                if not isinstance(record, Mapping):
                    raise TypeError(f"Kayıt dict olmalı, alınan: {type(record).__name__}")
                line = json.dumps(
                    dict(record), ensure_ascii=False, sort_keys=True,
                    separators=(",", ":"), allow_nan=False,
                ).encode("utf-8") + b"\n"
                if len(line) > MAX_LINE_BYTES:
                    raise CompactError(f"Kayıt {count} satırı 64 KiB sınırını aşıyor")
                total += len(line)
                if total > DEFAULT_MAX_UNCOMPRESSED:
                    raise CompactError("Toplam açılmış veri sınırı aşıldı")
                gz.write(line)
                digest.update(line)
                count += 1
        check = hashlib.sha256()
        seen = 0
        for line in _iter_lines(tmp, DEFAULT_MAX_UNCOMPRESSED):
            _decode_record(line)
            check.update(line)
            seen += 1
        if seen != count or check.hexdigest() != digest.hexdigest():
            raise CompactError("Geçici arşiv doğrulaması başarısız")
        fields = {"record_count": count, "uncompressed_bytes": total,
                  "uncompressed_sha256": digest.hexdigest()}
        return _finalize(target, tmp, "jsonl.gz", fields)
    finally:
        _unlink_quiet(tmp)


def iter_jsonl_gz(target: Path, max_uncompressed_bytes: int = DEFAULT_MAX_UNCOMPRESSED) -> Iterator[dict]:
    """Manifesti ve arşiv hash'ini hemen doğrular, sonra kayıtları akışla döndürür."""
    target = Path(target)
    if not _is_count(max_uncompressed_bytes):
        raise ValueError("max_uncompressed_bytes negatif olmayan tam sayı olmalı")
    manifest = _load_manifest(target, "jsonl.gz")
    count, total = manifest.get("record_count"), manifest.get("uncompressed_bytes")
    sha = manifest.get("uncompressed_sha256")
    if not (_is_count(count) and _is_count(total) and _is_sha256(sha)):
        raise CompactError("Manifest JSONL alanları eksik")
    if total > max_uncompressed_bytes:
        raise CompactError(f"Arşiv açılmış boyutu sınırı aşıyor ({total} > {max_uncompressed_bytes})")
    return _records(target, max_uncompressed_bytes, count, total, sha)


def _records(target: Path, max_bytes: int, count: int, total: int, sha: str) -> Iterator[dict]:
    digest = hashlib.sha256()
    seen = size = 0
    for line in _iter_lines(target, max_bytes):
        record = _decode_record(line)
        digest.update(line)
        seen += 1
        size += len(line)
        yield record
    if seen != count or size != total or digest.hexdigest() != sha:
        raise CompactError("Açılan içerik manifestle uyuşmuyor")


# --- ZIP --------------------------------------------------------------------


def _check_member_name(name: Any) -> str:
    if not isinstance(name, str) or not name or len(name) > 255:
        raise CompactError(f"Geçersiz üye adı: {name!r}")
    if "\\" in name or name.startswith("/") or ":" in name or any(ord(c) < 32 for c in name):
        raise CompactError(f"Mutlak, ters bölülü veya güvensiz üye adı: {name!r}")
    if any(part in ("", ".", "..") for part in name.split("/")):
        raise CompactError(f"Yol geçişli veya boş bölümlü üye adı: {name!r}")
    return name


def _check_zip_names(zf: zipfile.ZipFile, members: list) -> None:
    names = zf.namelist()
    if len(names) != len(set(names)):
        raise CompactError("ZIP içinde yinelenen üye adı var")
    if names != [entry["name"] for entry in members]:
        raise CompactError("ZIP üye listesi manifestle uyuşmuyor")
    for name in names:
        _check_member_name(name)


def _read_member(zf: zipfile.ZipFile, entry: dict, max_bytes: int, keep: bool) -> bytes:
    info = zf.getinfo(entry["name"])
    if info.file_size != entry["size"] or entry["size"] > max_bytes:
        raise CompactError(f"Üye boyutu uyuşmuyor veya sınırı aşıyor: {entry['name']}")
    digest = hashlib.sha256()
    data = bytearray()
    size = 0
    with zf.open(info) as fh:
        while chunk := fh.read(_CHUNK):
            size += len(chunk)
            if size > max_bytes:
                raise CompactError(f"Üye boyut sınırını aşıyor: {entry['name']}")
            digest.update(chunk)
            if keep:
                data += chunk
    if size != entry["size"] or digest.hexdigest() != entry["sha256"]:
        raise CompactError(f"Üye boyutu/SHA-256 manifestle uyuşmuyor: {entry['name']}")
    return bytes(data)


def create_zip(target: Path, documents: Mapping[str, Path]) -> dict:
    target = Path(target)
    _refuse_existing(target)
    names = [_check_member_name(name) for name in documents]
    if not names:
        raise CompactError("ZIP için en az bir belge gerekli")
    folded = [name.casefold() for name in names]
    if len(set(folded)) != len(folded):
        raise CompactError("Yinelenen (büyük/küçük harf duyarsız) üye adı")
    tmp = _temp_in(target)
    try:
        members = []
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for name in names:
                src = Path(documents[name])
                if not src.is_file():
                    raise FileNotFoundError(f"Kaynak dosya yok: {src}")
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                digest = hashlib.sha256()
                size = 0
                big = src.stat().st_size >= 2**31
                with open(src, "rb") as fh, zf.open(info, "w", force_zip64=big) as out:
                    while chunk := fh.read(_CHUNK):
                        digest.update(chunk)
                        size += len(chunk)
                        out.write(chunk)
                members.append({"name": name, "size": size, "sha256": digest.hexdigest()})
        with zipfile.ZipFile(tmp) as zf:
            _check_zip_names(zf, members)
            for entry in members:
                _read_member(zf, entry, entry["size"], keep=False)
        fields = {"member_count": len(members), "members": members,
                  "uncompressed_bytes": sum(entry["size"] for entry in members)}
        return _finalize(target, tmp, "zip", fields)
    finally:
        _unlink_quiet(tmp)


def read_zip_member(target: Path, member: str, max_bytes: int = DEFAULT_MAX_MEMBER) -> bytes:
    """Tek üyeyi arşivi çıkartmadan, boyut ve SHA-256 doğrulamasıyla okur."""
    target = Path(target)
    _check_member_name(member)
    if not _is_count(max_bytes):
        raise ValueError("max_bytes negatif olmayan tam sayı olmalı")
    manifest = _load_manifest(target, "zip")
    members = manifest.get("members")
    if (
        not isinstance(members, list)
        or manifest.get("member_count") != len(members)
        or not all(
            isinstance(e, dict) and isinstance(e.get("name"), str)
            and _is_count(e.get("size")) and _is_sha256(e.get("sha256"))
            for e in members
        )
    ):
        raise CompactError("Manifest ZIP üye listesi geçersiz")
    entry = next((e for e in members if e["name"] == member), None)
    if entry is None:
        raise KeyError(member)
    if entry["size"] > max_bytes:
        raise CompactError(f"Üye boyutu sınırı aşıyor ({entry['size']} > {max_bytes})")
    try:
        with zipfile.ZipFile(target) as zf:
            _check_zip_names(zf, members)
            return _read_member(zf, entry, max_bytes, keep=True)
    except (zipfile.BadZipFile, zlib.error, EOFError) as exc:
        raise CompactError(f"ZIP bozuk: {exc}") from None
