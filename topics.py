from datetime import datetime, timedelta, timezone

TOPICS = [
    {
        "id": "kodak-dijital-ikilem",
        "title_base": "Kodak Dijital Kamerayı Neden Öldüremedi?",
        "short_hook": (
            "Kodak dijital kamerayı ilk bulan şirketti ama iflas etmesine"
            " engel olamadı. İşte kırılma anı."
        ),
        "short_body": (
            "Yönetim, film satışlarından gelen yüksek kârı korumak için"
            " dijital dönüşümü erteledi. Rakip hızlanırken karar gecikti."
        ),
        "long_script": (
            "Büyük şirketlerin çöküşü çoğu zaman teknolojiyi bilmemekten"
            " değil, mevcut kâr düzenini kaybetme korkusundan kaynaklanır."
            " Kodak örneğinde dijital teknoloji masadaydı ancak iş modeli"
            " eski alışkanlıklara kilitlenmişti. Kritik karar geciktiğinde"
            " pazar payı geri dönülmez biçimde el değiştirdi."
        ),
        "outro_cta": (
            "Benzer karar kırılmalarını kaçırmamak için kanala abone"
            " olabilirsiniz."
        ),
    },
    {
        "id": "boeing-737-max-ivme",
        "title_base": "Havacılıkta Sensör ve Yazılım Kopukluğu",
        "short_hook": (
            "Tek bir sensör verisi, milyar dolarlık bir programda nasıl zincirleme"
            " kriz tetikler?"
        ),
        "short_body": (
            "Tasarım hızı ve maliyet baskısı, sistem geri bildirimlerinin"
            " görünürlüğünü zayıflattığında küçük bir hata büyür."
        ),
        "long_script": (
            "Karmaşık mühendislik sistemlerinde en riskli an, otomasyonun"
            " davranışının operatör tarafından yeterince net algılanmadığı"
            " noktadır. Baskı altında alınan hız kararları, doğrulama"
            " adımlarını daralttığında sistem kırılganlığı artar."
        ),
        "outro_cta": (
            "Mühendislik ve iş dünyasındaki kritik kırılmaları incelediğimiz"
            " yeni bölümler için abone olabilirsiniz."
        ),
    },
]


def get_daily_topic():
  tr_now = datetime.now(timezone(timedelta(hours=3)))
  day_index = tr_now.timetuple().tm_yday % len(TOPICS)
  return TOPICS[day_index], tr_now.strftime("%Y-%m-%d")
