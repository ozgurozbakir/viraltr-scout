# ViralTR — Ana Şartname 1.0 durum ve eksiklik analizi

**Tarih:** 7 Kasım 2026, Europe/Istanbul  
**Hazırlayan:** Atlas (Codex)  
**Belge durumu:** REVIEW_REQUIRED — Nova değerlendirmesi ve ardından Özgür onayı bekleniyor.  
**Kapsam:** Analiz ve planlama; uygulama yetkisi verilmiş sayılmaz.  
**Proje kökü:** <proje-koku>

## 1. Sonuç

Scout ve Studio için anlamlı bir mevcut kod tabanı var; bütün sistemi sıfırdan yeniden yazmak gerekmiyor. Ancak yeni PC üzerindeki tam kurulum, üç çalışanın ortak GitHub görev/rapor döngüsü ve Compact Storage henüz tamamlanmış değil. Yerel protokol ve erişim kayıtları var; bunlar otomatik koordinasyon, kota veya yetki denetimi yerine geçmiyor.

Daily Scout'un yalnızca workflow tanımı değil, güncel başarılı çalışması da bu incelemede doğrulandı. Nova'nın ana depoyu okuyabildiği yeni ana şartnamede bildiriliyor; bu, henüz yayımlanmamış SYS-002 dosyalarının okunduğu veya Nova/Vega'nın yazabildiği anlamına gelmiyor.

Öncelik sırası önerisi: Nova'nın bu analizi değerlendirmesi → Özgür'ün kapsam onayı → bağımsız ortak erişimin tamamlanması → kalıcı yerel ortam ve güvenlik kapıları → Compact Storage → Goal Scout metadata araştırması. Medya üretimi sonraki aşamadır.

## 2. Ana referans, yöntem ve kanıt sınırları

Ana referans, Özgür'ün bu görevde verdiği **ViralTR — Ana Proje Tanımı ve Teknik Şartname, v1.0, 7 Kasım 2026** belgesidir. Önceki kısa planların yerine kapsamı bu belge belirler.

Kaynak dosya:
<kaynak-belge>

- Boyut: 44.719 bayt; SHA-256: `0cd803e1f93e259df1e1e9382d7136f228771656d602fe8a37b974dcbe3fdd08`.
- Yerel AGENTS.md, coordination protokolü/durumu, SYS-001/SYS-002, önceki raporlar, kaynak kodu, test dosyaları, docs/DECISIONS.md, docs/ROADMAP.md ve workflow tanımları okundu.
- GitHub salt okunur ağaç/ref/run/job/artifact metadata sorguları kullanıldı. Güncel main: `2b767c0e4e738190c56551076fbcce7642a61714`; şartnamedeki commit ile aynı. Yerel klasör Git klonu değil; bu inceleme tüm yerel dosyaların Git geçmişiyle birebir eşitliğini belgelemez.
- Paket kurulum metadata'sı, dosya boyutları ve disk alanı okundu. Gizli anahtar dosyaları ve ortam değişkenlerinin değerleri açılmadı.
- Kaynak kodu içe aktarılıp çalıştırılmadı. Test paketi, worker, zamanlayıcı, FFmpeg/Whisper veya üretim komutları bu aşamada yürütülmedi. Mevcut 40 testin önceki başarılı sonucu tarihsel kanıttır.
- Başlangıçta 83 küçük kaynak/belge/koordinasyon dosyasının SHA-256 envanteri araç oturumunda alındı. Büyük araç/ortam dizinleri için boyut toplandı; yeni bir tam proje kopyası veya arşiv oluşturulmadı.

Kanıt sınıfları:
- **Kod mevcut:** Uygulama dosyada görüldü; canlı entegrasyon başarısı anlamına gelmez.
- **Yerelde doğrulandı:** Mevcut dosya/paket/erişim kontrolü veya açıkça belirtilmiş önceki test kanıtı var.
- **Uçtan uca doğrulandı:** İlgili bileşenlerin aynı akışta sonucu gözlendi; yalnızca gözlenen dar kapsam için kullanılır.
- **Eksik:** İncelenen kaynaklarda gerekli uygulama bulunamadı.
- **Bildirilen / doğrulanmamış:** Şartnamede veya eski raporda sonuç var; bu oturumda bağımsız ham kanıt incelenmedi.

## 3. Şartnameyle izlenebilir karşılaştırma

| Şartname | Özellik | Gerçek durum / kanıt | Kalan iş |
|---|---|---|---|
| §1–2 | Beş modüllü, bağımsız yapı | Scout ve Studio kod mevcut; diğer üçü aynı olgunlukta değil | Modül sınırları ve arıza izolasyonu kabul testleri |
| §3 | PeerTube, Commons, Archive | collectors altında kod mevcut | Gerçek kaynak verisi, erişim ve doğruluk kontrolü; bu oturumda çağrılmadı |
| §3 | Bilibili, Douyin, Kuaishou | trends/collectors ve route ayrımı mevcut | Güncel platform erişimi ve çıktı kalitesi doğrulanmadı |
| §4 | Metadata ve yaklaşık deduplikasyon | models.py, dedupe.py mevcut | Görsel aynı-video tespiti değil; kaynak doğrulaması ayrı |
| §3–4, §20 | Lisans ve hak riski | license_gate.py, rights_gate.py mevcut | Hak kapısı sezgisel tarama; video/ses bazında doğrulanmış izin deposu değil |
| §4.3 | Kaynak arızası izolasyonu | pipeline.py:296/304 hata yakalama mevcut | Sağlık raporu trendlerde daha ayrıntılı; genel collector arızaları çoğunlukla konsol kaydı |
| §5 | 30/30/20/10/10 puanlama, 60/67/72 | scoring.py ve config.py:63 mevcut | Canlı örneklerle kalite kalibrasyonu; Goal Scout'a taşınmamalı |
| §5.1 | Araştırma ve medya eşiği ayrımı | Eksik | Şu an aynı bildirilen aday alt kümesi Studio'ya aktarılıyor |
| §5.2 | En çok iki YouTube sorgusu, kota durdurma | competition.py ve pipeline.py mevcut | Gerçek tüketim/başarısız çağrı muhasebesi ve kota kanıtı eksik |
| §6 | Daily Scout | Workflow + son 10 API kaydında success | İçerik kalitesi, bildirim teslimi ve zamanında çalışma ayrı |
| §6.2 | studio-queue metadata artifact | Son run'da artifact metadata'sı doğrulandı | Payload indirilmedi; içerik doğruluğu / yerel import uçtan uca değil |
| §6.3 | Watchdog | Şartname son bilinen durumu devre dışı bildiriyor | Güncel canlı otomasyon kimliği/durumu doğrulanmadı |
| §7 | Telegram bildirimleri | notifications/telegram.py mevcut; tek yönlü POST | Teslim ve çift yönlü onay döngüsü doğrulanmadı / uygulanmış görünmüyor |
| §8.1 | Studio kabul ve manifest | eligibility, runner, manifest mevcut | Kaynak bazında Özgür onayı, kota ve disk kapısı eksik |
| §8.2–8.4 | FFmpeg, Whisper, sahne, ön seçim | Kod mevcut; önceki sentetik FFmpeg kanıtı var | Ana venv'de faster-whisper ve yt-dlp yok; gerçek STT doğrulanmadı |
| §8.5, §9 | Türkçe semantik analiz / Channel DNA | semantic_openai.py ve bekleme durumları mevcut | API yapılandırması, maliyet, gerçek çıktı kalitesi doğrulanmadı |
| §10 | Özgün senaryo, TTS, taslak | production_* ve tts_openai.py mevcut | Gerçek API/üretim entegrasyonu bu PC'de doğrulanmadı |
| §10.4 | Genel renderer | 720×1280, libx264 varsayılanı doğrulandı | 1080×1920/GPU mevcut varsayılan değil |
| §10.5, §19.4 | İnceleme ve yayın kapısı | Uploader görülmedi; üretim sonucu draft_ready | Teknik REVIEW_REQUIRED ve ayrı yayın onayı modeli eksik |
| §11 | Mr. Bean pilotu | Şartnamede bildirilen özel üretim | Bu kökte MP4/manifest/izin ve Nova görüntüleme kanıtı bulunmadı |
| §12 | Goal Scout | Tasarım ve ilk aday tanımı var; modül/kayıt DB'si yok | Şema, 32 başlık listesi, kanıt ve ayrı puanlayıcı |
| §13 | Roller, klasörler, küçük görev/raporlar | AGENTS/CLAUDE/coordination ve JSON görevleri mevcut | state/ yok; çalışan görev hizmeti yok |
| §13.4 | Görev veri sözleşmesi | Temel alanlar ve geçmiş mevcut | Öncelik, açıklama, bağımlılık, test/hata/onay alanları standart değil |
| §13.5–13.6 | Gerçek bağımsız ortak döngü | SYS-001 yerel kanıt; SYS-002 paylaşım hazırlığı | Nova/Vega aynı yayımlanmış görev/rapordan test edilmeli |
| §15.2 | Aktif SQLite | candidates/trend_signals/studio_jobs mevcut | Goal şeması, uygun ek indeksler, şema sürümü/göç politikası yok |
| §15.2, §15.6 | GZIP/ZIP arşiv katmanı | Eksik | Akış/tek üye okuma, manifest, SHA-256, limitler ve test |
| §15.4 | Kota ve %20 rezerv | Yalnızca hedef/protokol | Yazım öncesi boyut ve eşzamanlı rezervasyon denetimi eksik |
| §15.5 | Dry-run temizlik, TTL, dosya sahipliği | Eksik | Kaynak/tek kopya/final koruması ve onaylı temizleme planı |
| §15.7 | Tutarlı yedek / geri yükleme | Eksik | SQLite backup, bütünlük, sıkıştırma ve haricî hedef testi |
| §16 | Küçük GitHub paylaşımı | SYS-002 altı dosyalık izin listesi hazırlanmış | Henüz yayımlanmadı; genel güvenli sync uygulaması yok |
| §17 | Yeni PC kurulumu | Temel venv/paketler ve yerel FFmpeg mevcut | Kalıcı Python, gh ve isteğe bağlı Studio ortamı tamamlanmadı |
| §18 | Maliyet yönetimi | Bazı iş/sorgu/token limitleri mevcut | Ön maliyet, harcama defteri, bütçe ve açık işlem onayı eksik |
| §19 | Yetki ve gizli bilgi koruması | Yazılı kurallar, .env ignore ve env kullanımı mevcut | Teknik yetki doğrulama, kapsamlı secret redaksiyonu / yayın koruması eksik |
| §20–21 | Kalite ve operasyon izleme | Testler, manifest hata listesi ve konsol özeti var | Ortak sağlık görünümü, metrikler, dönen log ve QC rapor sözleşmesi eksik |
| §22–27 | Kanıt, aşamalar ve başarı ölçütleri | Yeni şartname daha doğru kapsam sunuyor | Eski README/ROADMAP/STATUS iddiaları onaylı belgelerle uzlaştırılmalı |

## 4. Nova–Vega–Atlas koordinasyonunun ayrıntılı durumu

### SYS-001

Görev JSON'u mevcut, ayrıştırılabiliyor; sahibi Vega, durumu **REVIEW_REQUIRED**. Vega'nın yerel raporu ve Atlas'ın okuma/yazma/geri okuma incelemesi mevcut. Raporların birbirleri tarafından okunabilmesi dar kapsamlı yerel dosya alışverişini doğrular.

Bu; Nova'nın yerel erişimi, GitHub erişimi, otomatik tetikleme veya aynı görevi iki kez çalıştırmama garantisi değildir. Kullanıcı talimatına uygun olarak görev ve Vega raporu bu incelemede değiştirilmedi.

### SYS-002: üç ayrı erişim düzeyi

| Çalışan | Yerel klasör | GitHub ana depo | SYS-002 koordinasyon commit'i / yazma |
|---|---|---|---|
| Atlas | Dosyalar bu oturumda okundu; önceki geri okuma kanıtı var | Main ağacı ve run metadata'sı bu oturumda okundu | Dal yok; ortak commit okuması ve dış yazma yapılmadı |
| Vega | SYS-001 yerel raporu mevcut | Kendi Claude Code oturumundan sonuç yerel kayıtta yok | vega_read / vega_write NOT_TESTED |
| Nova | Doğrulanmış bağımsız yerel erişim yok | Yeni şartname §14/22 bağımsız main README okumasını başarılı bildiriyor | Dal yok; altı dosyanın okuması ve yazma doğrulanmadı |

**Belge/kayıt farkı:** SYS-002 JSON'undaki nova_read hâlâ NOT_TESTED; yeni şartname ise Nova'nın genel depo okumasını başarılı bildiriyor. Bu iki bilgi, “ana depo erişimi” ve “ortak koordinasyon dosyaları testi” ayrılırsa çelişmeden kaydedilebilir. Ana şartnamedeki yeni bildirim yok sayılmamalı; fakat ham araç çıktısı/oturum kaydı gelmeden aynı görev ve raporun okunduğu ileri sürülmemeli. Görev şemasına ileride repository_read ile coordination_read ayrımı önerilir. Bu aşamada görev dosyası değiştirilmedi.

Güncel uzak ağaç sorgusunda AGENTS.md/coordination dosyaları yok; coordination/ önekli uzak dal listesi boş. Yerel SYS-002:
- IN_PROGRESS, phase AWAITING_PUBLICATION_APPROVAL;
- publication.approval PENDING, published_commit null;
- Nova/Vega okuma/yazma alanları ayrı; hiçbirinin koordinasyon testi tamamlandı olarak işaretli değil;
- Altı dosyalık paylaşım hazırlığı var; dal veya commit henüz oluşturulmamış.

**Eksik teknik koordinasyon bileşenleri:** JSON schema ve durum geçişi denetimi; atomik claim/lease ve çökme sonrası kurtarma; yeniden teslimde idempotency; görev sürümü/expected SHA kontrolü; ayrı ajan raporları için yazma politikası; güvenilir kullanıcı onayının göreve bağlanması; sync receipt/cursor; çevrimdışı bekleyen görev politikası. Metin protokolü var; bu işlevleri çalıştıran koordinatör yok.

Yerel klasörde approvals/README.md var; gerçek onay kaydı yok. state/ yok. Görev metninin shell yetkisi vermediği yazılı; bunu teknik olarak sınırlayan görev çalıştırıcı henüz yok.

## 5. Daily Scout ve çalışan sistemi koruma

[Son çalışma 42366944069](https://github.com/ozgurozbakir/viraltr-scout/actions/runs/42366944069):
- event schedule; status completed; conclusion success.
- Başlangıç: 7 Kasım 2026 **14:09:00 Türkiye saati**; son güncelleme 14:09:32.
- main SHA: 2b767c0e4e738190c56551076fbcce7642a61714.
- scout job ve “Run ViralTR Scout” / “Upload Studio queue” adımları success.
- Son sorgulanan 10 run kaydı (29 Ekim–7 Kasım) Daily Scout ve success. Bu, bütün 117 run'ın başarılı olduğu anlamına gelmez.

Son artifact: studio-queue, ID 13571689590, **1.092 bayt**, expired=false; oluşturulma 7 Kasım 14:09:29, sona erme 14 Kasım 14:09:29 Türkiye saati. Artifact indirilmedi; aday sayısı, lisans doğruluğu, Telegram teslimi ve yerel Studio importu çıkarılamaz.

Workflow 07:23 Europe/Istanbul olarak tanımlı olmasına rağmen görülen son run 14:09'da başlamış: **6 saat 46 dakika fark** var. Sebep bu analizde belirlenmedi; GitHub gecikmesi veya başka bir neden diye kesinleştirilmedi. Yerel zamanlayıcının 08:00'de “en son başarılı run”ı alması aynı günün verisini garanti etmez. İleride feed/run tazelik kontrolü gerekir; çalışan workflow şimdi değiştirilmemeli.

Run listesi için ilk workflow-özel endpoint bağlantı doğrulayıcısından HTTP 400 aldı; depo genelindeki actions/runs GET'i ve son run/job/artifact metadata sorguları başarılı oldu. İlk sorgu hatası çalışan Scout'un başarısızlığı sayılmadı.

Watchdog'un son bilinen kapalı durumu şartnameye dayanır. Yerel Codex automations incelemesinde eşleşen kayıt ve mevcut Windows görev sorgusunda ViralTR/Scout/Watchdog eşleşmesi bulunmadı. Bu, başka bir hesapta veya başka adla otomasyon bulunmadığını kanıtlamaz. Etkinleştirme/tetikleme yapılmadı.

## 6. Compact Storage: ne var, ne yok?

Mevcut SQLiteStore aktif Scout/Studio kayıtlarını tutuyor. Üç tablo ve (source, external_id) birincil anahtarları var. INSERT OR IGNORE, aynı adayın Studio'ya tekrar eklenmesini azaltıyor. Status koşullu UPDATE ile Studio işi claim etme mekanizması da var. Bunlar değerlidir; ancak **genel JSON koordinasyon görevleri için kilit** veya **tam Compact Storage** değildir.

İncelenen src/tests içinde GZIP/ZIP okuma katmanı, SQLite backup/integrity_check döngüsü, disk kotası/rezerv kontrolü, arşiv manifesti/SHA-256, TTL/sahiplik kataloğu, dönen log veya dry-run temizlik uygulaması bulunmadı. goal-scout/data, archive, cache dizinleri ve Goal Scout tablosu yok. Çalışan DB veya video dosyası incelenen proje kökü altında yok; bu bir ilk kurulum için beklenen durumdur, bilgisayar genelinde hiç olmadığı iddiası değildir.

### Onay sonrası önerilen küçük bileşenler

| Bileşen | Önerilen davranış | Kabul kanıtı |
|---|---|---|
| Aktif veri | Ayrı goal DB; kaynak/kanıt kayıtları, sürüm ve gerekli indeksler | Sentetik ekleme/arama; belirsiz alanlar null/UNVERIFIED |
| Geçmiş | Değişmez, küçük parçalara bölünmüş JSONL.GZ | Tüm dosyayı RAM'e almadan ID arama; gerçek sıkıştırma oranı |
| Belge arşivi | ZIP üyelerini tek tek okuma | Tam çıkarma olmadan üye okuma; yol ve açılan boyut sınırı |
| Manifest | ID, tarih, sürüm, kayıt listesi, SHA-256, oluşturan görev | Bozuk içerik ve eksik arşiv testinin başarısız olması |
| Kota | Hedef klasör + boş disk rezervi + eşzamanlı rezervasyon | Sınır aşımında yeni yazıma izin vermeme; korunan veriyi silmeme |
| Temizlik | Sahip görev, TTL, son kullanım, koruma sınıfı | Yalnızca dry-run listesi; silme ayrı onay |
| Yedek | sqlite3 backup, bütünlük kontrolü, sıkıştırma, ayrı hedef | Yeni geçici DB'ye geri yükleme ve kayıt doğrulaması |

GZIP rastgele kayıt erişimi kendiliğinden sağlamaz; ID için akış taraması veya ayrı küçük indeks/parçalama gerekir. ZIP dosyasını tamamen çıkartmak gerekmez. MP4 tekrar ZIP'lenerek anlamlı kazanç beklenmez. Sıkıştırma oranları henüz ölçülmedi; tasarruf yüzdesi iddia edilmiyor.

**Kota kararı açık:** Şartname 5 GB/2 GB başlangıç hedefi diyor; AGENTS.md 5 GiB/2 GiB diyor. Birimler ve kesin tavanlar Nova/Özgür tarafından netleştirilmeli. %20 boş alan hedefi şu anda sağlanıyor; bunun yazılı olması uygulanmış kota anlamına gelmiyor.

**Yedek kararı açık:** Haricî hedef, sıklık, günlük/haftalık kopya sayısı, boyut üst sınırı ve şifreleme ihtiyacı seçilmemiş. Aynı SSD'de sıkıştırılmış kopya donanım arızasına karşı yeterli değildir. GitHub Actions cache verinin kullanılabilirliğini destekler; ayrı, geri yüklemesi sınanmış proje yedeği yerine geçmez.

## 7. Yeni PC: ölçülen durum ve düşük kaynak bütçesi

Ölçüm zamanı: 7 Kasım 2026, 20:08:23 +03:00. Mantıksal dosya boyutlarıdır; NTFS fiziksel tahsisi veya bu oturumun RAM/VRAM tepe kullanımı ölçülmedi.

| Ölçüm | Sonuç |
|---|---:|
| C: kapasite | 476,20 GiB |
| C: boş | 387,48 GiB (%81,37) |
| Proje kökü toplamı | 472,50 MiB |
| Ana .venv | 28,95 MiB |
| tools/ | 313,97 MiB |
| İç içe eski ortamı barındıran viraltr-scout/ | 129,09 MiB |
| Proje koordinasyon dosyaları (yeni analiz öncesi) | 20.595 bayt |
| Proje dışındaki work/downloads/ffmpeg.zip | 114.768.076 bayt |
| Önceden üretilmiş work/synthetic-vertical.mp4 | 272.390 bayt |

Python 3.12.14, viraltr-scout 0.6.0, httpx 0.28.1 ve pytest 8.4.2 ana .venv metadata'sında mevcut. Taban yorumlayıcı Codex'in yönetilen cache dizinine bağlı; bağımsız kalıcı Python kurulumuna geçiş yapılmamış.

Ana .venv'de faster-whisper ve yt-dlp yok. gh, claude, ffmpeg ve ffprobe bu komut oturumunun PATH'inde bulunmadı; FFmpeg araçlarının proje tools/ altında bulunduğu önceki kurulumda doğrulanmış ve dosyaları mevcut. Test sarmalayıcısı PATH'i yalnızca kendi sürecinde ayarlıyor; diğer worker'lar bunu otomatik miras almaz. Claude Code'un kurulu olduğu Özgür tarafından bildirilmiş ve Vega yerel raporu mevcut; PATH sonucu uygulamanın bilgisayarda bulunmadığı anlamına gelmez.

Önceki kurulum raporunda 40 pytest testinin geçtiği, CPU ile sentetik 1080×1920 video üretildiği ve NVENC/sürücü uyumsuzluğu kaydedilmiş. Şimdi statik olarak 40 test fonksiyonu sayıldı; yeniden çalıştırılmadı. Bu sonuçlar gerçek transkripsiyon, API, lisanslı üretim ve tüm Scout→Studio hattı için kabul testi değildir.

Düşük kaynak açısından iki mevcut büyüme kalemi: kullanılmayan iç içe ortam ve FFmpeg kurulum ZIP'i. Silinmediler. Herhangi bir temizlik ancak bağımlılık/tek-kopya denetimi ve onaylı dry-run sonrasında değerlendirilmeli. tools/ boyutunu olduğu gibi “gereksiz dosya” saymak doğru değildir.

## 8. Öncelikli eksikler ve statik davranış bulguları

Aşağıdakiler kod okumasına dayanır; bu incelemede tetiklenip yeniden üretilmedi.

| Öncelik | Bulgu ve etkisi | Kanıt |
|---|---|---|
| P0 | Araştırma kaydı ve medya indirme izni ayrı değil. PASS kontrollerinden sonra doğrudan indirme var; kaynak bazlı Özgür onayı/disk/bütçe kapısı yok. | studio/eligibility.py:24; runner.py:33/56 |
| P0 | --no-produce indirmeyi kapatmıyor; --no-sync yalnızca uzak feed alımını kapatıyor. Mevcut kuyruğu yine işleyebilirler. | auto_cli.py:89–161 |
| P0 | --plan-only ücretsiz/çevrimdışı analiz modu değil: model planner çağrısı bayrak kontrolünden önce. | production_cli.py:68–75 |
| P0 | Aynı görev üzerinde bağımsız ortak erişim ve teknik çakışma koruması eksik. Nonce veya doğru cümle tek başına kimlik/yetki kanıtı değil. | coordination/README; SYS-002 |
| P0 | Compact Storage güvenlik kapıları ve geri yüklemesi doğrulanmış yedek yok. | src/tests taraması; storage/sqlite.py |
| P1 | Worker aday claim ettikten sonra runner/Whisper kurulumunu try dışı yapıyor. Eksik bağımlılık/model başlangıç hatası processing durumunda iş bırakabilir; lease/recovery görülmedi. | auto_cli.py:103–130; storage/sqlite.py:195 |
| P1 | Üretimde sadece dosyanın varlığı ve boyutu >0 ise atlama var; bu, tamamlanmış ve sağlam render kanıtı değil. Sonuç draft_ready, teknik REVIEW_REQUIRED kaydı değil. | auto_cli.py:191–193; production_cli.py:108 |
| P1 | Bildirim listesi varsayılan ilk 3 ile kesiliyor ve aynı liste Studio feed'e gidiyor. “Bütün 60+ adaylar kuyruğa giriyor” ifadesi doğru değil. | config.py:62; pipeline.py:144–148/170 |
| P1 | Başarısız veya yarıda kesilen YouTube analizindeki çağrılar summary'ye eksik yansıyabilir; sonuç döndükten sonra sayılıyor. | competition.py:38–58; pipeline.py:112–122 |
| P1 | stdout'a HTTP hata metni yazılıyor; sorgu URL'sinde API key var. URL içeren hata metninde anahtarın sızması mümkün; maskeleme doğrulanmalı. Gerçek sızıntı gözlenmedi. | competition.py key parametreleri; pipeline.py:118–120 |
| P1 | Log yalnızca append ediliyor; inbox her run için yeni metadata kopyası tutuyor. Retention/rotation yok. | Run-ViralTR-Auto.ps1; bridge.py:105–107 |
| P1 | Sync en son başarılı run'ı seçiyor; aynı gün/tazelik garantisi yok. Bugünkü saat farkı 08:00 yerel plan varsayımını zayıflatıyor. | bridge.py:156; Setup-ViralTR-Daily.ps1 |
| P1 | .gitignore yeni goal DB/cache/arşiv/tools ve genel büyük medya kurallarını kapsamıyor. Şu an Git kökü yok; gelecekte bütün klasörü eklemek riskli. | .gitignore; SYS-002 allowlist |
| P2 | Statik ROADMAP semantik sağlayıcı/render'ı bekleyen iş gösterirken uygulama dosyaları mevcut. Başlık/sürüm ve “tamamlandı” kanıt türleri dağınık. | docs/ROADMAP.md; README; pyproject.toml |
| P2 | Genel video ve futbol profilleri farklı; 1080×1920 sentetik test genel renderer varsayılanını değiştirmiyor. | render.py:16–17/83; şartname §10–12 |

Mevcut güçlü yanlar korunmalı: kaynak hata izolasyonu, ayrı trend tabloları, iki PASS şartı, atomik manifest yazımı (geçici dosya + os.replace), SQLite idempotent enqueue, koşullu claim UPDATE, semantik sağlayıcı yokken sonucu saklama, sınırlı iş sayısı, modelin worker içinde yeniden kullanılması ve çıktıların otomatik yayımlanmaması.

Studio işi claim mekanizmasını genel koordinasyon kilidi yokmuş gibi küçümsememek gerekir; tersine, mevcut SQLite mekanizmasını JSON görevleri veya makineler arası kilit için tamamlanmış saymak da yanlış olur.

## 9. Goal Scout ve pilot üretim ayrımı

Goal Scout'un 1999–2026 kapsamı, 30/25/20/15/10 değerlendirmesi ve 20–45 saniye hedefi tasarım düzeyinde. Gol veri modeli, kayıt doğrulayıcı, araştırma işleyicisi ve ayrı sorgu indeksleri uygulanmamış. 32 araştırma başlığının dağılımı şartnamede var, tam 32 maddelik veri dosyası bu kökte yok. Başlıklar 32 doğrulanmış gol olarak sayılmamalı. Bugünden sonraki maçlar gerçekleşmiş olay gibi kaydedilmemeli.

İlk Mert Müldür adayı bu incelemede araştırılmadı. Lisans ve görüntü/ses hakları doğrulaması yapılmadı; kaynak indirilmedi.

Mr. Bean pilotunun 32,48 saniye/1080×1920 ve REVIEW_REQUIRED bilgisi şartnamedeki ayrı üretim bildirimidir. Bu kökte final dosyası veya hak kanıtı görülmedi; proje dışındaki 20 saniyelik sentetik test bu pilotun kanıtı değildir. Genel renderer kaynak sesini almıyor; Türkçe TTS sesini kullanıyor. Bu yüzden kaynak sesi korunmuş özel pilot ile standart Studio davranışı eşitlenmemeli. Pilot şu anda yeniden üretilmeyecek veya telif sonucu verilmiş sayılmayacak.

## 10. Maliyet, güvenlik ve kalite kontrolü

Kodda iki YouTube sorgusu, aday/iş sayısı ve bazı model çıktı token tavanları var. Bu sınırlar harcama defteri değildir: maliyet tahmini, gerçek input/output token/TTS karakter maliyeti, başarısız çağrı muhasebesi, günlük/aylık üst sınır ve onay kapsamı birbirine bağlanmamış.

Ücretsiz/yerel çözüm tercihi ve az dosya kuralı AGENTS/CLAUDE yönergelerinde var. Bunları teknik olarak uygulayan depolama/çalıştırıcı henüz yok. Sağlayıcı model adlarının erişilebilirliği bu aşamada API çağrısıyla veya fiyat araştırmasıyla sınanmadı.

Hak kapısı metadatanın ve risk anahtar sözcüklerinin ön değerlendirmesidir. capture_license_evidence kaynak alanlarını zaman damgasıyla kaydeder; bağımsız video bazlı izin sözleşmesi veya değişmez kanıt arşivi değildir. Üçüncü kişi/görüntü/ses hakları ve editoryal inceleme ayrı kalmalı.

QC listeleri şartnamede kapsamlı; mevcut testler bu kaliteyi otomatik garanti etmiyor. Siyah kare, ses/senkron, altyazı güvenli alanı, hedef süre ve Nova editoryal incelemesi için standart çıktı raporu ve yayın öncesi zorunlu kapı bulunmadı. Uploader bulunmaması hedefle uyumlu; bundan tam yayın onay sisteminin tamamlandığı sonucu çıkmaz.

## 11. Yalnızca plan: önerilen çalışma paketleri ve kabul kapıları

Bu tablo görevlendirme/çalıştırma talimatı değildir. Nova değerlendirmesi ve Özgür'ün açık kapsam onayı gelmeden uygulanmayacak.

| Sıra | Önerilen paket / sorumlu | Somut kabul ölçütü | Bağımlılık |
|---|---|---|---|
| A0 | Bu analizin Nova incelemesi; karar sahibi Özgür | Aşağıdaki açık kararlar yazılı değerlendirilir; uygulama kapsamı onaylanır | Şimdi beklenen aşama |
| A1 | SYS-002 ortak okuma; Atlas koordinasyon, Nova/Vega kendi testleri | Onaylı altı metin dosyası gerçek dala yayımlanır; iki çalışan aynı sabit commit'ten rolüne ait kontrol değeri, rapor ve durum kanıtı döndürür | A0 + ayrıca GitHub yayım onayı |
| A2 | Ayrı yazma/geri okuma; Nova/Vega, Atlas kontrol | Ayrı ACK dosyaları ve yeni commit SHA'ları; diğer çalışan geri okur; main/iş akışı korunur | İlgili kişinin A1 okuması + ayrı yazma onayı |
| A3 | Yerel kalıcı temel; Atlas/Vega | Mevcut proje yolu korunur; sürüm kaynağı ve bağımsız Python belgelenir; araç yolu tutarlı; kopya ortam üretilmez | A0; onaylı kurulum kapsamı |
| A4 | Görev sözleşmesi ve yetki; Atlas/Vega | Şema/durum geçişi, expected revision, tek claim, tekrar teslim, yarıda kalan iş ve güvenilir onay testleri | A1–A3 |
| A5 | Compact Storage; Vega uygulama, Atlas inceleme | Sentetik SQLite arama, akış GZIP/tek ZIP üyesi, gerçek oran/bozulma, kota, yalnızca dry-run temizlik, yedekten geri yükleme | A3–A4; kota/haricî hedef kararı |
| A6 | Goal Scout metadata; Nova araştırma, Vega/Atlas altyapı | 32 başlık ayrı; doğrulanmamış alanlar işaretli; kaynak/izin kanıtı ve ayrı puanlayıcı; indirme yok | A4–A5 |
| A7 | İleride medya pilotu / performans | Hak, bütçe, teknik/editoryal QC ve Özgür onayı ayrı; üretim öncesi özel kapsam | Bu aşamada kapalı |

Compact testlerin üretim verisiyle yapılması önerilmez. Disk doldurma veya büyük dosya üretme yerine sınırlı sentetik fixture ve sahte boş-alan sağlayıcısı kullanılabilir. Haricî yedeğin gerçek geri yüklemesi küçük test verisiyle ayrıca doğrulanmalı. Aynı çalışan test yazıp sonucu üretse dahi kritik entegrasyonlarda diğer çalışanın incelemesi gereklidir.

## 12. Nova'nın değerlendirmesi için açık kararlar

1. Şartnamedeki Nova main README okumasının kaynak/oturum kanıtı paylaşılabilir mi? Genel depo okuması ile koordinasyon okuması ayrı alanlar olsun mu?
2. Altı dosyalık ayrı dal planı yeterli mi? Bu analiz raporu paylaşılacaksa mevcut SYS-002 izin listesine kendiliğinden eklenmemeli; kapsam ayrı onaylanmalı.
3. Koordinasyonda ilk sürüm tek yetkili yazıcı + diğerlerinin ayrı raporu modeli mi kullanacak, yoksa çok-yazıcılı revizyon/claim mi gerekecek?
4. Görev, teknik inceleme, medya indirme, API harcaması ve yayın onayı hangi ayrı kayıtlarda tutulacak?
5. 60+ araştırma, 67+ medya önceliği ayrımı kabul ediliyor mu? Bildirim ilk-3 sınırı kuyruğu da sınırlamalı mı?
6. Kotalar GB mı GiB mı; başlangıç hedefi mi zorunlu tavan mı? %20 rezerv ve geçici dosya ömrü nasıl onaylanacak?
7. Haricî yedek hedefi neresi; saklama ve geri yükleme kanıtı ne olacak?
8. Günlük/iş başı maliyet sınırı nasıl belirlenecek; harcama defteri hangi küçük formatta tutulacak?
9. Geciken Daily Scout için veri tazeliği gereksinimi nedir? Çalışan workflow'a dokunmadan yerel köprüde nasıl ele alınmalı?
10. Eski README/ROADMAP/STATUS hangi onaylı görevle uzlaştırılacak? Yeni rapor mevcut görev durumlarını değiştirmeden referans alınmalı.

Nova değerlendirmesi ve Özgür onayı **bekleniyor**. Bu rapor onay kaydı değildir. Önceden hazırlanmış SYS-002 paylaşım planı hâlâ bekliyor; kullanıcının son “yalnızca analiz ve planlama” talimatı herhangi bir dış yazımı veya kurulumu yetkilendirmiyor.

## 13. Bu incelemenin değişiklik ve doğrulama kaydı

Yalnızca bu analiz raporu koordinasyon raporları altına eklendi. Kaynak kodu, mevcut görev JSON'ları, STATUS/README, onay kayıtları, SYS-001/SYS-002 raporları, workflow ve zamanlayıcılar değiştirilmedi. Yeni hizmet, paket, Git deposu, arşiv, indirme, video veya otomasyon oluşturulmadı; GitHub'a yazılmadı.

İnceleme çıktısı tek küçük Markdown raporudur; şartname veya proje ikinci kez kopyalanmadı. Başlangıç envanteri araç oturumunda tutuldu; kalıcı büyük envanter dosyası oluşturulmadı.

Son yerel doğrulama: BAŞARILI. Başlangıçtaki 83 küçük kaynak/belge/koordinasyon dosyasının SHA-256 değerleri aynı; beklenmeyen yeni dosya yok. SYS-001 REVIEW_REQUIRED, SYS-002 IN_PROGRESS, publication.approval PENDING ve published_commit null olarak korundu. Her iki görev JSON'u yeniden ayrıştırıldı. Yeni raporun 13 ana bölümü mevcut ve boyutu 64 KiB altında. Bu doğrulama uygulama/test paketi yürütmesi değildir; mevcut durumun korunması ve rapor kaydının kontrolüdür.

