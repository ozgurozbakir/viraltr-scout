# SYS-004 — Vega raporu

- Görev: SYS-004 Compact Storage; sorumlu Vega; adopt revision 1→2 (koordinasyon API'si).
- Tarih: 2026-11-07T18:35Z (21:35+03:00)
- **Sonuç: REVIEW_REQUIRED** (Vega kendi işini onaylamaz). SYS-003 bağımsız incelemesi: **PASS**, bloklamayan bir bulgu ile.

## Değişen dosyalar
- `src/viraltr_scout/compact.py` — Atlas bulgusu uygulandı: manifestte `id` (32 küçük hex), `created_at` (UTC `YYYY-MM-DDTHH:MM:SSZ`), `version` (bool değil int), SHA-256 alanları (64 küçük hex) zorunlu; manifest ve JSONL kayıtlarında yinelenen anahtar ve NaN/Infinity reddi.
- `tests/test_compact.py` — 11 yeni vaka (kimlik/tarih/sürüm/hash alanları, duplicate-key ve NaN/Infinity, manifest ve kayıt düzeyinde). Mesaj kaydında yanlışlıkla 12 yazıldı; doğrusu 11.
- Başka kaynak, görev veya STATUS dosyası değişmedi.

## Gerçekten çalıştırılan testler (Vega, .venv/Scripts/python.exe)
- `pytest tests/test_compact.py` → hepsi geçti (37 vaka).
- `pytest tests/test_compact.py tests/test_coordination.py` → 62 passed, 1 skipped.
- Tam paket `pytest` → 102 passed, 1 skipped (Windows symlink yetkisi atlaması).

## İncelenen sınırlar — Compact Storage
GZIP akış okuma (64 KiB satır, açılan veri sınırı akış sırasında), ZIP tek üye okuma (çıkartmadan), manifest + arşiv SHA-256, bozulmuş arşiv/manifest, mevcut hedefin korunması (FileExistsError, os.link ile üzerine yazmama), güvensiz üye adları (mutlak, `..`, ters bölü, `:`, yinelenen) — testlerle kapsandı.

## SYS-003 bağımsız inceleme (Atlas dosyaları değiştirilmedi)
Uygun: görev JSON doğrulaması (duplicate-key/NaN/boyut/ID), revizyon çakışması, tek claim (4 süreç testi), OS süreç kilidi ve süreç ölümünde bırakılması, yanlış execution_id reddi, 8 KiB rapor sınırı, otomatik APPROVED/DONE yolu yok, INTENT/COMMITTED denetim kaydı.
Bulgu (messages'a yazıldı): `validate_task` `automation: null` değerini kabul ediyor; `ready()` içinde `task.get("automation", {}).get(...)` bu durumda AttributeError verir ve CLI yakalamaz. Öneri: null'u reddetmek veya `(task.get("automation") or {})`; test eklemek.
Gözlem: herhangi bir geçersiz görev dosyası `list()` üzerinden claim/adopt/ready'i durdurur (güvenli tarafta başarısızlık, bilinçli olabilir).

## Açık noktalar
- `os.link` sabit bağlantı gerektirir (FAT/exFAT desteklenmez).
- SHA doğrulaması ile yeniden açma arasında küçük TOCTOU penceresi; JSONL kayıtları son içerik hash kontrolünden önce akışla verilir.
- `read_zip_member` her çağrıda tüm arşivi akışla hash'ler (büyük ZIP'te yavaş).
- compact.py ~335 satır; güvenlik kontrolleri kısaltılmadı.
- `submit` API'si ayrıca `reports/SYS-004-<execution>-3.md` kısa raporunu üretir; ayrıntı bu dosyadadır.
