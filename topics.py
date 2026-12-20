from datetime import datetime, timedelta, timezone
import random
import re
from pathlib import Path

# En yüksek tıklanma / belgesel merak potansiyelinden en aza doğru 50 konu
TOPICS = [
    ("Kodak Dijital Kamerayı İlk Bulup Neden Battı?", "KODAK ÇÖKÜŞÜ"),
    ("Nokia Akıllı Telefon Savaşını 4 Yılda Nasıl Kaybetti?", "NOKIA HATASI"),
    ("Boeing 737 MAX Krizi: Tek Bir Sensör Milyarları Nasıl Yuttu?", "BOEING KRİZİ"),
    ("FTX Çöküşü: 32 Milyar Dolar Bir Gecede Nasıl Buharlaştı?", "FTX SKANDALI"),
    ("Theranos: Hiç Çalışmayan Cihazla 9 Milyar Dolar Nasıl Toplandı?", "THERANOS"),
    ("Lehman Brothers: 2008 Küresel Krizini Başlatan Gece", "2008 KRİZİ"),
    ("Blockbuster Netflix'i 50 Milyon Dolara Neden Reddetti?", "BLOCKBUSTER"),
    ("Enron Skandalı: Amerika'nın En Büyük Muhasebe Hilesi", "ENRON"),
    ("WeWork: 47 Milyar Dolarlık Hayal Nasıl 100 Milyona Düştü?", "WEWORK"),
    ("BlackBerry Klavye Israrı Yüzünden Nasıl Silindi?", "BLACKBERRY"),
    ("Volkswagen Dieselgate: Tek Bir Yazılım 30 Milyar € Nasıl Yaktı?", "DIESELGATE"),
    ("Yahoo Google'ı 1 Milyon Dolara Neden Almadı?", "YAHOO HATASI"),
    ("Sony Walkman'i Yaptı Ama iPod'a Neden Yenildi?", "SONY vs APPLE"),
    ("Toys R Us: Dev Oyuncak İmparatorluğu Neden İflas Etti?", "TOYS R US"),
    ("Sears: Amazon'dan 100 Yıl Önce Vardı Ama Nasıl Battı?", "SEARS"),
    ("MySpace 580 Milyon Dolara Satıldı ve Nasıl Öldü?", "MYSPACE"),
    ("Credit Suisse: 167 Yıllık Dev Banka Bir Hafta Sonunda Nasıl Bitti?", "CREDIT SUISSE"),
    ("Silicon Valley Bank: 48 Saatte 42 Milyar Dolar Nasıl Çekildi?", "SVB KRİZİ"),
    ("Evergrande: 300 Milyar Dolarlık Emlak Devi Nasıl Çöktü?", "EVERGRANDE"),
    ("Intel Apple'ın iPhone Çip Teklifini Neden Reddetti?", "INTEL HATASI"),
    ("Motorola Razr Zirvesinden Çöküşe Nasıl Düştü?", "MOTOROLA"),
    ("General Motors: Bir Zamanların En Büyük Şirketi Neden İflas Etti?", "GM İFLASI"),
    ("Concorde: En Hızlı Yolcu Uçağı Ticari Olarak Neden Öldü?", "CONCORDE"),
    ("Pan Am: Gökyüzünün Kralı Neden Tarihe Karıştı?", "PAN AM"),
    ("Wirecard: Almanya'nın 1.9 Milyar €'luk Hayalet Para Skandalı", "WIRECARD"),
    ("Quibi: 1.75 Milyar Dolar Harcayıp 6 Ayda Nasıl Kapandı?", "QUIBI"),
    ("Vine: TikTok'tan Önce Vardı Ama Twitter Onu Neden Öldürdü?", "VINE"),
    ("Tupperware: 78 Yıllık Efsane Marka Neden İflas Başvurusu Yaptı?", "TUPPERWARE"),
    ("Bed Bath & Beyond Kötü Kararlarla Nasıl Sıfırlandı?", "BB&B"),
    ("Polaroid Dijital Çağa Neden Ayak Uyduramadı?", "POLAROID"),
    ("Xerox: Bilgisayar Faresini İcat Edip Neden Apple'a Kaptırdı?", "XEROX PARC"),
    ("AOL + Time Warner: Tarihin En Kötü Şirket Birleşmesi", "AOL HATASI"),
    ("Toshiba Nükleer Yatırım Yüzünden Nasıl Parçalandı?", "TOSHIBA"),
    ("Airbnb ve Uber'i İlk Reddeden Yatırımcıların Büyük Pişmanlığı", "KAÇAN FIRSAT"),
    ("Nokia ve Microsoft Anlaşması Neden İkisini de Kurtaramadı?", "NOKIA + MS"),
    ("BP Deepwater Horizon: Tarihin En Pahalı Petrol Hatası", "BP KRİZİ"),
    ("Excite Google'ı 750 Bin Dolara Neden Almadı?", "EXCITE HATASI"),
    ("HTC: Android'in İlk Kralı Neden Pazardan Silindi?", "HTC ÇÖKÜŞÜ"),
    ("LG Telefon Birimini Neden Tamamen Kapattı?", "LG MOBİL"),
    ("Circuit City Best Buy Karşısında Neden Hayatta Kalamadı?", "CIRCUIT CITY"),
    ("Borders Kitabevi Online Satışı Amazon'a Neden Bıraktı?", "BORDERS"),
    ("Hertz: 100 Yıllık Araç Kiralama Devi Pandemide Nasıl Battı?", "HERTZ"),
    ("Thomas Cook: 178 Yıllık Turizm Devi Bir Gecede Nasıl Durdu?", "THOMAS COOK"),
    ("Forever 21: Hızlı Moda Devi Kendi Büyümesine Nasıl Yenildi?", "FOREVER 21"),
    ("Skype: Dünyayı Konuştururken Zoom'a Nasıl Yenildi?", "SKYPE"),
    ("GoPro Zirveden %90 Değer Kaybına Nasıl İndi?", "GOPRO"),
    ("Peloton: Pandemi Yıldızı 2 Yılda Nasıl Çakıldı?", "PELOTON"),
    ("Blackstone ve Kaldıraçlı Satın Almalar: Şirketler Nasıl Satılır?", "BÜYÜK OYUN"),
    ("Apple 1997'de İflastan 90 Gün Uzaktaydı: Steve Jobs Nasıl Çevirdi?", "APPLE DÖNÜŞÜ"),
    ("Amazon İlk 9 Yıl Kâr Etmeden Dünyayı Nasıl Ele Geçirdi?", "AMAZON STRATEJİSİ"),
]

VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm")


def get_daily_topic():
    tr_now = datetime.now(timezone(timedelta(hours=3)))
    day_index = tr_now.timetuple().tm_yday % len(TOPICS)
    title, badge = TOPICS[day_index]
    return {"title_base": title, "badge": badge}, tr_now.strftime("%Y-%m-%d")


def pick_topic_and_flow_clips(folder: Path, max_clips: int):
    """Klasörde 01_xxx.mp4 gibi konu numaralı Flow klibi varsa o konuyu kilitler."""
    tr_now = datetime.now(timezone(timedelta(hours=3)))
    date_str = tr_now.strftime("%Y-%m-%d")

    if not folder.is_dir():
        return random.choice(TOPICS), date_str, []

    files = [
        p for p in sorted(folder.iterdir())
        if p.is_file() and p.suffix.lower() in VIDEO_EXTS and p.stat().st_size > 0
    ]
    if not files:
        return random.choice(TOPICS), date_str, []

    m = re.match(r"^(\d{1,2})[_-]", files[0].name)
    if m:
        idx = int(m.group(1)) - 1
        if 0 <= idx < len(TOPICS):
            prefix = m.group(1)
            matched = [p for p in files if re.match(rf"^{re.escape(prefix)}[_-]", p.name)][:max_clips]
            print(f"[Flow] Konu #{idx + 1} kilitlendi: {TOPICS[idx][0]}")
            return TOPICS[idx], date_str, matched

    return random.choice(TOPICS), date_str, files[:max_clips]
