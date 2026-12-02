# Notifikasi Jadwal KA Selatan Purwokerto (GitHub Actions + Telegram)

Sistem otomatis yang berjalan di **GitHub Actions** (tetap berjalan meski laptop/HP mati) untuk mengambil jadwal terbaru Stasiun Purwokerto (PWT) dari [168railway.com](https://168railway.com/jadwal-stasiun/purwokerto) dan mengirimkan ringkasan ke **Telegram pribadi** agar Anda bisa menghindari palang pintu kereta (JPL) di sisi selatan Stasiun Purwokerto.

## Jadwal Pengiriman Otomatis

| Waktu Kirim (WIB) | Cron UTC (GitHub Actions) | Slot | Rentang Jadwal Dipantau |
| :--- | :--- | :--- | :--- |
| **06:00 WIB** | `0 23 * * *` | `pagi` | **07:30 – 08:30 WIB** (setengah 8 – setengah 9) |
| **14:00 WIB** | `0 7 * * *` | `sore` | **15:30 – 16:30 WIB** (setengah 4 – setengah 5) |

## Fitur Utama
- **Otomatis tarik data dari `168railway.com/jadwal-stasiun/purwokerto`** setiap kali berjalan (mencakup **Kereta Penumpang** maupun **Kereta Api Barang** yang melintas langsung).
- **Filter khusus sisi selatan Stasiun Purwokerto:**
  - Menyertakan kereta yang **berangkat/melintas menuju selatan** (arah Kroya/Yogyakarta/Surabaya/Malang/Bandung) dan yang **datang/melintas dari selatan** menuju Purwokerto — karena keduanya menutup palang pintu selatan.
  - Mengecualikan kereta yang hanya memakai jalur utara (mis. `Tegal → Purwokerto`, `Gambir → Purwokerto`).
  - *(Jika hanya ingin kereta yang berangkat menuju selatan saja, ubah `MODE_ARAH` menjadi `hanya_ke_selatan` di file workflow).*
- **Estimasi jam rawan palang tutup & jendela waktu relatif aman melintas.**
- **Tanpa library tambahan** (100% Python standar), cepat & ringan.

---

## Cara Setup di GitHub (Gratis)

### 1. Buat Bot Telegram & Ambil Chat ID
1. Chat **`@BotFather`** di Telegram → kirim `/newbot` → ikuti instruksi → simpan **`TELEGRAM_BOT_TOKEN`**.
2. Buka bot baru Anda → klik **Start**.
3. Chat **`@userinfobot`** → klik **Start** → catat angka **Id** sebagai **`TELEGRAM_CHAT_ID`**.

### 2. Upload Project ke Repository GitHub
1. Buat repository baru di GitHub (boleh **Private** atau **Public**; untuk akun gratis, repo public mendapat kuota Actions tanpa batas, sedangkan repo private mendapat 2.000 menit/bulan — script ini hanya memakai ~10 menit/bulan).
2. Push seluruh isi folder ini ke branch **`main`**:
   ```bash
   git init -b main
   git add .
   git commit -m "Setup notifikasi jadwal KA selatan Purwokerto"
   git remote add origin https://github.com/<USERNAME>/<NAMA-REPO>.git
   git push -u origin main
   ```

### 3. Simpan Token di GitHub Secrets
1. Buka repository Anda di GitHub → klik tab **Settings**.
2. Pilih menu **Secrets and variables → Actions**.
3. Klik **New repository secret** dan tambahkan dua secret berikut:
   - Name: `TELEGRAM_BOT_TOKEN` → Value: *(token dari BotFather)*
   - Name: `TELEGRAM_CHAT_ID` → Value: *(chat ID pribadi Anda)*

### 4. Uji Coba Manual dari GitHub Actions
1. Buka tab **Actions** di repository GitHub Anda.
2. Pilih workflow **Notifikasi Jadwal KA Selatan Purwokerto**.
3. Klik **Run workflow** → pilih `pagi` atau `sore` → klik **Run workflow**.
4. Tunggu ~15 detik dan cek Telegram Anda!

---

## Uji Coba Lokal (Opsional)
Anda bisa mengetes langsung di terminal tanpa mengirim pesan Telegram dengan `--dry-run`:
```bash
python scripts/notify_ka.py --slot pagi --dry-run
python scripts/notify_ka.py --slot sore --dry-run
```

## Catatan Operasional GitHub Actions
- **Variasi waktu cron:** GitHub Actions dapat mengalami antrean 3–15 menit pada jam padat, jadi notifikasi 06:00 WIB bisa masuk sekitar 06:00–06:15 WIB (masih jauh sebelum rentang 07:30–08:30 WIB), dan 14:00 WIB sekitar 14:00–14:15 WIB (jauh sebelum 15:30–16:30 WIB).
- **Batas inaktivitas 60 hari:** GitHub menonaktifkan workflow terjadwal secara otomatis jika tidak ada commit baru selama 60 hari. GitHub akan mengirim email pemberitahuan, dan Anda cukup klik tombol **Enable workflow** di tab Actions untuk mengaktifkannya kembali.
