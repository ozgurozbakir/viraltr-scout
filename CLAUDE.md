# ViralTR – Claude Çalışma Kılavuzu

Bu repo (`ozgurozbakir/viraltr-scout`) ViralTR'nin SCOUT → STUDIO → PRODUCTION hattıdır (ileride PUBLISH).
Görevin sıfırdan tasarlamak değil; mevcut mimariyi, alınmış kararları ve çalışan parçaları koruyarak geliştirmek.

Hedef: **Kaynak video → anlayış → araştırma → özgün Türkçe hikâye → yeni video.**
ViralTR "yabancı videoyu Türkçeye çeviren kanal" değildir. Kaynak video yalnızca kanıt, görsel malzeme ve araştırma girdisidir.

## 1. Asla gevşetilmeyecek kurallar

- Viral / Scout puanı **hiçbir zaman** License Gate veya Rights Gate'i geçersiz kılamaz.
- **License Gate** — PASS: CC0, CC BY · REVIEW: Public Domain, belirsiz lisans · REJECT: CC BY-SA, CC BY-NC, CC BY-ND ve uygunluğu açıkça doğrulanmamış her lisans.
- **Rights Gate** — REVIEW veya BLOCKED: yükleyici gerçek sahip gibi görünmüyorsa, bilinmeyen müzik, TV logosu, film/dizi görüntüsü, spor yayını, sosyal medya watermark'ı, üçüncü taraf derlemesi, sahibi belirsiz içerik.
- Public availability ≠ reuse license. Permission ≠ garantili YouTube monetization. Üretim her zaman anlamlı biçimde dönüştürülmüş ve özgün olmalı.
- Çin platformları (Bilibili, Douyin, Kuaishou) doğrudan yeniden kullanım kaynağı değildir; trend intelligence'tır. Bilibili "no-reprint" → otomatik `TOPIC_ONLY`.
- `PERMISSION_C` izin alınmadan üretim hattına girmez. `TOPIC_ONLY` içerikte kaynak klip kullanılmaz; konu sıfırdan araştırılıp özgün video üretilebilir.
- Kaynak videonun sesi final içerikte kullanılmaz. Yaklaşım: kaynak görüntü + bizim anlatımımız.
- Otomatik yayın yok. Son aşama **REVIEW** (Approve / Reject / Revise). YouTube publish en son aşamadır.
- Spor yayın görüntüsü yüksek risklidir; otomatik yeniden kullanılamaz (bkz. §8).
- Secret'lar: OpenAI API key yerel Windows ortam değişkeninde, Telegram token/chat ID GitHub secrets'ta. **İsteme, loglama, koda yazma, commit etme.**
- OpenAI API'ye video veya ham ses gönderilmez; yalnızca transcript + scene/timestamp bilgisi. Transcription yerelde yapılır.

## 2. Sınıflar, puanlar ve eşikler (karıştırma)

**Kaynak sınıfları:** `LICENSED_B` (açık CC0/CC BY) · `PERMISSION_C` (sahip belli, izin gerekli) · `TOPIC_ONLY` (yalnızca konu sinyali).

**Scout final score ağırlıkları:** Virality/demand %30 · Türkiye içerik boşluğu %30 · Transformability %20 · Freshness %10 · Source confidence %10.

**Scout tier'ları:** 60+ `ADAY` · 67+ `GÜÇLÜ ADAY` · 72+ `FINALIST`. 60 eşiğine bilerek inildi; lisans/rights gate'i gevşetmek anlamına gelmez.

**CHANNEL_FIT_SCORE (0–100):** 60+ kanala uygun, edit/production planına ilerler. 60 altı `NOT_CHANNEL_FIT` olarak **saklanır, silinmez**. Scout score ile Channel Fit farklı şeylerdir (Scout 65 + Fit 85 değerli bir adaydır).

**Highlight'lar:** hedef süre 8–30 sn; skor 0–10 aralığında. Eski 0–1 aralığındaki sonuçlar normalize edilir.

## 3. Kanal DNA'sı

Ana eksenler: teknoloji ve mühendislik (sıra dışı makineler, üretim, robotlar, otomotiv, altyapı) · bilim ve doğa (fizik, deneyler, doğa olayları, hayvan davranışları, uzay, keşifler) · gerçek ve sıra dışı olaylar · insan becerisi ve gerçek hikâyeler.

Hedef duygu: "Bunu bilmiyordum." / "Bu nasıl mümkün?" / "Bu gerçekten olmuş mu?" / "Bunu daha önce hiç görmedim."

Düşük öncelik / kanal dışı: sıradan kurumsal röportaj, genel iş dünyası konuşması, klasik konferans konuşması, rutin haber, magazin, bağlamsız komedi, yalnızca başka videonun tekrarını gerektiren içerik.

**Hedef format:** 45–90 sn, 9:16 dikey, Türkçe. İlk 2–3 sn'de güçlü hook, intro yok, hızlı ve temiz kurgu, kaynaktan yalnızca gerekli görüntü, gerektiğinde grafik/yazı/ek görsel. Kaynağın anlatısı birebir tekrar edilmez.

## 4. Mimari (devir notuna göre — "hazır" demeden önce kodda doğrula)

- **Daily Scout:** GitHub Actions, 07:23 Europe/Istanbul, kaçan run'lar için watchdog. SQLite cache, Telegram özeti, rights-cleared adaylar `studio-feed.json` → private artifact `studio-queue`.
- **Scout kaynakları:** PeerTube, Internet Archive, Wikimedia Commons, Bilibili, Douyin, Kuaishou.
- **YouTube competition check:** aday başına en fazla 2 arama. 429/quota hatasında retry yok; YouTube analizi durur, Scout'un geri kalanı mümkün olduğunca devam eder.
- **Köprü:** `viraltr-studio-sync` son başarılı Daily Scout artifact'ini indirir, adayları yerel SQLite Studio kuyruğuna dedupe ederek ekler.
- **Studio:** gate'leri yeniden kontrol → kaynak URL ve lisans kanıtını manifest'e yaz → yt-dlp indir → FFmpeg ile 16 kHz mono WAV → scene detection → faster-whisper transcript (dil otomatik algılanır, timestamp'li) → semantic analysis (Türkçe konu, özet, ana noktalar, "neden ilginç?", içerik açıları, Channel Fit, highlight seçimi) → `ready_for_edit_plan`.
- **Semantic provider:** OpenAI Responses API, varsayılan model repo konfigürasyonundaki model (`gpt-5.6-luna`). Reasoning düşük, output token sınırlı, gereksiz tekrar çağrı yok.
- **Production v0.1:** `ready_for_edit_plan` manifest → özgün Türkçe senaryo + hook + narration → edit plan → Türkçe TTS → FFmpeg 9:16 render → review draft. Ayrıca başlık, açıklama, thumbnail metni, kaynak attribution.
- **Auto worker:** `viraltr-auto` (sync → import → Whisper'ı bir kez yükle → kuyruğu işle → Channel Fit → Production → review draft → yayınlamadan dur). Windows: `Run-ViralTR-Auto.ps1`, `Setup-ViralTR-Daily.ps1`.
- **Windows Scheduled Task'ın kayıtlı olduğunu varsayma.** Kullanıcının bir kez çalıştırması gerekir; doğrulanmadıkça "kurulu" deme.

## 5. Yerel makine

Varsayılan repo yolu: `C:\ViralTR\viraltr-scout` · Python 3.12, `.venv` · FFmpeg/ffprobe, yt-dlp, Git, GitHub CLI.

Yeni PC'de bunların kurulu olduğunu varsayma; `Setup-ViralTR-NewPC.ps1` ile doğrula/kur.

- Whisper varsayılanı: model `tiny`, device `cpu`, compute type `int8`. Değiştirme gerekçesi yoksa koru.
- Ağır işleri (Whisper, render) aynı anda çalıştırma; sırayla işle.

## 6. Çalışma şekli

1. Önce `main`, README ve mevcut kodu oku. Var olan özelliği yeniden yazma.
2. Her değişiklik ayrı branch'te. Test ekle, CI çalıştır, **CI geçmeden merge etme.** Küçük, geri alınabilir commit'ler.
3. Repo/GitHub işlerini kendin yap. Kullanıcıdan gereksiz manuel işlem isteme; yerel makinede yalnızca gerçekten onun yapması gereken tek komutu ver.
4. Bir şeyi "hazır" veya "kurulu" ilan etmeden önce doğrula.
5. Sistem language-agnostic kalır; kaynak dil hakkında varsayım yapma. Türkçe yalnızca hedef çıktı dilidir.
6. Scout geniş taramalı, Production seçici. Kanal kimliği viral puan uğruna bozulmaz.
7. Teknik olarak işlenebilir olması ≠ yayınlanmalı. Petra Clemens / PeerTube testi yalnızca teknik testti.
8. Ücret doğurabilecek OpenAI çağrılarını gereksiz tekrar etme; testlerde mümkünse mock/fake provider kullan. Batch/retry döngülerinde maliyet kontrolü uygula.

## 7. Öncelikli işler

- **A. Doğrulama:** `main` üzerinde şunların gerçekten var olduğunu kontrol et ve raporla: 60/67/72 tier'lar, Channel Fit, Studio bridge, semantic provider, highlight normalization, Production v0.1, auto worker, Windows script'leri, CI. Varsayım yapma.
- **B.** Son Daily Scout run'ında kuyruğa giren 60+ adayları sync et; Studio → Channel Fit → gerekiyorsa Production.
- **C.** Kanal DNA'sına gerçekten uyan ilk yayın adayını üret.
- **D.** Final draft quality score: hook strength, story clarity, originality, visual density, narration quality, pacing, rights confidence, Channel Fit.
- **E.** Review UI: kullanıcı klasör aramadan kaynak video, highlight'lar, Türkçe senaryo ve final draft'ı görebilmeli.
- **F.** Sports Series (§8): önce araştırma + metadata + sıralama + senaryo sistemi.

## 8. Spor serisi: 1999–2026 Türkiye Ligi'nin En Güzel Golleri

- Ana Channel DNA'dan ayrı lane: `SPORTS_SERIES` / `TURKEY_LEAGUE_GOALS`.
- Serbest: sezon, futbolcu, maç, gol tarihi araştırması; sıralama; istatistik; anlatı/senaryo; başlık/thumbnail; kronolojik veya tematik seri planı.
- TV yayınından gol görüntüsü otomatik yeniden kullanılabilir kabul **edilmez**; ayrı hak/izin kontrolünden geçmeden üretime girmez. Spor için hak kuralları gevşetilmez.
- Alternatif görsel yolları: lisanslı görüntü, izinli klip, fotoğraf, grafik, animasyon, saha diyagramı, AI görsel anlatım, istatistik tabanlı motion graphics, özgün commentary.

## 9. Başarı kriteri

Scout doğru konuyu buldu → hakları kontrol etti → Studio videoyu gerçekten anladı → Channel Fit geçti → özgün Türkçe senaryo çıktı → anlamlı edit plan oluştu → izlenebilir draft video üretildi → insan bunu kolayca inceleyebildi. Ancak bundan sonra Publish'e geçilir.
