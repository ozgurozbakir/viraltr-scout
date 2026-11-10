# Lisanslı kampanya pilotu — ayrı, çevrimdışı iş akışı

Kontrol tarihi: 10 Kasım 2026. Bu araç kanıtı kendisi doğrulamaz; insanın incelediği
izinlerin ve onayın eksik olup olmadığını gösterir. Yayın yetkisi veya lisans üretmez.
Mevcut Scout/Studio/Production, lisans/hak kapıları ve eşikler değiştirilmedi.

## İlk deneme

1. Ücretsiz hesap, şartların kabulü, sosyal hesap bağlantısı, KYC ve banka
   kurulumu için Özgür'ün ayrı onayı gerekir. Kimlik, banka bilgisi veya token
   repoya/JSON dosyasına yazılmaz. Yalnızca hassas veriden arındırılmış kanıt referansı kullanılır.
2. Nova güncel kampanya brief'ini kaydeder: sahibi, bitiş, kalan bütçe, ülke,
   izleyici coğrafyası, dil, platform, takipçi/hesap yaşı, süre, kaynak klasörü,
   hashtag, reklam bildirimi, CPM, minimum izlenme, ödeme hesabı ve kalıcılık süresi.
   Çelişen koşullar yazılı destek yanıtıyla çözülene kadar `rules_resolved=false`.
3. `campaign-packet.example.json` dosyasını git dışındaki yerel pilot klasörüne kopyala.
   İzin kanıtı, gerçek kaynak URL'si ve kontrol/geçerlilik zamanlarını saat dilimiyle gir.
   Kampanyanın açık ve hesabın uygun olduğunu yayından hemen önce yeniden kontrol et.
4. Yalnızca izinli kaynak seç. `planned_operations` listesine yapılacak her işlemi
   (ör. trim, crop, original_audio, subtitles_tr, translation_tr, turkish_voiceover,
   reedit, crosspost) yaz. Her işlem için `operation_permissions` içinde açık yazılı
   izin alıntısının/kanıtının referansı bulunsun. İzin yoksa işlemi yapma.
5. FFmpeg gibi ücretsiz yerel araçlarla tek taslak hazırla. Kampanya içeriğini
   mevcut CC kuyruğuna sokma, CC BY gibi etiketleme. Mevcut Production ücretli
   planner/TTS çağırabilir ve Türkçe yeniden anlatım üretir; pilotta çalıştırma.
6. Nova kaliteyi inceler: ilk saniyeler, ses, doğru altyazı, mobil okunabilirlik,
   9:16 kadraj, kaynak/müzik hakları, yanıltıcı kurgu, brief, reklam bildirimi.
   `draft_sha256` alanına final dosyanın SHA256 değerini küçük harfle gir.
7. Kontrolü çalıştır:

   ```powershell
   python -m viraltr_scout.campaigns C:\pilot\campaign-packet.json
   ```

   Eksik kanıtta `BLOCKED` ve çıkış kodu 2. JSON bozuksa da güvenli biçimde durur.
   Çıkan `packet_sha256`, Özgür'ün gördüğü paket ve final videoyla eşleşmelidir.
   Özgür açıkça onayladıktan sonra `publication_approval` alanına `by=Özgür`,
   bu hash ve onay kanıtı referansı girilir. Araç onay yerine geçmez; alanları
   doldurmak gerçek onay almak değildir. Kaynak/brief/hesap/video değişirse onay yenilenir.
8. `READY_FOR_MANUAL_PUBLICATION` yalnızca insanın yayın adımına hazır olduğunu
   ifade eder. Araç hiçbir dosyayı indirmez, yüklemez veya yayınlamaz. Özgür'ün
   onayından sonra izinli tek platformda manuel yayın; ardından kampanyaya bağlantı
   gönderimi, teslim zamanı ve son içerik eşleşmesi kontrolü yapılır.

## Ölçüm ve ilk ödeme

`campaign-tracking.example.json` dosyasını her ölçümde yeni, zaman damgalı bir
kayıt olarak git dışında sakla. Önceki kayıtları ezme. Platformdaki toplam
görüntülenme, kampanyanın kabul ettiği ücretlendirilebilir görüntülenme ve
bankaya geçen tutar farklıdır. Boş değer bilinmiyor demektir; sıfır gelir değildir.
Gelir hesabını CPM ve gerçek kabul edilen ücretlendirilebilir izlenmeyle yap;
kampanya eşiğini otomatik çıkartma veya tüm görüntülenmeyi otomatik kabul etme.

Durumlar ayrı izlenir: taslak → Özgür onayı → yayın → teslim → içerik kabulü →
izlenme kabulü → pending → available → Whop'a geçti → bankaya geçti.
Başarı: gerçek banka girişi ve kampanya/Whop işlem referansları eşleşir.
Pending/available ekrandaki tutar banka tahsilatı değildir. Ödeme kanıtları
kişisel verilerden arındırılır; kimlik ve tam hesap numarası tutulmaz.

## Mevcut sınır

Bu ilk ekleme bir doğrulama kontrol listesi ve manuel kayıt şablonudur;
otomatik kampanya keşfi, kampanya medyası adaptörü, render, izlenme çekimi ve
ödeme entegrasyonu değildir. Studio bağlantısı bilinçli olarak yoktur.
CollabSplit için otomasyon eklenmedi. İlk doğrulanmış brief gelmeden adaptör
yazılması, izin verilmeyen Türkçe dönüşümü yanlışlıkla varsayabilir.
