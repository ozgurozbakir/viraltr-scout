# ViralTR çalışma talimatları

## Her girişte hatırla: düşük kaynak ve düşük maliyet

Özgür'ün kalıcı tercihi: dosya yükünü, disk tüketimini, RAM/VRAM kullanımını ve servis maliyetini mümkün olduğunca düşük tut. Veri güvenliğini tasarruf uğruna zayıflatma.

- Mevcut ortamı ve dosyayı yeniden kullan; gereksiz kopya, ikinci sanal ortam, büyük bağımlılık veya model oluşturma/indirme.
- Önce küçük metin/metadata ve standart kütüphane; veriyi mümkün olduğunda akış halinde işle. Büyük veriyi bütünüyle RAM'e yükleme.
- Raporları kısa tut; aynı bilgiyi, sohbeti veya logu tekrar tekrar dosyalama. Loglara boyut ve saklama sınırı tasarla.
- Arşivleri topluca açma; gereken kaydı oku. Sıkıştırmayı gerçek tasarrufa göre seç; MP4'ü ZIP ile küçültmeye çalışma.
- Cache için 5 GiB, geçici medya için 2 GiB tavan ve diskte en az %20 boşluk hedefini gözet. Bunlar henüz teknik olarak uygulanmış kotalar değildir.
- Büyük kurulumdan önce tahmini indirme, disk ve bellek ihtiyacını belirt; ücretli servisleri açık onay olmadan başlatma.
- Temizlik önce dry-run raporudur; mevcut dosyaları onaysız silme. Yedek ve bütünlük doğrulamasından vazgeçme.

Bu kuralları her görev başında uygula; kapsam kaynak yükünü artırıyorsa kısa bir hatırlatma yap. Güncel aşamada medya indirme ve video üretimi yok.

Bu projede işlem yapmadan önce coordination/README.md, coordination/STATUS.md ve ilgili görev kaydını okuyun. Güncel kapsam yalnızca sistem altyapısıdır. Ortak klasör erişimi otomatik iletişim veya eşzamanlı yazma güvenliği sağlamaz.

