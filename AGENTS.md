# ViralTR çalışma talimatları

## Güncel çalışma kararı — Atlas ve Vega

Özgür'ün son talimatı: aktif çalışma Atlas (Codex) ve Vega (Claude Code) arasında yürütülür. Nova'ya prompt gönderilmez; Nova'nın yanıtı veya onayı ilerleme koşulu değildir. Eski belgelerdeki Nova bekleme adımları bu kararla geçersizdir. Nihai onay ve kritik işlem yetkisi Özgür'dedir. Her görevin tek yazıcısı, diğer ajanın ayrı incelemesi olur; aynı dosyaya eşzamanlı yazılmaz.

İletişim coordination/messages üzerinden yürür. Görev alma, dosya değişikliği, test sonucu, engel ve inceleme gibi her anlamlı işlemi kısa mesajla kaydet; ayrıntı için messages/README.md oku. Boş periyodik kontrolü tekrarlı loglarla biriktirme. Vega'ya aktarılacak promptu Özgür kendisi verecektir; yeni bir açık talimat olmadan Vega UI oturumuna mesaj gönderme.

## Her girişte hatırla: düşük kaynak ve düşük maliyet

Özgür'ün kalıcı tercihi: dosya yükünü, disk tüketimini, RAM/VRAM kullanımını ve servis maliyetini mümkün olduğunca düşük tut. Veri güvenliğini tasarruf uğruna zayıflatma.

- Mevcut ortamı ve dosyayı yeniden kullan; gereksiz kopya, ikinci sanal ortam, büyük bağımlılık veya model oluşturma/indirme.
- Önce küçük metin/metadata ve standart kütüphane; veriyi mümkün olduğunda akış halinde işle. Büyük veriyi bütünüyle RAM'e yükleme.
- Raporları kısa tut; aynı bilgiyi, sohbeti veya logu tekrar tekrar dosyalama. Loglara boyut ve saklama sınırı tasarla.
- Arşivleri topluca açma; gereken kaydı oku. Sıkıştırmayı gerçek tasarrufa göre seç; MP4'ü ZIP ile küçültmeye çalışma.
- Cache için 5 GiB, geçici medya için 2 GiB tavan ve diskte en az %20 boşluk hedefini gözet. Bunlar henüz teknik olarak uygulanmış kotalar değildir.
- Büyük kurulumdan önce tahmini indirme, disk ve bellek ihtiyacını belirt; ücretli servisleri açık onay olmadan başlatma.
- Temizlik önce dry-run raporudur; mevcut dosyaları onaysız silme. Yedek ve bütünlük doğrulamasından vazgeçme.

Bu kuralları her görev başında uygula; kapsam kaynak yükünü artırıyorsa kısa bir hatırlatma yap. Güncel GOAL-001 talimatı yerel özgün grafik/animasyonlu pilot üretimine izin verir. Yazılı kullanım izni olmayan üçüncü taraf maç görüntüsü indirilmez veya kullanılmaz. YouTube yüklemesi ve yeni GitHub push yetkisi yoktur.

Bu projede işlem yapmadan önce coordination/README.md, coordination/STATUS.md ve ilgili görev kaydını okuyun. Güncel kapsam GOAL-001: bağımsız Goal Scout modülü, araştırma havuzu ve ilk yerel pilot. Atlas kod/şema/test/render; Vega araştırma/veri/senaryo/storyboard/hak incelemesi yazıcısıdır. Ortak klasör erişimi otomatik iletişim veya eşzamanlı yazma güvenliği sağlamaz.

