import os
import re
import json
import time
import hashlib
from io import BytesIO
import requests
from PIL import Image, ImageDraw, ImageFont
import datetime

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID", "@KajianSunnahJakarta")
BUFFER_ACCESS_TOKEN = os.getenv("BUFFER_ACCESS_TOKEN", "")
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

def apply_center_watermark(img):
    """Menempelkan watermark halus (80% transparan) tepat di tengah poster"""
    base = img.convert("RGBA")
    w, h = base.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    font_size = max(26, int(w * 0.045))
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size)
    except Exception:
        font = ImageFont.load_default()

    text1 = "Kajian Sunnah Jakarta"
    text2 = "t.me/KajianSunnahJakarta"

    bbox1 = draw.textbbox((0, 0), text1, font=font)
    bbox2 = draw.textbbox((0, 0), text2, font=font)
    tw1, th1 = bbox1[2] - bbox1[0], bbox1[3] - bbox1[1]
    tw2, th2 = bbox2[2] - bbox2[0], bbox2[3] - bbox2[1]

    line_spacing = int(font_size * 0.3)
    total_h = th1 + th2 + line_spacing
    start_y = (h - total_h) // 2

    # Transparan 80% (Opasitas 20% - sangat halus & elegan)
    alpha_text = 51
    alpha_shadow = 30
    shadow_offset = max(2, int(font_size * 0.05))

    x1 = (w - tw1) // 2
    draw.text((x1 + shadow_offset, start_y + shadow_offset), text1, font=font, fill=(0, 0, 0, alpha_shadow))
    draw.text((x1, start_y), text1, font=font, fill=(255, 255, 255, alpha_text))

    y2 = start_y + th1 + line_spacing
    x2 = (w - tw2) // 2
    draw.text((x2 + shadow_offset, y2 + shadow_offset), text2, font=font, fill=(0, 0, 0, alpha_shadow))
    draw.text((x2, y2), text2, font=font, fill=(255, 255, 255, alpha_text))

    watermarked = Image.alpha_composite(base, overlay)
    return watermarked.convert("RGB")

def generate_plain_cover_image(masehi, hijri, now):
    """Membuat cover pembatas tanggal minimalis polos (1080x1350) 100% otomatis via Pillow"""
    w, h = 1080, 1350
    img = Image.new("RGB", (w, h), color=(18, 18, 18))
    draw = ImageDraw.Draw(img)

    try:
        font_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 36)
        font_main = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 66)
        font_hijri = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 44)
        font_foot = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 32)
    except Exception:
        font_sub = font_main = font_hijri = font_foot = ImageFont.load_default()

    text_sub = "J A D W A L   K A J I A N   S U N N A H"
    
    hari_names = ["SENIN", "SELASA", "RABU", "KAMIS", "JUMAT", "SABTU", "AHAD"]
    hari_ini = hari_names[now.weekday()]

    masehi_clean = masehi.replace(" Masehi", "").strip()
    parts = masehi_clean.split("/")
    if len(parts) == 3:
        bulan_names = ["", "JANUARI", "FEBRUARI", "MARET", "APRIL", "MEI", "JUNI", "JULI", "AGUSTUS", "SEPTEMBER", "OKTOBER", "NOVEMBER", "DESEMBER"]
        b_idx = int(parts[1])
        text_main = f"{hari_ini}, {parts[0]} {bulan_names[b_idx]} {parts[2]}"
    else:
        text_main = f"{hari_ini}, {masehi_clean}"

    text_hijri = hijri.replace(" Hijriah", " H").strip()
    text_foot = "@kajian_sunnah_jakarta"

    bbox_sub = draw.textbbox((0, 0), text_sub, font=font_sub)
    bbox_main = draw.textbbox((0, 0), text_main, font=font_main)
    bbox_hijri = draw.textbbox((0, 0), text_hijri, font=font_hijri)

    h_sub = bbox_sub[3] - bbox_sub[1]
    h_main = bbox_main[3] - bbox_main[1]
    h_hijri = bbox_hijri[3] - bbox_hijri[1]

    spacing1 = 50
    spacing2 = 40
    total_h = h_sub + spacing1 + h_main + spacing2 + h_hijri
    start_y = (h - total_h) // 2

    # Gambar Teks Sub Judul
    w_sub = bbox_sub[2] - bbox_sub[0]
    draw.text(((w - w_sub) // 2, start_y), text_sub, font=font_sub, fill=(200, 200, 200))

    # Gambar Teks Tanggal Utama (Putih Bold)
    w_main = bbox_main[2] - bbox_main[0]
    draw.text(((w - w_main) // 2, start_y + h_sub + spacing1), text_main, font=font_main, fill=(255, 255, 255))

    # Gambar Teks Hijriah (Emas Hangat)
    w_hijri = bbox_hijri[2] - bbox_hijri[0]
    draw.text(((w - w_hijri) // 2, start_y + h_sub + spacing1 + h_main + spacing2), text_hijri, font=font_hijri, fill=(218, 185, 120))

    # Gambar Handle Footer
    bbox_foot = draw.textbbox((0, 0), text_foot, font=font_foot)
    w_foot = bbox_foot[2] - bbox_foot[0]
    draw.text(((w - w_foot) // 2, h - 120), text_foot, font=font_foot, fill=(120, 120, 120))

    out_io = BytesIO()
    img.save(out_io, format="JPEG", quality=95, subsampling=0, optimize=True)
    return out_io.getvalue()

def upload_temp_image(img_bytes):
    """Mengunggah cover tanggal ke hosting aman sementara agar Buffer bisa membaca URL gambarnya"""
    try:
        res = requests.post("https://0x0.st", files={"file": ("cover.jpg", img_bytes)}, timeout=15)
        if res.status_code == 200 and res.text.strip().startswith("http"):
            return res.text.strip()
    except Exception:
        pass
    try:
        res = requests.post("https://catbox.moe/user/api.php", data={"reqtype": "fileupload"}, files={"fileToUpload": ("cover.jpg", img_bytes)}, timeout=15)
        if res.status_code == 200 and res.text.strip().startswith("http"):
            return res.text.strip()
    except Exception:
        pass
    return None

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
        
        if dt.date() == now.date():
            return True

        yesterday_date = now.date() - datetime.timedelta(days=1)
        if dt.date() == yesterday_date:
            c = caption.lower()
            hari_names = ['senin', 'selasa', 'rabu', 'kamis', 'jumat', 'sabtu', 'ahad']
            hari_ini = hari_names[now.weekday()]
            if hari_ini in c or f" {now.day} " in f" {c} ":
                return True
            if dt.hour >= 20:
                return True
            return False

        return False
    except Exception:
        return True

def is_not_past_date(caption, now):
    """Filter Ketat Isi Teks: Menolak teks yang menyebut hari kemarin atau tanggal kemarin"""
    c = caption.lower()

    for y in range(2020, now.year):
        if re.search(r'\b' + str(y) + r'\b', c):
            return False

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
    
    if re.search(r'\b' + hari_kemarin_1 + r'\b', c) or re.search(r'\b' + hari_kemarin_2 + r'\b', c):
        if not re.search(r'\b' + hari_ini_name + r'\b', c):
            return False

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

                if not is_recent_post(post_time_iso, current_album_caption, now):
                    continue

                if any(bad in current_album_caption.lower() for bad in ["ayam goreng", "mbok berek", "tempat parkir"]):
                    continue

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

def post_to_buffer_instagram(buffer_token, photo_url, caption_text):
    """Posting otomatis ke Instagram via Buffer API"""
    if not buffer_token:
        print("[INFO] BUFFER_ACCESS_TOKEN tidak diatur, melewati posting Instagram.")
        return False
        
    try:
        prof_resp = requests.get(
            "https://api.bufferapp.com/1/profiles.json",
            params={"access_token": buffer_token},
            timeout=15
        )
        if prof_resp.status_code != 200:
            print(f"[WARN] Gagal mendapatkan profil Buffer: {prof_resp.status_code} - {prof_resp.text}")
            return False
            
        profiles = prof_resp.json()
        ig_profile_id = None
        for p in profiles:
            if p.get("service") == "instagram":
                ig_profile_id = p.get("id")
                print(f"[INFO] Ditemukan akun Instagram di Buffer: @{p.get('formatted_username')} (ID: {ig_profile_id})")
                break
                
        if not ig_profile_id:
            print("[WARN] Profil Instagram tidak ditemukan di daftar channel Buffer kamu.")
            return False
            
        payload = {
            "access_token": buffer_token,
            "profile_ids[]": [ig_profile_id],
            "text": caption_text,
            "now": True,
            "media[photo]": photo_url
        }
        res = requests.post(
            "https://api.bufferapp.com/1/updates/create.json",
            data=payload,
            timeout=25
        )
        if res.status_code == 200:
            print("[SUCCESS] Berhasil memposting ke Instagram via Buffer!")
            return True
        else:
            print(f"[ERROR] Gagal posting ke Instagram Buffer: {res.status_code} - {res.text}")
            return False
    except Exception as e:
        print(f"[ERROR] Buffer exception: {e}")
        return False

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
    """Menolak gambar low-res (<700px), menempelkan watermark 80% transparan di tengah, dan menyimpan format HD"""
    unique_photos = []
    
    for p_url, caption in photo_tuples:
        if len(unique_photos) >= MAX_POSTERS:
            break
        try:
            resp = requests.get(p_url, timeout=15)
            if resp.status_code == 200:
                img = Image.open(BytesIO(resp.content))
                w, h = img.size

                if w < 700 and h < 700:
                    continue

                if w > h * 1.05:
                    continue

                img_hash = hashlib.md5(resp.content).hexdigest()
                if img_hash in seen_image_hashes:
                    print(f"[REDUNDANT SKIP] Poster duplikat dilewati: {caption[:30]}")
                    continue
                seen_image_hashes.add(img_hash)

                watermarked_img = apply_center_watermark(img)

                out_io = BytesIO()
                watermarked_img.save(out_io, format="JPEG", quality=95, subsampling=0, optimize=True)
                hd_bytes = out_io.getvalue()

                unique_photos.append((hd_bytes, caption, p_url))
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
        for i, item in enumerate(chunk):
            img_bytes = item[0]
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
                print(f"[SUCCESS] Album {category_name} #{idx} ({len(media)} poster HD) terkirim.")
            else:
                print(f"[ERROR] Telegram API Error: {r.status_code} - {r.text}")
        except Exception as e:
            print(f"[ERROR] Gagal kirim album {category_name} #{idx}: {e}")

        if idx < len(chunks):
            time.sleep(3)

def run_daily_job():
    print("=== MEMULAI UPDATE HARIAN KAJIAN (TELEGRAM + INSTAGRAM OPSI B + HD) ===")
    now = datetime.datetime.now(WIB)
    masehi, hijri = get_dates()

    seen_urls = set()
    seen_hashes = set()

    tele_offline, tele_online = fetch_telegram_posters(now, seen_urls)
    fb_offline, fb_online = fetch_facebook_profile_posters(now, seen_urls)

    all_raw_offline = tele_offline + fb_offline
    all_raw_online = tele_online + fb_online

    # 1. KAJIAN OFFLINE HARI INI KE TELEGRAM
    unique_offline = download_filter_and_deduplicate(all_raw_offline, seen_hashes)
    print(f"Total Poster Offline HD: {len(unique_offline)}")
    
    if unique_offline:
        if now.weekday() == 4:
            judul_offline = "Kajian Offline & Khutbah Jumat"
        else:
            judul_offline = "Kajian Offline"

        pembatas_offline = f"{judul_offline}\n{masehi}\n{hijri}"
        send_message(pembatas_offline)
        send_albums_from_bytes(unique_offline, category_name="Offline")

    # 2. KAJIAN ONLINE HARI INI KE TELEGRAM
    unique_online = download_filter_and_deduplicate(all_raw_online, seen_hashes)
    print(f"Total Poster Online HD: {len(unique_online)}")
    
    if unique_online:
        pembatas_online = f"Kajian Online\n{masehi}\n{hijri}"
        send_message(pembatas_online)
        send_albums_from_bytes(unique_online, category_name="Online")

    # 3. POSTING OTOMATIS KE INSTAGRAM (@kajian_sunnah_jakarta) - OPSI B (COVER PENANDA HARI)
    if BUFFER_ACCESS_TOKEN:
        print("[INFO] Menyiapkan Cover Tanggal Minimalis untuk Instagram (Opsi B)...")
        cover_bytes = generate_plain_cover_image(masehi, hijri, now)
        cover_url = upload_temp_image(cover_bytes)

        if cover_url:
            ig_caption = (
                f"Bismillah, Jadwal Kajian Sunnah Jabodetabek Hari Ini\n"
                f"📅 {masehi} | {hijri}\n\n"
                "Simak jadwal kajian harian lengkap se-Jabodetabek melalui:\n"
                "📲 Telegram: t.me/KajianSunnahJakarta\n"
                "💬 WhatsApp: https://whatsapp.com/channel/0029VantDce89inqachmzE3T\n\n"
                "#kajiansunnah #kajianjakarta #kajianjabodetabek #infokajian #kajiansunnahjakarta #dakwahsunnah #jakartamengaji"
            )
            post_to_buffer_instagram(BUFFER_ACCESS_TOKEN, cover_url, ig_caption)
        elif unique_offline:
            top_photo_url = unique_offline[0][2]
            post_to_buffer_instagram(BUFFER_ACCESS_TOKEN, top_photo_url, "Jadwal Kajian Sunnah Hari Ini")

    print("=== SELESAI UPDATE HARIAN ===")

if __name__ == "__main__":
    run_daily_job()
