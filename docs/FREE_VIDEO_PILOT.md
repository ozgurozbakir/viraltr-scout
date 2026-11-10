# Ücretsiz sentetik video pilotu — V1.1

10 Kasım 2026. Kampanya veya gerçek kişi videosu değildir. Üçüncü taraf medya
indirilmez; FFmpeg test deseni ve düşük seviyeli test tonu yerelde üretilir.
Türkçe SRT elle yazılmıştır; ASR veya TTS denemesi değildir.

Kurulu checkout içinde:

```powershell
python scripts/free_video_pilot.py --output-dir C:\pilot\synthetic-v11
```

Mevcut `FFmpegVerticalRenderer` ve `EditPlan` kullanılır. Kaynağın 4–8, 0–4,
8–12 saniyeleri sıralanır; 720×1280, 30 fps H.264/AAC çıktı oluşturulur. İkinci
FFmpeg adımı Türkçe altyazıyı gömer ve süreyi 12 saniyeyle sınırlar. İlk denemede
renderer'ın tpad/shortest çıkışı 12 saniyelik ses için 13,6 saniyelik video
üretti; burada final süre açıkça sınırlandı. Mevcut renderer değiştirilmedi.

Script ffprobe ile boyut, süre, piksel biçimi, fps ve ses varlığını kontrol eder;
dosyayı FFmpeg ile baştan sona çözer; 2/6/10. saniyelerde kontrol kareleri alır.
`verification.json` final dosyanın SHA256 değerini ve test sınırlarını kaydeder.
Test yerelde geçti; kontrol karelerinde Türkçe karakterler gözle incelendi.
Bu kare incelemesi otomatik tipografi testi değildir. FFmpeg'in subtitles/libass
desteği ve Türkçe karakter içeren font gerekir. Çıktı dosyaları yeniden çalıştırmada
ezilir; yalnızca pilot için ayrılmış klasör kullanın.

Ücretli API, sosyal hesap, yayın, kampanya katılımı veya canlı sistem değişikliği
yoktur. Script genel kampanya içerik giriş aracı değildir; izinli gerçek içerik
ve brief geldiğinde ayrıca incelenmelidir. Medya doğrulaması bu scripttedir;
GitHub CI varsayılan unit testleri çalıştırır, FFmpeg pilotunu otomatik çalıştırmaz.

Branch main tabanlıdır; PR #22 dahil edilmediğinden bu branch'te mevcut test sayısı
72'dir. PR #22'deki 84 test sonucu ayrı geçerlidir; iki PR da merge edilmedi.
