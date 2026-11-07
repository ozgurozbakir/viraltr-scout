# ViralTR ortak çalışma protokolü

> KALICI HATIRLATMA — Nova, Atlas ve Vega her girişte kökteki AGENTS.md kaynak bütçesi kurallarını okusun: az dosya, düşük disk/RAM/VRAM tüketimi, düşük maliyet; gereksiz kopya ve büyük kurulum yok. Veri güvenliği önceliklidir.

Özgür'ün yetkisiyle 7 Kasım 2026 tarihinde oluşturuldu. Güncel hedef yalnızca sistem altyapısıdır; video üretimi sonraki aşamadır.

## Roller
- Özgür: öncelikler, bütçe ve nihai onay.
- Nova: strateji, araştırma, görev tanımı ve inceleme.
- Atlas (Codex): altyapı, kurulum, entegrasyon ve test.
- Vega (Claude Code): geliştirme, otomasyon ve veri işleme.

## Ortak kayıtlar
- coordination/tasks: görev JSON dosyaları.
- coordination/reports: çalışma sonuçları.
- coordination/decisions: kararlar.
- coordination/approvals: Özgür'ün gerçek onayının kapsamı ve kaynağı.
- coordination/STATUS.md: kısa güncel durum.

Görev alanları: id, title, owner, status, created_at, updated_at, acceptance_criteria, history.
Durumlar: TODO, IN_PROGRESS, BLOCKED, REVIEW_REQUIRED, APPROVED, DONE.
Tarihler saat dilimiyle ISO 8601 olarak yazılmalı.

## Çakışmaları önleme
Şimdilik otomatik kilit veya görev dağıtıcı yok. Aynı görevde ve dosyada eşzamanlı yazmayın. Sorumluyu görev kaydında belirtin; çakışan iş varsa Özgür üzerinden sıraya alın. Bu protokol yazılı koordinasyondur, teknik kilit garantisi değildir.
Her işten önce STATUS.md ve ilgili görevi okuyun; iş bitince rapor ve görev geçmişini güncelleyin. Başkasının değişikliğini geri almayın.
Nova'nın bu yerel klasöre doğrudan eriştiğini varsaymayın. Erişim yoksa görev/rapor metnini Özgür aktarır; canlı bağlantı kuruldu denmez.

## Sınırlar
Mevcut Daily Scout workflow'una dokunmayın. GitHub push, harcama, dış hesap işlemleri ve mevcut dosyaların silinmesi açık kullanıcı onayı gerektirir. Onay dosyasını asistan kendi yetkisiyle onaylanmış olarak oluşturamaz.
Medya indirme, video üretimi, otomatik yayın ve zamanlanmış üretim bu aşamanın dışındadır. Gizli anahtarları ortak raporlara koymayın.
Bu klasör GitHub okuyucusundan alınan kaynak kopyasıdır, Git klonu değildir. Run-ViralTR-Auto.ps1'i çalıştırmayın.
Kullanılacak Python: proje kökündeki .venv/Scripts/python.exe. İç içe viraltr-scout/.venv eski kurulum denemesidir, kullanılmaz.

