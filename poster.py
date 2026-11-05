import os
import re
import json
import time
import html
import hashlib
from io import BytesIO
import requests
from PIL import Image, ImageDraw, ImageFont, ImageStat
import datetime

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID", "@KajianSunnahJakarta")
BUFFER_ACCESS_TOKEN = os.getenv("BUFFER_ACCESS_TOKEN", "").strip()
FB_COOKIES = os.getenv("FB_COOKIES", "")

# Sumber Telegram Resmi (Ditambah channel online harian terpercaya)
SOURCES_TELEGRAM = ["jadwalkajianID", "anbofficial", "firanda_andirja"]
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

MONTH_NAMES_ID = {
    1: ["januari", "jan"],
    2: ["februari", "feb"],
    3: ["maret", "mar"],
    4: ["april", "apr"],
    5: ["mei"],
    6: ["juni", "jun"],
    7: ["juli", "jul"],
    8: ["agustus", "agu", "agt"],
    9: ["september", "sep"],
    10: ["oktober", "okt"],
    11: ["november", "nov"],
    12: ["desember", "des"]
}

def is_map_image(img):
    """Mendeteksi apakah gambar adalah screenshot peta jalan Google Maps"""
    try:
        stat = ImageStat.Stat(img.convert('L'))
        mean_val = stat.mean[0]
        std_val = stat.stddev[0]
        if mean_val > 200 and std_val < 45:
            return True
    except Exception:
        pass
    return False

def apply_center_watermark(img):
    """Watermark 80% transparan elegan di tengah poster"""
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
    """Cover pembatas tanggal minimalis polos (1080x1350)"""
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

    w_sub = bbox_sub[2] - bbox_sub[0]
    draw.text(((w - w_sub) // 2, start_y), text_sub, font=font_sub, fill=(200, 200, 200))

    w_main = bbox_main[2] - bbox_main[0]
    draw.text(((w - w_main) // 2, start_y + h_sub + spacing1), text_main, font=font_main, fill=(255, 255, 255))

    w_hijri = bbox_hijri[2] - bbox_hijri[0]
    draw.text(((w - w_hijri) // 2, start_y + h_sub + spacing1 + h_main + spacing2), text_hijri, font=font_hijri, fill=(218, 185, 120))

    bbox_foot = draw.textbbox((0, 0), text_foot, font=font_foot)
    w_foot = bbox_foot[2] - bbox_foot[0]
    draw.text(((w - w_foot) // 2, h - 120), text_foot, font=font_foot, fill=(120, 120, 120))

    out_io = BytesIO()
    img.save(out_io, format="JPEG", quality=95, subsampling=0, optimize=True)
    return out_io.getvalue()

def upload_temp_image(img_bytes):
    """Unggah cover sementara ke image host yang aman dari pemblokiran GitHub Actions"""
    # Host 1: tmpfiles.org
    try:
        res = requests.post("https://tmpfiles.org/api/v1/upload", files={"file": ("cover.jpg", img_bytes, "image/jpeg")}, timeout=15)
        if res.status_code == 200:
            raw_url = res.json().get("data", {}).get("url")
            if raw_url:
                dl_url = raw_url.replace("tmpfiles.org/", "tmpfiles.org/dl/")
                print(f"[INFO] Upload cover berhasil via tmpfiles: {dl_url}")
                return dl_url
    except Exception as e:
        print(f"[DEBUG] tmpfiles error: {e}")

    # Host 2: envs.sh
    try:
        res = requests.post("https://envs.sh", files={"file": ("cover.jpg", img_bytes, "image/jpeg")}, timeout=15)
        if res.status_code == 200 and res.text.strip().startswith("http"):
            u = res.text.strip()
            print(f"[INFO] Upload cover berhasil via envs.sh: {u}")
            return u
    except Exception as e:
        print(f"[DEBUG] envs.sh error: {e}")

    # Host 3: 0x0.st
    try:
        res = requests.post("https://0x0.st", files={"file": ("cover.jpg", img_bytes, "image/jpeg")}, timeout=15)
        if res.status_code == 200 and res.text.strip().startswith("http"):
            u = res.text.strip()
            print(f"[INFO] Upload cover berhasil via 0x0.st: {u}")
            return u
    except Exception as e:
        print(f"[DEBUG] 0x0.st error: {e}")

    return None

def parse_iso_wib(post_time_iso):
    if not post_time_iso:
        return None
    try:
        clean_iso = post_time_iso.replace('Z', '+00:00')
        return datetime.datetime.fromisoformat(clean_iso).astimezone(WIB)
    except Exception:
        return None

def is_recent_post(post_dt, caption, now):
    """Hanya izinkan postingan hari ini atau rilis tadi malam (>= 18:00 WIB)"""
    if not post_dt:
        return True

    if post_dt.date() == now.date():
        return True

    yesterday_date = now.date() - datetime.timedelta(days=1)
    if post_dt.date() == yesterday_date:
        c = caption.lower()
        hari_names = ['senin', 'selasa', 'rabu', 'kamis', 'jumat', 'sabtu', 'ahad']
        hari_ini = hari_names[now.weekday()]
        if hari_ini in c or f" {now.day} " in f" {c} ":
            return True
        if post_dt.hour >= 18:
            return True
        return False

    return False

def is_not_past_date(caption, now):
    c = caption.lower()

    # 1. Tolak tahun selain tahun ini
    for y in range(2020, now.year):
        if re.search(r'\b' + str(y) + r'\b', c):
            return False

    # 2. Tolak bulan selain bulan ini
    current_month = now.month
    for m_idx, aliases in MONTH_NAMES_ID.items():
        if m_idx != current_month:
            for alias in aliases:
                if re.search(r'\b' + alias + r'\b', c):
                    has_cur_month = any(re.search(r'\b' + cur_a + r'\b', c) for cur_a in MONTH_NAMES_ID[current_month])
                    if not has_cur_month:
                        return False

    # 3. Cek hari lain dalam sepekan
    hari_all = ['senin', 'selasa', 'rabu', 'kamis', 'jumat', "jum'at", 'sabtu', 'ahad', 'minggu']
    hari_ini_idx = now.weekday()
    if hari_ini_idx == 6:
        hari_ini_set = {'ahad', 'minggu'}
    elif hari_ini_idx == 4:
        hari_ini_set = {'jumat', "jum'at"}
    else:
        hari_ini_set = {hari_all[hari_ini_idx]}
        
    hari_lain_set = set(hari_all) - hari_ini_set

    mentioned_other_day = any(re.search(r'\b' + h + r'\b', c) for h in hari_lain_set)
    has_today_day = any(re.search(r'\b' + h + r'\b', c) for h in hari_ini_set)

    if mentioned_other_day and not has_today_day:
        return False

    # 4. Cek angka tanggal beserta bulan
    month_regex = r'(?:jan|feb|mar|apr|mei|jun|jul|agu|agt|sep|okt|nov|des|januari|februari|maret|april|juni|juli|agustus|september|oktober|november|desember)'
    date_matches = re.finditer(r'\b(\d{1,2})\s*(' + month_regex + r')', c)
    for dm in date_matches:
        d_val = int(dm.group(1))
        m_str = dm.group(2)
        target_m = None
        for m_num, m_names in MONTH_NAMES_ID.items():
            if m_str in m_names:
                target_m = m_num
                break
        if target_m and target_m != now.month:
            return False
        if d_val != now.day:
            return False

    return True

def is_single_kajian_detail(caption):
    """Mendeteksi apakah postingan merupakan pengumuman 1 kajian spesifik"""
    c = caption.lower()
    indicators = ["ustadz", "ust.", "narasumber", "pemateri", "tema:", "judul:", "kitab:", "masjid", "pukul", "ba'da"]
    match_count = sum(1 for ind in indicators if ind in c)
    return match_count >= 1

def is_jabodetabek(text):
    t = text.lower()
    header_match = re.search(r'(?:&lt;&lt;|<<)(.*?)(?:&gt;&gt;|>>)', t)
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

def classify_kajian_category(caption):
    """
    Klasifikasi Cerdas Offline vs Online:
    - Jika ada indikator Zoom, Google Meet, Webinar, #kajianonline, atau header << ONLINE >>:
      Prioritaskan sebagai ONLINE jika tidak ada ajakan hadir langsung di masjid fisik Jabodetabek.
    - Jika ada lokasi fisik masjid di Jabodetabek:
      Masuk ke OFFLINE.
    """
    c = caption.lower()

    # 1. Header eksplisit << ONLINE >>
    if re.search(r'(?:&lt;&lt;|<<)\s*online\s*(?:&gt;&gt;|>>)', c):
        return "online"

    # Indikator online komprehensif
    online_keywords = [
        "online", "zoom", "google meet", "webinar", "virtual", "#kajianonline",
        "live zoom", "link zoom", "meeting id", "passcode", "zoom.us", "anb channel"
    ]
    has_online = any(k in c for k in online_keywords)

    # Indikator tempat fisik masjid
    has_physical_masjid = any(m in c for m in [
        "masjid ", "musholla ", "mushola ", "gedung ", "jl.", "jalan ", "lokasi :", "tempat :"
    ])
    has_jabo_region = is_jabodetabek(caption)

    # 2. Jika ada indikator online dan tidak ada alamat masjid fisik: PASTI ONLINE
    if has_online and not has_physical_masjid:
        return "online"

    # 3. Jika tertulis 'kajian online' / 'via zoom' secara tegas (meski ada kota asal panitia): ONLINE
    if any(k in c for k in ["kajian online", "via zoom", "link zoom", "zoom meeting", "google meet"]):
        if not ("hadir di masjid" in c or "hadirlah di masjid" in c or "datang ke masjid" in c):
            return "online"

    # 4. Lokasi fisik di Jabodetabek: OFFLINE
    if has_jabo_region or has_physical_masjid:
        return "offline"

    # 5. Sisa indikator online lainnya: ONLINE
    if has_online:
        return "online"

    return "ignore"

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
    yesterday = now.date() - datetime.timedelta(days=1)

    for source in SOURCES_TELEGRAM:
        url = f"https://t.me/s/{source}"
        print(f"[INFO] Membaca feed Telegram @{source}...")

        current_album_caption = ""
        current_album_dt = None

        for page in range(3):
            if len(raw_offline) >= MAX_POSTERS:
                break

            try:
                r = requests.get(url, headers=headers, timeout=15)
                html_content = r.text
            except Exception as e:
                print(f"[ERROR] Gagal membuka {url}: {e}")
                break

            raw_msgs = re.findall(
                r'<div class=\"tgme_widget_message_wrap[^\"]*\".*?</div>\s*</div>\s*</div>',
                html_content,
                re.DOTALL
            )
            if not raw_msgs:
                break

            for m in reversed(raw_msgs):
                if len(raw_offline) >= MAX_POSTERS:
                    break

                time_match = re.search(r'<time datetime=\"([^\"]+)\"', m)
                if time_match:
                    post_dt = parse_iso_wib(time_match.group(1))
                    if post_dt:
                        current_album_dt = post_dt
                else:
                    post_dt = current_album_dt

                if post_dt and post_dt.date() < yesterday:
                    continue

                text_match = re.search(r'<div class=\"tgme_widget_message_text[^\"]*\"[^>]*>(.*?)</div>', m, re.DOTALL)
                if text_match:
                    clean = html.unescape(re.sub(r'<[^>]+>', ' ', text_match.group(1))).strip()
                    current_album_caption = clean

                if not is_recent_post(post_dt, current_album_caption, now):
                    continue

                if any(bad in current_album_caption.lower() for bad in ["ayam goreng", "mbok berek", "tempat parkir", "denah lokasi"]):
                    continue

                if not is_not_past_date(current_album_caption, now):
                    continue

                photos = re.findall(r'<a[^>]+class=\"[^\"]*tgme_widget_message_photo_wrap[^\"]*\"[^>]+style=\"background-image:url\(\'([^\']+)\'\)\"', m)
                if not photos:
                    photos = re.findall(r'background-image:url\(\'(https://cdn\d*\.telesco\.pe/file/[^\']+)\'\)', m)

                if not photos:
                    continue

                kategori = classify_kajian_category(current_album_caption)

                # Jika kajian tunggal, ambil foto pertama saja agar dokumentasi tidak ikut
                if is_single_kajian_detail(current_album_caption) and len(photos) > 1:
                    photos = [photos[0]]

                for p_url in photos:
                    if p_url in seen_urls:
                        continue
                    seen_urls.add(p_url)

                    if kategori == "offline":
                        raw_offline.append((p_url, current_album_caption))
                    elif kategori == "online":
                        raw_online.append((p_url, current_album_caption))

            post_ids = [int(x) for x in re.findall(r'data-post=\"[^\"]+/(\d+)\"', html_content)]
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
        html_doc = r.text
        img_urls = re.findall(r'href=\"(/photo\.php\?[^\"]+)\"', html_doc)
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
    """Posting otomatis ke Instagram via Buffer GraphQL API resmi"""
    if not buffer_token:
        print("[BUFFER] BUFFER_ACCESS_TOKEN kosong, lewati Instagram.")
        return False

    headers = {
        "Authorization": f"Bearer {buffer_token}",
        "Content-Type": "application/json"
    }

    try:
        # Tahap 1: Ambil Organization ID
        q_acc = "query { account { organizations { id name } } }"
        r_acc = requests.post("https://api.buffer.com", headers=headers, json={"query": q_acc}, timeout=15)
        res_acc = r_acc.json()
        
        if r_acc.status_code != 200 or not res_acc.get("data") or not res_acc["data"].get("account"):
            print(f"[BUFFER] Gagal mengambil account Buffer. Respon API: {r_acc.text}")
            return False

        orgs = res_acc["data"]["account"].get("organizations", [])
        if not orgs:
            print("[BUFFER] Tidak ditemukan organisasi di akun Buffer.")
            return False

        org_id = orgs[0]["id"]
        print(f"[BUFFER] Organization ID ditemukan: {org_id}")

        # Tahap 2: Ambil daftar Channel
        q_ch = f"""
        query {{
          channels(input: {{ organizationId: "{org_id}" }}) {{
            id
            name
            service
          }}
        }}
        """
        r_ch = requests.post("https://api.buffer.com", headers=headers, json={"query": q_ch}, timeout=15)
        res_ch = r_ch.json()
        channels = res_ch.get("data", {}).get("channels", []) if res_ch.get("data") else []

        ig_channel_id = None
        for ch in channels:
            if ch.get("service") == "instagram":
                ig_channel_id = ch.get("id")
                print(f"[BUFFER] Channel Instagram ditemukan: {ch.get('name')} (ID: {ig_channel_id})")
                break

        if not ig_channel_id:
            print(f"[BUFFER] Channel Instagram tidak ditemukan di organisasi ini. Channels: {channels}")
            return False

        # Tahap 3: Publikasikan postingan langsung
        escaped_caption = json.dumps(caption_text)
        escaped_photo_url = json.dumps(photo_url)

        m_post = f"""
        mutation {{
          createPost(
            input: {{
              channelId: "{ig_channel_id}"
              text: {escaped_caption}
              schedulingType: automatic
              mode: shareNow
              assets: [
                {{
                  image: {{
                    url: {escaped_photo_url}
                  }}
                }}
              ]
            }}
          ) {{
            ... on PostActionSuccess {{
              post {{
                id
                status
              }}
            }}
            ... on MutationError {{
              message
            }}
          }}
        }}
        """
        r_post = requests.post("https://api.buffer.com", headers=headers, json={"query": m_post}, timeout=25)
        res_data = r_post.json()

        if res_data.get("data", {}).get("createPost", {}).get("post"):
            pid = res_data["data"]["createPost"]["post"]["id"]
            print(f"[BUFFER SUCCESS] Berhasil memposting ke Instagram via Buffer! Post ID: {pid}")
            return True
        elif res_data.get("data", {}).get("createPost", {}).get("message"):
            print(f"[BUFFER ERROR] MutationError: {res_data['data']['createPost']['message']}")
        else:
            print(f"[BUFFER WARN] Response: {res_data}")

    except Exception as e:
        print(f"[BUFFER ERROR] Exception: {e}")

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

                if is_map_image(img):
                    print(f"[FILTER SKIP] Gambar peta Google Maps diabaikan: {caption[:30]}")
                    continue

                img_hash = hashlib.md5(resp.content).hexdigest()
                if img_hash in seen_image_hashes:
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
    print("=== MEMULAI UPDATE HARIAN KAJIAN (TELEGRAM + INSTAGRAM OPSI B + ZERO LEAK) ===")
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

    # 3. POSTING OTOMATIS KE INSTAGRAM (@kajian_sunnah_jakarta) - OPSI B
    if BUFFER_ACCESS_TOKEN:
        print("[INFO] Menyiapkan Cover Tanggal Minimalis untuk Instagram (Opsi B)...")
        cover_bytes = generate_plain_cover_image(masehi, hijri, now)
        cover_url = upload_temp_image(cover_bytes)

        ig_caption = (
            f"Bismillah, Jadwal Kajian Sunnah Jabodetabek Hari Ini\n"
            f"📅 {masehi} | {hijri}\n\n"
            "Simak jadwal kajian harian lengkap se-Jabodetabek melalui:\n"
            "📲 Telegram: t.me/KajianSunnahJakarta\n"
            "💬 WhatsApp: https://whatsapp.com/channel/0029VantDce89inqachmzE3T\n\n"
            "#kajiansunnah #kajianjakarta #kajianjabodetabek #infokajian #kajiansunnahjakarta #dakwahsunnah #jakartamengaji"
        )

        if cover_url:
            print(f"[INFO] Mengirim cover tanggal ke Instagram Buffer: {cover_url}")
            post_to_buffer_instagram(BUFFER_ACCESS_TOKEN, cover_url, ig_caption)
        elif unique_offline:
            print("[INFO] Cover upload gagal, menggunakan poster kajian offline pertama sebagai cadangan...")
            top_photo_url = unique_offline[0][2]
            post_to_buffer_instagram(BUFFER_ACCESS_TOKEN, top_photo_url, ig_caption)
        elif unique_online:
            print("[INFO] Menggunakan poster kajian online pertama sebagai cadangan...")
            top_photo_url = unique_online[0][2]
            post_to_buffer_instagram(BUFFER_ACCESS_TOKEN, top_photo_url, ig_caption)

    print("=== SELESAI UPDATE HARIAN ===")

if __name__ == "__main__":
    run_daily_job()
