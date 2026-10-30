import os
import re
import json
import time
import hashlib
from io import BytesIO
import requests
from PIL import Image
import datetime

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID", "@KajianSunnahJakarta")

SOURCES = ["jadwalkajianID", "kajiansunnahbekasi"]

MAX_POSTERS = 100  # Maksimal kuota 100 poster per hari
WIB = datetime.timezone(datetime.timedelta(hours=7))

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

def is_today_h0(caption, post_time_iso, now):
    if post_time_iso:
        try:
            dt = datetime.datetime.fromisoformat(post_time_iso.replace('Z', '+00:00')).astimezone(WIB)
            if (now.date() - dt.date()).days > 1 or dt.year != now.year:
                return False
        except Exception:
            pass

    c = caption.lower()
    for y in range(2020, now.year):
        if re.search(r'\b' + str(y) + r'\b', c):
            return False

    month_regex = r'(?:jan|feb|mar|apr|mei|jun|jul|agu|agt|sep|okt|nov|des|januari|februari|maret|april|juni|juli|agustus|september|oktober|november|desember)'
    matches = re.findall(r'\b(\d{1,2})\s+' + month_regex, c)
    if not matches:
        matches = re.findall(r'\b(\d{1,2})[/-](?:10|okt)[/-]', c)

    if matches:
        found_days = [int(m) for m in matches]
        if now.day not in found_days:
            return False

    return True

def is_jabodetabek(text, source_channel=""):
    if "kajiansunnahbekasi" in source_channel:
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
        "kajian online", "khusus online", "<< online", "online >>",
        "zoom id", "id zoom", "link zoom", "id rapat", "hanya online",
        "live streaming zoom", "halaqah virtual", "virtual adab", "via zoom",
        "#kajianonline", "meeting id"
    ]
    return any(k in c for k in keywords)

def get_dates():
    now = datetime.datetime.now(WIB)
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

def fetch_all_posters(now):
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
    
    raw_offline_photos = []
    raw_online_photos = []
    seen_urls = set()

    for source in SOURCES:
        url = f"https://t.me/s/{source}"
        print(f"[INFO] Membaca sumber @{source}...")

        # Loop pagination mundur (hingga 8 halaman ke belakang atau batas 100 poster)
        for page in range(8):
            if len(raw_offline_photos) >= MAX_POSTERS:
                break

            try:
                r = requests.get(url, headers=headers, timeout=15)
                html = r.text
            except Exception as e:
                print(f"[ERROR] Gagal membuka {url}: {e}")
                break

            raw_msgs = re.findall(
                r'<div class=\"tgme_widget_message_wrap[^\"]*\".*?</div>\s*</div>\s*</div>',
                html,
                re.DOTALL
            )
            if not raw_msgs:
                break

            found_today_in_page = 0

            for m in raw_msgs:
                if len(raw_offline_photos) >= MAX_POSTERS:
                    break

                text_match = re.search(r'<div class=\"tgme_widget_message_text[^\"]*\"[^>]*>(.*?)</div>', m, re.DOTALL)
                if not text_match:
                    continue

                caption = re.sub(r'<[^>]+>', ' ', text_match.group(1)).strip()

                if any(bad in caption.lower() for bad in ["ayam goreng", "mbok berek", "tempat parkir"]):
                    continue

                time_match = re.search(r'<time datetime=\"([^\"]+)\"', m)
                post_time_iso = time_match.group(1) if time_match else ""
                
                # Filter H+0
                if not is_today_h0(caption, post_time_iso, now):
                    continue

                found_today_in_page += 1

                photos = re.findall(r'<a[^>]+class=\"[^\"]*tgme_widget_message_photo_wrap[^\"]*\"[^>]+style=\"background-image:url\(\'([^\']+)\'\)\"', m)
                if not photos:
                    photos = re.findall(r'background-image:url\(\'(https://cdn\d*\.telesco\.pe/file/[^\']+)\'\)', m)

                if not photos:
                    continue

                primary_photo = photos[0]
                if primary_photo in seen_urls:
                    continue
                seen_urls.add(primary_photo)

                if is_online_kajian(caption):
                    raw_online_photos.append((primary_photo, caption))
                elif is_jabodetabek(caption, source):
                    raw_offline_photos.append((primary_photo, caption))

            # Cari ID terkecil di halaman ini untuk mundur ke halaman sebelumnya (?before=...)
            post_ids = [int(x) for x in re.findall(r'data-post=\"[^\"]+/(\d+)\"', html)]
            if not post_ids:
                break

            min_id = min(post_ids)
            url = f"https://t.me/s/{source}?before={min_id}"

            # Jika satu halaman penuh sama sekali tidak ada tanggal hari ini, hentikan pagination
            if found_today_in_page == 0 and page > 0:
                print(f"[PAGINATION STOP] Halaman {page+1} sudah berisi jadwal lama.")
                break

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
    unique_photos = []
    
    for p_url, caption in photo_tuples:
        if len(unique_photos) >= MAX_POSTERS:
            break
        try:
            resp = requests.get(p_url, timeout=12)
            if resp.status_code == 200:
                img = Image.open(BytesIO(resp.content))
                w, h = img.size

                if w < 400 or h < 400:
                    continue

                img_hash = hashlib.md5(resp.content).hexdigest()
                if img_hash in seen_image_hashes:
                    continue
                
                seen_image_hashes.add(img_hash)
                unique_photos.append((resp.content, caption))
        except Exception as e:
            print(f"[WARN] Gagal proses poster: {e}")

    return unique_photos

def send_albums_from_bytes(photo_items, category_name="Offline"):
    if not photo_items:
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

        # Jeda aman 3 detik antar-album agar tidak kena limit Telegram
        if idx < len(chunks):
            time.sleep(3)

def run_daily_job():
    print("=== MEMULAI UPDATE HARIAN KAJIAN H+0 (MAKS 100 POSTER) ===")
    now = datetime.datetime.now(WIB)
    masehi, hijri = get_dates()

    raw_offline, raw_online = fetch_all_posters(now)
    seen_hashes = set()

    # 1. KAJIAN OFFLINE HARI INI
    unique_offline = download_filter_and_deduplicate(raw_offline, seen_hashes)
    print(f"Total Poster Offline H+0 Ditemukan: {len(unique_offline)}")
    
    if unique_offline:
        pembatas_offline = f"Kajian Offline\n{masehi}\n{hijri}"
        send_message(pembatas_offline)
        send_albums_from_bytes(unique_offline, category_name="Offline")

    # 2. KAJIAN ONLINE HARI INI
    unique_online = download_filter_and_deduplicate(raw_online, seen_hashes)
    print(f"Total Poster Online H+0 Ditemukan: {len(unique_online)}")
    
    if unique_online:
        pembatas_online = f"Kajian Online\n{masehi}\n{hijri}"
        send_message(pembatas_online)
        send_albums_from_bytes(unique_online, category_name="Online")

    print("=== SELESAI UPDATE HARIAN ===")

if __name__ == "__main__":
    run_daily_job()
