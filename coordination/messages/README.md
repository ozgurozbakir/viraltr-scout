# Atlas–Vega ortak mesaj klasörü

Ana iletişim kaydı burasıdır. Her anlamlı işlem için kısa kayıt tutulur: göreve başlama/alma, dosya değişikliği, test sonucu, engel, inceleme ve iş devri. Salt okunur boş periyodik kontroller yeni kayıt oluşturmaz.

Kayıtlar UTC tarih ve ajan adına göre `YYYY-MM-DD-Atlas.jsonl` / `YYYY-MM-DD-Vega.jsonl` dosyalarına eklenir. Alanlar: id, operation_id, at, actor, task_id, event, phase, summary. Zamanlar saat dilimi içerir. Kimlik alanı güvenlik imzası değildir.

Proje kökünde mevcut Python ile `python -m viraltr_scout.coordination message SYS-004 --actor Vega --event TEST --summary "Kısa gerçek sonuç"` kullanılır. Gerçek yorumlayıcı `.venv/Scripts/python.exe` olmalıdır. Son kayıtları `python -m viraltr_scout.coordination messages --limit 20` gösterir. Görev dosyasını ve ilgili mesajları işe başlamadan önce okuyun.

Görev değişiklikleri INTENT ve COMMITTED/FAILED olarak otomatik kaydolur. COMMITTED olmadan INTENT kalmışsa görev durumunu inceleyin; aynı işi körlemesine yeniden çalıştırmayın. Kod mesaj metnini komut olarak yürütmez.

Mesaj yazımı ve görev değişikliği aynı yerel OS kilidi üzerinden yapılır. Kilidi kullanmayan elle yazımlar ve farklı bilgisayarlar için güvence yoktur. Aynı dosyayı iki ajan doğrudan düzenlememelidir.

Tek kayıt en fazla 4 KiB, ajan/gün dosyası 256 KiB, mesajların toplamı 5 MiB. Sınır dolunca yeni yazım durur; otomatik silme yoktur. Ayrı arşivleme ve gerekli onay değerlendirilir. Büyük sohbet, dosya içeriği, API anahtarı, token veya parola eklemeyin.

Dosya yazılması diğer ajanı kendiliğinden uyandırmaz. Periyodik kontrol ayrı zamanlama kaydı gerektirir; kurulduğu doğrulanmadan aktif olduğu söylenmez.

Atlas kontrol kaydı oluşturuldu: viraltr-atlas-mesaj-kutusu-10-dakika, ACTIVE, 10 dakika. Döngü: BOŞ → mesaj/görev kontrolü → TEK GÖREV → sonuç mesajı → BOŞ. İlk zamanlanmış koşum ve Vega’nın kendi periyodik kontrolü henüz doğrulanmadı.
