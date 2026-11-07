# ViralTR ortak çalışma protokolü

> KALICI HATIRLATMA — Atlas ve Vega her girişte kökteki AGENTS.md kaynak bütçesi kurallarını okusun: az dosya, düşük disk/RAM/VRAM tüketimi, düşük maliyet; gereksiz kopya ve büyük kurulum yok. Veri güvenliği önceliklidir.

Özgür'ün yetkisiyle 7 Kasım 2026 tarihinde oluşturuldu. Güncel GOAL-001 hedefi Goal Scout modülü, doğrulanmış gol havuzu ve özgün grafiklerle ilk yerel Shorts taslağıdır. Aktif ortaklar Atlas ve Vega'dır; Nova'ya prompt gönderme veya Nova onayı bekleme bağımlılığı kaldırılmıştır.

## Roller
- Özgür: öncelikler, bütçe ve nihai onay.
- Nova: önceki referanslarda yer alan rol; bu aşamada görev, yanıt veya onay bağımlılığı yok.
- Atlas (Codex): altyapı, kurulum, entegrasyon ve test.
- Vega (Claude Code): geliştirme, otomasyon ve veri işleme.

## Ortak kayıtlar
- coordination/tasks: görev JSON dosyaları.
- coordination/reports: çalışma sonuçları.
- coordination/decisions: kararlar.
- coordination/approvals: Özgür'ün gerçek onayının kapsamı ve kaynağı.
- coordination/STATUS.md: kısa güncel durum.
- coordination/messages: her anlamlı işlem için küçük JSONL mesaj kaydı; ayrıntılar messages/README.md içinde.

Görev alanları: id, title, owner, status, created_at, updated_at, acceptance_criteria, history.
Durumlar: TODO, IN_PROGRESS, BLOCKED, REVIEW_REQUIRED, APPROVED, DONE.
Tarihler saat dilimiyle ISO 8601 olarak yazılmalı.

## Çakışmaları önleme
Yerel TaskStore API'sini kullanan görev/mesaj yazımları OS kilidi ve beklenen revizyonla korunur. Bu kilit kaynak kod dosyalarına, elle yazımlara veya farklı bilgisayarlara uygulanmaz. Her görevin tek yazıcısı ve ayrı inceleyicisi vardır; kaynak dosyaya eşzamanlı yazmayın. Sürekli çalışan görev dağıtıcı kurulmuş sayılmaz.
Her işten önce STATUS.md ve ilgili görevi okuyun; iş bitince rapor ve görev geçmişini güncelleyin. Başkasının değişikliğini geri almayın.
Atlas ve Vega ortak görev/rapor dosyalarını kullanır; bir ajan uygularken diğeri ayrı raporla inceler. Özgür'den ajanlar arasında rutin mesaj taşıması beklenmez. Mevcut Claude Code oturumuna doğrudan görev iletimi denenmiştir; sürekli otomatik takip veya teknik kilit kurulmuş sayılmaz. Nova'nın test edilmemiş erişimi başarılı ilan edilmez; artık iş akışını bekletmez.

## Sınırlar
Mevcut Daily Scout workflow'una dokunmayın. GitHub push, harcama, dış hesap işlemleri ve mevcut dosyaların silinmesi açık kullanıcı onayı gerektirir. Onay dosyasını asistan kendi yetkisiyle onaylanmış olarak oluşturamaz.
GOAL-001 kapsamında yerel özgün grafik/animasyonlu video taslağı yetkilidir. İzni doğrulanmamış maç görüntüsü indirme/kullanma, otomatik yayın ve zamanlanmış üretim yetkisi yoktur. Gizli anahtarları ortak raporlara koymayın.
Bu klasör GitHub okuyucusundan alınan kaynak kopyasıdır, Git klonu değildir. Run-ViralTR-Auto.ps1'i çalıştırmayın.
Kullanılacak Python: proje kökündeki .venv/Scripts/python.exe. İç içe viraltr-scout/.venv eski kurulum denemesidir, kullanılmaz.


## Periyodik mesaj kontrolü

Atlas uygulama heartbeat kaydı: viraltr-atlas-mesaj-kutusu-10-dakika, ACTIVE, 10 dakika. Bu kayıt Vega zamanlayıcısını kurmaz. Aktif iş varken yeni mesaj taraması/görev alımı yapılmaz; sonuç messages ve submit/block ile kaydedilince kontrole dönülür. İlk otomatik koşum ayrıca doğrulanmalıdır. Otomatik kuyruk yalnızca TODO, doğru owner ve automation.enabled=true olan local_test/local_review türlerini kabul eder; normal geliştirme görevleri otomatik çalıştırılmaz. Veri alanı şablonu: automation={enabled:true,kind:local_review}. Boş kontroller log üretmez. Yerel dosyalar için bilgisayar ve uygulama açık olmalıdır.
