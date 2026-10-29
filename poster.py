import os
import re
import json
import urllib.request
import requests
from datetime import datetime, timezone, timedelta

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID", "@KajianSunnahJakarta")
SOURCE_CHANNEL = os.getenv("SOURCE_CHANNEL", "jadwalkajianID")

WIB = timezone(timedelta(hours=7))

# Filter Wilayah Jabodetabek
JABODETABEK_REGIONS = [
    "jakarta", "jaksel", "jaktim", "jakbar", "jakpus", "jakut", "dki",
    "tebet", "kuningan", "kebayoran", "blok m", "cempaka putih", "pondok kelapa",
    "ceger", "cilangkap", "rawamangun", "matraman", "pasar minggu", "kalibata",
    "jagakarsa", "mampang", "pancoran", "setiabudi", "tanah abang", "kelapa gading",
    "sunter", "kemayoran", "palmerah", "kebon jeruk", "kembangan", "grogol",
    "bogor", "cibinong", "cileungsi", "sentul", "gunung putri", "bojonggede",
    "parung", "sukaraja", "dramaga", "ciawi",
    "depok", "cinere", "sawangan", "margonda", "cimanggis", "beji", "sukmajaya",
    "cilodong", "tapos", "bojongsari", "citayam",
    "tangerang", "tangsel", "tang-sel", "bsd", "bintaro", "ciputat", "pamulang",
    "serpong", "ciledug", "karawaci", "alam sutera", "gading serpong", "curug",
    "bekasi", "cikarang", "tambun", "cibitung", "pondok gede", "jatiasih",
    "mustika jaya", "rawajitu", "pekayon", "summarecon bekasi",
    "cibubur"
]

LUAR_REGIONS = [
    "bandung", "surabaya", "semarang", "yogyakarta", "jogja", "solo", "surakarta",
    "malang", "cirebon", "tasikmalaya", "garut", "sukabumi", "cianjur", "serang",
    "cilegon", "pandeglang", "lebak", "medan", "padang", "pekanbaru", "palembang",
    "lampung", "aceh", "batam", "makassar", "banjarmasin", "samarinda", "balikpapan",
    "pontianak", "manado", "bali", "denpasar", "lombok", "mataram", "jember", "banyuwangi", "kediri"
]

def is_jabodetabek(text):
    t = text.lower()
    header_match = re.search(r'&lt;&lt;(.*?)&gt;&gt;', t)
    if header_match:
        h = header_match.group(1)
        if any(j in h for j in JABODETABEK_REGIONS):
            return True
        if any(l in h for l in LUAR_REGIONS):
            return False

    has_jabo = any(j in t for j in JABODETABEK_REGIONS)
    has_luar = False
    for l in LUAR_REGIONS:
        if (f"kota {l}" in t or f"kabupaten {l}" in t or f"kab. {l}" in t or 
            f"wilayah {l}" in t or f"<< {l}" in t or f"- {l} &gt;&gt;" in t):
            has_luar = True
            break
            
    if has_luar and not has_jabo:
        return False
        
    return has_jabo

def get_dates():
    now = datetime.now(WIB)
    masehi_str = now.strftime("%d/%m/%Y") + " Masehi"

    try:
        url = f"https://api.aladhan.com/v1/gToH/{now.strftime('%d-%m-%Y')}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode())
            h_day = str(data["data"]["hijri"]["day"]).zfill(2)
            h_month = str(data["data"]["hijri"]["month"]["number"]).zfill(2)
            h_year = data["data"]["hijri"]["year"]
            hijri_str = f"{h_day}/{h_month}/{h_year} Hijriah"
    except Exception as e:
        hijri_str = "18/05/1448 Hijriah"

    return masehi_str, hijri_str

def fetch_source_posters():
    url = f"https://t.me/s/{SOURCE_CHANNEL}"
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
    
    offline_photos = []
    online_photos = []

    try:
        r = requests.get(url, headers=headers, timeout=15)
        html = r.text
    except Exception as e:
        print(f"[ERROR] Gagal membuka sumber {url}: {e}")
        return offline_photos, online_photos

    raw_msgs = re.findall(
        r'<div class=\"tgme_widget_message_wrap[^\"]*\".*?</div>\s*</div>\s*</div>',
        html,
        re.DOTALL
    )

    last_caption = ""

    for m in raw_msgs:
        photos = re.findall(r'background-image:url\(\'(https://cdn\d*\.telesco\.pe/file/[^\']+)\'\)', m)
        if not photos:
            continue

        text_match = re.search(r'<div class=\"tgme_widget_message_text[^\"]*\"[^>]*>(.*?)</div>', m, re.DOTALL)
        if text_match:
            clean = re.sub(r'<[^>]+>', ' ', text_match.group(1))
            caption = clean.strip()
            last_caption = caption
        else:
            caption = last_caption

        caption_lower = caption.lower()
        is_online = any(k in caption_lower for k in [
            "online", "zoom", "live streaming", "youtube", "g-meet", "google meet", "radio rodja"
        ])

        if is_online:
            for p_url in photos:
                if p_url not in online_photos:
                    online_photos.append(p_url)
        else:
            if is_jabodetabek(caption):
                for p_url in photos:
                    if p_url not in offline_photos:
                        offline_photos.append(p_url)

    return offline_photos, online_photos

def send_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHANNEL_ID,
        "text": text,
        "disable_web_page_preview": True
    }
    r = requests.post(url, json=payload, timeout=15)
    return r.json()

def send_albums(photos, category_name="Offline"):
    if not photos:
        print(f"[INFO] Tidak ada poster {category_name}.")
        return

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMediaGroup"
    chunks = [photos[i:i + 10] for i in range(0, len(photos), 10)]

    for idx, chunk in enumerate(chunks, 1):
        files = {}
        media = []
        for i, photo_url in enumerate(chunk):
            try:
                # Download gambar ke memory
                img_resp = requests.get(photo_url, timeout=10)
                if img_resp.status_code == 200:
                    field_name = f"photo_{i}"
                    files[field_name] = (f"{field_name}.jpg", img_resp.content, "image/jpeg")
                    media.append({"type": "photo", "media": f"attach://{field_name}"})
            except Exception as dl_err:
                print(f"[WARN] Gagal download poster: {dl_err}")

        if not media:
            continue

        data = {
            "chat_id": CHANNEL_ID,
            "media": json.dumps(media)
        }

        try:
            r = requests.post(url, data=data, files=files, timeout=40)
            if r.status_code == 200:
                print(f"[SUCCESS] Album {category_name} #{idx} ({len(media)} poster) terkirim.")
            else:
                print(f"[ERROR] Telegram API Error: {r.status_code} - {r.text}")
        except Exception as e:
            print(f"[ERROR] Gagal kirim album {category_name} #{idx}: {e}")

def run_daily_job():
    print("=== MEMULAI UPDATE HARIAN KAJIAN JABODETABEK ===")
    masehi, hijri = get_dates()

    offline_posters, online_posters = fetch_source_posters()
    print(f"Poster Offline Jabodetabek: {len(offline_posters)}")
    print(f"Poster Online: {len(online_posters)}")

    # 1. Kirim Poster Offline Jabodetabek
    if offline_posters:
        print("Mengirim album poster offline...")
        send_albums(offline_posters, category_name="Offline Jabodetabek")

    # 2. Kirim Pembatas Kajian Online
    pembatas_text = f"Kajian Online\n{masehi}\n{hijri}"
    send_message(pembatas_text)

    # 3. Kirim Poster Online
    if online_posters:
        print("Mengirim album poster online...")
        send_albums(online_posters, category_name="Online")

    print("=== SELESAI UPDATE HARIAN ===")

if __name__ == "__main__":
    run_daily_job()
