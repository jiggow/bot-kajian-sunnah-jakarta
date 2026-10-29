import os
import re
import json
import hashlib
from io import BytesIO
import requests
from PIL import Image
from datetime import datetime, timezone, timedelta

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID", "@KajianSunnahJakarta")

SOURCES = ["jadwalkajianID", "kajiansunnahbekasi"]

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
    "mustika jaya", "rawajitu", "pekayon", "summarecon bekasi", "galaxy",
    "jatibening", "dukuh zamrud", "harapan indah", "kranji", "bintara",
    "cibubur"
]

LUAR_REGIONS = [
    "bandung", "surabaya", "semarang", "yogyakarta", "jogja", "solo", "surakarta",
    "malang", "cirebon", "tasikmalaya", "garut", "sukabumi", "cianjur", "serang",
    "cilegon", "pandeglang", "lebak", "medan", "padang", "pekanbaru", "palembang",
    "lampung", "aceh", "batam", "makassar", "banjarmasin", "samarinda", "balikpapan",
    "pontianak", "manado", "bali", "denpasar", "lombok", "mataram", "jember", "banyuwangi", "kediri"
]

def is_jabodetabek(text, source_channel=""):
    if source_channel == "kajiansunnahbekasi":
        return True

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

def is_online_kajian(caption):
    c = caption.lower()
    keywords = [
        "kajian online", "khusus online", "<< online", "- online >>",
        "zoom id", "id zoom", "link zoom", "id rapat", "hanya online",
        "live streaming zoom", "halaqah virtual", "virtual adab", "via zoom"
    ]
    if any(k in c for k in keywords):
        return True
    if "zoom" in c and not any(v in c for v in ["masjid", "gedung", "jl.", "jalan", "g-maps"]):
        return True
    return False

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

def fetch_all_posters():
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
    
    raw_offline_photos = []
    raw_online_photos = []
    seen_urls = set()

    for source in SOURCES:
        url = f"https://t.me/s/{source}"
        print(f"[INFO] Mengambil data dari @{source}...")
        try:
            r = requests.get(url, headers=headers, timeout=15)
            html = r.text
        except Exception as e:
            print(f"[ERROR] Gagal membuka sumber {url}: {e}")
            continue

        raw_msgs = re.findall(
            r'<div class=\"tgme_widget_message_wrap[^\"]*\".*?</div>\s*</div>\s*</div>',
            html,
            re.DOTALL
        )

        last_caption = ""

        for m in raw_msgs:
            # Ambil HANYA gambar pembungkus utama (Full-Size), hindari thumbnail blur
            photos = re.findall(r'<a[^>]+class=\"[^\"]*tgme_widget_message_photo_wrap[^\"]*\"[^>]+style=\"background-image:url\(\'([^\']+)\'\)\"', m)
            if not photos:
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

            # 1. Cek Kajian Online terlebih dahulu
            if is_online_kajian(caption):
                for p_url in photos:
                    if p_url not in seen_urls:
                        seen_urls.add(p_url)
                        raw_online_photos.append((p_url, caption))
            # 2. Cek Kajian Offline Jabodetabek
            elif is_jabodetabek(caption, source):
                for p_url in photos:
                    if p_url not in seen_urls:
                        seen_urls.add(p_url)
                        raw_offline_photos.append((p_url, caption))

    return raw_offline_photos, raw_online_photos

def send_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHANNEL_ID,
        "text": text,
        "disable_web_page_preview": True
    }
    r = requests.post(url, json=payload, timeout=15)
    return r.json()

def download_filter_and_deduplicate(photo_tuples, seen_image_hashes):
    """Mendownload foto, membuang thumbnail blur, foto landscape, dan duplikat"""
    unique_photos = []
    
    for p_url, caption in photo_tuples:
        try:
            resp = requests.get(p_url, timeout=12)
            if resp.status_code == 200:
                img = Image.open(BytesIO(resp.content))
                w, h = img.size

                # 1. BUANG THUMBNAIL LOW-RES / BLUR
                if w < 500 or h < 500:
                    print(f"[SKIP THUMBNAIL] Gambar kecil/blur ({w}x{h}) dibuang.")
                    continue

                # 2. BUANG FOTO DOKUMENTASI RUANGAN / RESTORAN (Landscape Melebar)
                # Pamflet kajian sunnah selalu Portrait (tinggi > lebar) atau Square (1:1)
                if w > h * 1.05:
                    print(f"[SKIP DOKUMENTASI] Foto landscape ({w}x{h}) dibuang: {caption[:30]}")
                    continue

                # 3. BUANG DUPLIKAT DENGAN HASH GAMBAR
                img_hash = hashlib.md5(resp.content).hexdigest()
                if img_hash in seen_image_hashes:
                    print(f"[SKIP DUPLIKAT] Poster duplikat dilewati: {caption[:30]}")
                    continue
                
                seen_image_hashes.add(img_hash)
                unique_photos.append((resp.content, caption))
        except Exception as e:
            print(f"[WARN] Gagal proses poster: {e}")

    return unique_photos

def send_albums_from_bytes(photo_items, category_name="Offline"):
    if not photo_items:
        print(f"[INFO] Tidak ada poster unik untuk {category_name}.")
        return

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMediaGroup"
    chunks = [photo_items[i:i + 10] for i in range(0, len(photo_items), 10)]

    for idx, chunk in enumerate(chunks, 1):
        files = {}
        media = []
        for i, (img_bytes, caption) in enumerate(chunk):
            field_name = f"photo_{i}"
            files[field_name] = (f"{field_name}.jpg", img_bytes, "image/jpeg")
            media.append({"type": "photo", "media": f"attach://{field_name}"})

        data = {
            "chat_id": CHANNEL_ID,
            "media": json.dumps(media)
        }

        try:
            r = requests.post(url, data=data, files=files, timeout=45)
            if r.status_code == 200:
                print(f"[SUCCESS] Album {category_name} #{idx} ({len(media)} poster HD) terkirim.")
            else:
                print(f"[ERROR] Telegram API Error: {r.status_code} - {r.text}")
        except Exception as e:
            print(f"[ERROR] Gagal kirim album {category_name} #{idx}: {e}")

def run_daily_job():
    print("=== MEMULAI UPDATE HARIAN KAJIAN ===")
    masehi, hijri = get_dates()

    raw_offline, raw_online = fetch_all_posters()
    seen_hashes = set()

    # 1. KAJIAN OFFLINE
    unique_offline = download_filter_and_deduplicate(raw_offline, seen_hashes)
    print(f"Total Poster Offline Terverifikasi: {len(unique_offline)}")
    
    if unique_offline:
        pembatas_offline = f"Kajian Offline\n{masehi}\n{hijri}"
        send_message(pembatas_offline)
        send_albums_from_bytes(unique_offline, category_name="Offline")

    # 2. KAJIAN ONLINE
    unique_online = download_filter_and_deduplicate(raw_online, seen_hashes)
    print(f"Total Poster Online Terverifikasi: {len(unique_online)}")
    
    if unique_online:
        pembatas_online = f"Kajian Online\n{masehi}\n{hijri}"
        send_message(pembatas_online)
        send_albums_from_bytes(unique_online, category_name="Online")

    print("=== SELESAI UPDATE HARIAN ===")

if __name__ == "__main__":
    run_daily_job()
