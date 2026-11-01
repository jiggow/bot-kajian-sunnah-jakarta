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
FB_COOKIES = os.getenv("FB_COOKIES", "")

# Sumber Telegram Resmi (Jadwal Kajian Umum + ANB Official Ustadz Ammi Nur Baits)
SOURCES_TELEGRAM = ["jadwalkajianID", "anbofficial"]
FB_PROFILE_ID = "61577626051161"

MAX_POSTERS = 200
WIB = datetime.timezone(datetime.timedelta(hours=7))

JABODETABEK_REGIONS = [
    # Jakarta
    "jakarta", "jaksel", "jaktim", "jakbar", "jakpus", "jakut", "dki",
    "tebet", "kuningan", "kebayoran", "blok m", "cempaka putih", "pondok kelapa",
    "ceger", "cilangkap", "rawamangun", "matraman", "pasar minggu", "kalibata",
    "jagakarsa", "mampang", "pancoran", "setiabudi", "tanah abang", "kelapa gading",
    "sunter", "kemayoran", "palmerah", "kebon jeruk", "kembangan", "grogol", "krukut",
    # Bogor & Sekitarnya
    "bogor", "cibinong", "cileungsi", "sentul", "gunung putri", "bojonggede",
    "parung", "sukaraja", "dramaga", "ciawi", "jonggol",
    # Depok
    "depok", "cinere", "sawangan", "margonda", "cimanggis", "beji", "sukmajaya",
    "cilodong", "tapos", "bojongsari", "citayam", "pekapuran", "sukatani",
    # Tangerang & Tangsel
    "tangerang", "tangsel", "tang-sel", "bsd", "bintaro", "ciputat", "pamulang",
    "serpong", "ciledug", "karawaci", "alam sutera", "gading serpong", "curug",
    # Bekasi
    "bekasi", "cikarang", "tambun", "cibitung", "pondok gede", "jatiasih",
    "mustika jaya", "rawajitu", "pekayon", "summarecon bekasi", "galaxy",
    "jatibening", "dukuh zamrud", "harapan indah", "kranji", "bintara", "jatimulya",
    # Perbatasan
    "cibubur", "raffles hills"
]

LUAR_REGIONS = [
    "bandung", "surabaya", "semarang", "yogyakarta", "jogja", "bantul", "sleman",
    "kulon progo", "gunungkidul", "klaten", "solo", "surakarta", "malang", "cirebon",
    "tasikmalaya", "garut", "sukabumi", "cianjur", "serang", "cilegon", "pandeglang",
    "lebak", "medan", "padang", "pekanbaru", "palembang", "lampung", "aceh", "batam",
    "makassar", "banjarmasin", "samarinda", "balikpapan", "pontianak", "manado", "bali",
    "denpasar", "lombok", "mataram", "jember", "banyuwangi", "kediri"
]

def is_recent_post(post_time_iso, caption, now):
    """
    Aturan Ketat Waktu Rilis:
    1. Postingan hari ini (sejak jam 00:00 WIB) -> SELALU LOLOS.
    2. Postingan kemarin siang/sore (sebelum jam 20:00 WIB) -> 100% PASTI KAJIAN KEMARIN, TOLAK!
    3. Postingan kemarin malam (jam 20:00 WIB ke atas) -> Lolos jika untuk jadwal subuh/pagi ini.
    """
    if not post_time_iso:
        return True
    try:
        dt = datetime.datetime.fromisoformat(post_time_iso.replace('Z', '+00:00')).astimezone(WIB)
        
        # Jika postingan rilis hari ini
        if dt.date() == now.date():
            return True

        # Jika postingan rilis kemarin
        yesterday_date = now.date() - datetime.timedelta(days=1)
        if dt.date() == yesterday_date:
            # Jika teks secara eksplisit menyebutkan hari ini -> Lolos
            c = caption.lower()
            hari_names = ['senin', 'selasa', 'rabu', 'kamis', 'jumat', 'sabtu', 'ahad']
            hari_ini = hari_names[now.weekday()]
            if hari_ini in c or f" {now.day} " in f" {c} ":
                return True
            # Jika tidak menyebut hari ini, HANYA izinkan postingan yang rilis tadi malam (>= jam 20:00 WIB)
            if dt.hour >= 20:
                return True
            # Postingan kemarin siang/sore (jam 12.00 - 19.59) PASTI jadwal kemarin -> TOLAK!
            return False

        # Lebih dari kemarin -> TOLAK MUTLAK
        return False
    except Exception:
        return True

def is_not_past_date(caption, now):
    """Filter Ketat Isi Teks: Menolak teks yang menyebut hari kemarin atau tanggal kemarin"""
    c = caption.lower()

    # 1. Tolak tahun lama
    for y in range(2020, now.year):
        if re.search(r'\b' + str(y) + r'\b', c):
            return False

    # 2. Cek nama hari kemarin
    hari_map = {
        0: ('senin', 'ahad', 'minggu'),
        1: ('selasa', 'senin', 'senin'),
        2: ('rabu', 'selasa', 'selasa'),
        3: ('kamis', 'rabu', 'rabu'),
        4: ('jumat', 'kamis', 'kamis'),
        5: ('sabtu', 'jumat', 'jumat'),
        6: ('ahad', 'sabtu', 'sabtu')
    }
    hari_ini_name, hari_kemarin_1, hari_kemarin_2 = hari_map[now.weekday()]
    
    # Jika teks menyebut hari kemarin dan TIDAK menyebut hari ini -> JADWAL KEMARIN!
    if re.search(r'\b' + hari_kemarin_1 + r'\b', c) or re.search(r'\b' + hari_kemarin_2 + r'\b', c):
        if not re.search(r'\b' + hari_ini_name + r'\b', c):
            return False

    # 3. Cek tanggal kemarin (misal tanggal 1 ketika hari ini tanggal 2)
    kemarin_date = (now - datetime.timedelta(days=1)).day
    pola_kemarin = r'\b' + str(kemarin_date) + r'\s*(?:jan|feb|mar|apr|mei|jun|jul|agu|agt|sep|okt|nov|des|[/\.-])'
    if re.search(pola_kemarin, c):
        pola_hari_ini = r'\b' + str(now.day) + r'\s*(?:jan|feb|mar|apr|mei|jun|jul|agu|agt|sep|okt|nov|des|[/\.-])'
        if not re.search(pola_hari_ini, c):
            return False

    return True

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

def is_online_kajian(caption):
    c = caption.lower()
    keywords = [
        "kajian online", "khusus online", "<< online", "online >>",
        "zoom id", "id zoom", "link zoom", "id rapat", "hanya online",
        "live streaming zoom", "halaqah virtual", "virtual adab", "via zoom",
        "#kajianonline", "meeting id", "anb channel"
    ]
    return any(k in c for k in keywords)

def get_dates():
    now = datetime.datetime.now(WIB)
    masehi_str = now.strftime("%d/%m/%Y") + " Masehi"

    # Perhitungan Hijriah Otomatis Lokal (Anti-Timeout & Otomatis Bertambah Setiap Hari)
    anchor_greg = datetime.date(2026, 10, 31)
    anchor_hijri_day = 20
    anchor_hijri_month = 5
    anchor_hijri_year = 1448

    delta_days = (now.date() - anchor_greg).days
    cur_d = anchor_hijri_day + delta_days
    cur_m = anchor_hijri_month
    cur_y = anchor_hijri_year

    month_lengths = {1: 30, 2: 29, 3: 30, 4: 29, 5: 30, 6: 29, 7: 30, 8: 29, 9: 30, 10: 29, 11: 30, 12: 29}

    while cur_d > month_lengths.get(cur_m, 30):
        cur_d -= month_lengths.get(cur_m, 30)
        cur_m += 1
        if cur_m > 12:
            cur_m = 1
            cur_y += 1

    while cur_d < 1:
        cur_m -= 1
        if cur_m < 1:
            cur_m = 12
            cur_y -= 1
        cur_d += month_lengths.get(cur_m, 30)

    hijri_str = f"{cur_d:02d}/{cur_m:02d}/{cur_y} Hijriah"
    return masehi_str, hijri_str

def fetch_telegram_posters(now, seen_urls):
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
    raw_offline = []
    raw_online = []

    for source in SOURCES_TELEGRAM:
        url = f"https://t.me/s/{source}"
        print(f"[INFO] Membaca feed Telegram @{source}...")

        current_album_caption = ""
        current_album_is_jabo = False

        for page in range(15):
            if len(raw_offline) >= MAX_POSTERS:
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

            for m in raw_msgs:
                if len(raw_offline) >= MAX_POSTERS:
                    break

                time_match = re.search(r'<time datetime=\"([^\"]+)\"', m)
                post_time_iso = time_match.group(1) if time_match else ""

                text_match = re.search(r'<div class=\"tgme_widget_message_text[^\"]*\"[^>]*>(.*?)</div>', m, re.DOTALL)
                if text_match:
                    clean = re.sub(r'<[^>]+>', ' ', text_match.group(1)).strip()
                    current_album_caption = clean
                    current_album_is_jabo = is_jabodetabek(clean)

                # 1. FILTER WAKTU RILIS: Menolak postingan kemarin siang/sore
                if not is_recent_post(post_time_iso, current_album_caption, now):
                    continue

                if any(bad in current_album_caption.lower() for bad in ["ayam goreng", "mbok berek", "tempat parkir"]):
                    continue

                # 2. FILTER TEKS: Menolak postingan yang menyebut nama/tanggal kemarin
                if not is_not_past_date(current_album_caption, now):
                    continue

                photos = re.findall(r'<a[^>]+class=\"[^\"]*tgme_widget_message_photo_wrap[^\"]*\"[^>]+style=\"background-image:url\(\'([^\']+)\'\)\"', m)
                if not photos:
                    photos = re.findall(r'background-image:url\(\'(https://cdn\d*\.telesco\.pe/file/[^\']+)\'\)', m)

                if not photos:
                    continue

                is_online = is_online_kajian(current_album_caption)

                for p_url in photos:
                    if p_url in seen_urls:
                        continue
                    seen_urls.add(p_url)

                    if is_online:
                        raw_online.append((p_url, current_album_caption))
                    elif current_album_is_jabo:
                        raw_offline.append((p_url, current_album_caption))

            post_ids = [int(x) for x in re.findall(r'data-post=\"[^\"]+/(\d+)\"', html)]
            if not post_ids:
                break

            min_id = min(post_ids)
            url = f"https://t.me/s/{source}?before={min_id}"

    return raw_offline, raw_online

def fetch_facebook_profile_posters(now, seen_urls):
    raw_offline = []
    raw_online = []

    if not FB_COOKIES:
        return raw_offline, raw_online

    url = f"https://m.facebook.com/profile.php?id={FB_PROFILE_ID}"
    headers = {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15",
        "Cookie": FB_COOKIES
    }

    try:
        r = requests.get(url, headers=headers, timeout=20)
        html = r.text
        img_urls = re.findall(r'href=\"(/photo\.php\?[^\"]+)\"', html)
        for link in img_urls:
            full_img_page = f"https://m.facebook.com{link}"
            r_img = requests.get(full_img_page, headers=headers, timeout=10)
            src_match = re.search(r'src=\"(https://scontent[^\"]+)\"', r_img.text)
            if src_match:
                p_url = src_match.group(1).replace("&amp;", "&")
                if p_url not in seen_urls:
                    seen_urls.add(p_url)
                    raw_offline.append((p_url, "Kajian Facebook Profile"))
    except Exception as e:
        print(f"[ERROR] Gagal membaca Facebook Profile: {e}")

    return raw_offline, raw_online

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
    """Filter Ketat HD & Anti-Duplikat: Menolak gambar <700px dan mengoptimasi teks tajam"""
    unique_photos = []
    
    for p_url, caption in photo_tuples:
        if len(unique_photos) >= MAX_POSTERS:
            break
        try:
            resp = requests.get(p_url, timeout=15)
            if resp.status_code == 200:
                img = Image.open(BytesIO(resp.content))
                w, h = img.size

                # 1. STANDAR RESOLUSI TINGGI (Minimal 700px agar tulisan/nomor kontak tajam di HP)
                if w < 700 and h < 700:
                    continue

                # 2. BUANG FOTO DOKUMENTASI RUANGAN / RESTORAN (Landscape Melebar)
                if w > h * 1.05:
                    continue

                # 3. DEDUPLIKASI SIDIK JARI GAMBAR (MD5 HASH)
                img_hash = hashlib.md5(resp.content).hexdigest()
                if img_hash in seen_image_hashes:
                    print(f"[REDUNDANT SKIP] Poster duplikat dilewati: {caption[:30]}")
                    continue
                seen_image_hashes.add(img_hash)

                # 4. OPTIMASI FORMAT HD DENGAN CHROMA SUBSAMPLING 0 (Teks Arab & font kecil tajam tanpa blur)
                out_io = BytesIO()
                img.convert("RGB").save(out_io, format="JPEG", quality=95, subsampling=0, optimize=True)
                hd_bytes = out_io.getvalue()

                unique_photos.append((hd_bytes, caption))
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
            r = requests.post(url, data=data, files=files, timeout=50)
            if r.status_code == 200:
                print(f"[SUCCESS] Album {category_name} #{idx} ({len(media)} poster HD tajam) terkirim.")
            else:
                print(f"[ERROR] Telegram API Error: {r.status_code} - {r.text}")
        except Exception as e:
            print(f"[ERROR] Gagal kirim album {category_name} #{idx}: {e}")

        # Jeda 3 detik antar-album
        if idx < len(chunks):
            time.sleep(3)

def run_daily_job():
    print("=== MEMULAI UPDATE HARIAN KAJIAN (ZERO YESTERDAY LEAK + ULTRA HD) ===")
    now = datetime.datetime.now(WIB)
    masehi, hijri = get_dates()

    seen_urls = set()
    seen_hashes = set()

    tele_offline, tele_online = fetch_telegram_posters(now, seen_urls)
    fb_offline, fb_online = fetch_facebook_profile_posters(now, seen_urls)

    all_raw_offline = tele_offline + fb_offline
    all_raw_online = tele_online + fb_online

    # 1. KAJIAN OFFLINE HARI INI
    unique_offline = download_filter_and_deduplicate(all_raw_offline, seen_hashes)
    print(f"Total Poster Offline HD: {len(unique_offline)}")
    
    if unique_offline:
        # ATURAN HARI JUMAT
        if now.weekday() == 4:
            judul_offline = "Kajian Offline & Khutbah Jumat"
        else:
            judul_offline = "Kajian Offline"

        pembatas_offline = f"{judul_offline}\n{masehi}\n{hijri}"
        send_message(pembatas_offline)
        send_albums_from_bytes(unique_offline, category_name="Offline")

    # 2. KAJIAN ONLINE HARI INI
    unique_online = download_filter_and_deduplicate(all_raw_online, seen_hashes)
    print(f"Total Poster Online HD: {len(unique_online)}")
    
    if unique_online:
        pembatas_online = f"Kajian Online\n{masehi}\n{hijri}"
        send_message(pembatas_online)
        send_albums_from_bytes(unique_online, category_name="Online")

    print("=== SELESAI UPDATE HARIAN ===")

if __name__ == "__main__":
    run_daily_job()
