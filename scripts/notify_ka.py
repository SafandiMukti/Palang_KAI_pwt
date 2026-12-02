#!/usr/bin/env python3
"""
Notifikasi Telegram Jadwal Kereta Api Sisi Selatan Stasiun Purwokerto (PWT)
Sumber data: https://168railway.com/jadwal-stasiun/purwokerto

Dirancang untuk membantu menghindari palang pintu kereta (JPL) di sisi selatan
Stasiun Purwokerto pada dua rentang waktu harian:
- Pengiriman 06:00 WIB (slot pagi) -> jadwal kisaran 07:30 - 08:30 WIB
- Pengiriman 14:00 WIB (slot sore) -> jadwal kisaran 15:30 - 16:30 WIB
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import List, Optional, Tuple

SOURCE_URL = "https://168railway.com/jadwal-stasiun/purwokerto"
WIB = timezone(timedelta(hours=7))

# Konfigurasi slot jadwal
SLOTS = {
    "pagi": {
        "label": "Pagi",
        "start": "07:30",
        "end": "08:30",
    },
    "sore": {
        "label": "Sore",
        "start": "15:30",
        "end": "16:30",
    },
}

# Estimasi selisih waktu dari Stasiun Purwokerto ke palang pintu selatan (menit)
OFFSET_BERANGKAT_SELATAN = int(os.getenv("OFFSET_BERANGKAT_SELATAN", "3"))
OFFSET_DATANG_SELATAN = int(os.getenv("OFFSET_DATANG_SELATAN", "3"))
OFFSET_LANGSUNG = int(os.getenv("OFFSET_LANGSUNG", "2"))

# Buffer waktu palang pintu mulai menutup sebelum & terbuka sesudah kereta melintas (menit)
BUFFER_SEBELUM_MENIT = int(os.getenv("BUFFER_SEBELUM_MENIT", "4"))
BUFFER_SESUDAH_MENIT = int(os.getenv("BUFFER_SESUDAH_MENIT", "3"))

# Mode filter arah:
# - "semua_selatan"   : semua kereta yang menutup palang pintu selatan
#                       (baik berangkat ke selatan maupun datang dari selatan)
# - "hanya_ke_selatan": hanya kereta yang berangkat/melintas menuju selatan
MODE_ARAH = os.getenv("MODE_ARAH", "semua_selatan").strip().lower()

# Stasiun yang berada di jalur UTARA dari Purwokerto (via Bumiayu / Prupuk / Cirebon / Tegal)
NORTH_STATIONS = {
    "tegal",
    "slawi",
    "brebes",
    "pekalongan",
    "pemalang",
    "semarang tawang",
    "semarang poncol",
    "bumiayu",
    "prupuk",
    "ketanggungan",
    "cirebon",
    "cirebon prujakan",
    "jatibarang",
    "cikampek",
    "karawang",
    "bekasi",
    "jatinegara",
    "pasar senen",
    "gambir",
    "jakarta kota",
    "jakarta gudang",
    "kampung bandan",
    "tanjung priok",
}

# Stasiun yang berada di jalur SELATAN dari Purwokerto (via Notog / Kebasen / Kroya)
SOUTH_STATIONS = {
    "notog",
    "kebasen",
    "kroya",
    "maos",
    "cilacap",
    "gumilir",
    "sidareja",
    "banjar",
    "tasikmalaya",
    "ciamis",
    "kiaracondong",
    "bandung",
    "gombong",
    "kebumen",
    "kutoarjo",
    "yogyakarta",
    "lempuyangan",
    "klaten",
    "purwosari",
    "solo balapan",
    "solo jebres",
    "madiun",
    "nganjuk",
    "kertosono",
    "jombang",
    "mojokerto",
    "kediri",
    "tulungagung",
    "blitar",
    "malang",
    "surabaya gubeng",
    "surabaya pasarturi",
    "sidoarjo",
    "bangil",
    "jember",
    "ketapang",
}

HARI_ID = [
    "Senin",
    "Selasa",
    "Rabu",
    "Kamis",
    "Jumat",
    "Sabtu",
    "Minggu",
]

BULAN_ID = [
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "Mei",
    "Jun",
    "Jul",
    "Agu",
    "Sep",
    "Okt",
    "Nov",
    "Des",
]


@dataclass
class TrainCrossing:
    nama_ka: str
    nomor_ka: str
    jenis: str
    relasi: str
    arah_kode: str          # "ke_selatan" | "dari_selatan"
    arah_label: str
    berhenti: str
    jam_pwt: str
    jam_pwt_label: str      # "Berangkat" | "Tiba" | "Langsung"
    est_palang_menit: int
    rawan_mulai_menit: int
    rawan_selesai_menit: int


class ScheduleTableParser(HTMLParser):
    """Parser ringan untuk <tbody id='schedule-body'> di 168railway.com."""

    def __init__(self) -> None:
        super().__init__()
        self.in_tbody = False
        self.in_tr = False
        self.in_td = False
        self.current_row: List[str] = []
        self.current_cell: List[str] = []
        self.rows: List[List[str]] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        attr_dict = dict(attrs)
        if tag == "tbody" and attr_dict.get("id") == "schedule-body":
            self.in_tbody = True
        elif self.in_tbody and tag == "tr":
            cls = attr_dict.get("class") or ""
            if "schedule-row" in cls:
                self.in_tr = True
                self.current_row = []
        elif self.in_tr and tag == "td":
            self.in_td = True
            self.current_cell = []
        elif self.in_td and tag in ("small", "br"):
            self.current_cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag == "tbody" and self.in_tbody:
            self.in_tbody = False
        elif tag == "tr" and self.in_tr:
            self.in_tr = False
            if len(self.current_row) >= 7:
                self.rows.append(self.current_row)
        elif tag == "td" and self.in_td:
            self.in_td = False
            text = re.sub(r"\s+", " ", "".join(self.current_cell)).strip()
            self.current_row.append(text)

    def handle_data(self, data: str) -> None:
        if self.in_td:
            self.current_cell.append(data)


def to_minutes(time_str: str) -> Optional[int]:
    m = re.match(r"^(\d{1,2})[:.](\d{2})$", (time_str or "").strip())
    if not m:
        return None
    h, mn = int(m.group(1)), int(m.group(2))
    if 0 <= h <= 23 and 0 <= mn <= 59:
        return h * 60 + mn
    return None


def fmt_minutes(total_minutes: int) -> str:
    total_minutes = total_minutes % (24 * 60)
    return f"{total_minutes // 60:02d}:{total_minutes % 60:02d}"


def fetch_html(url: str) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; PurwokertoRailNotifier/1.0; +https://github.com)",
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
    }
    last_err: Optional[Exception] = None
    for attempt in range(1, 4):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=25) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"HTTP {resp.status}")
                return resp.read().decode("utf-8", errors="replace")
        except Exception as exc:
            last_err = exc
            if attempt < 3:
                time.sleep(attempt * 3)
    raise RuntimeError(f"Gagal mengambil data dari {url}: {last_err}")


def classify_station(name: str) -> str:
    key = name.strip().lower()
    if key == "purwokerto":
        return "pwt"
    if key in SOUTH_STATIONS:
        return "south"
    if key in NORTH_STATIONS:
        return "north"
    return "unknown"


def split_train_name(raw_name: str) -> Tuple[str, str]:
    m = re.search(r"\b(KA\s+[A-Za-z0-9\-]+)\s*$", raw_name)
    if m:
        nomor = m.group(1).strip()
        nama = raw_name[: m.start()].strip()
        return nama, nomor
    return raw_name.strip(), "-"


def parse_crossings(page_html: str, start_min: int, end_min: int) -> List[TrainCrossing]:
    parser = ScheduleTableParser()
    parser.feed(page_html)

    if not parser.rows:
        raise RuntimeError(
            "Tabel jadwal (#schedule-body) tidak ditemukan atau kosong di 168railway.com."
        )

    crossings: List[TrainCrossing] = []

    for row in parser.rows:
        jam_utama, raw_nama, jenis, relasi, tiba_str, brkt_str, berhenti = row[:7]
        nama_ka, nomor_ka = split_train_name(raw_nama)

        parts = [p.strip() for p in re.split(r"\s*→\s*|\s*->\s*", relasi)]
        if len(parts) != 2:
            continue
        asal_side = classify_station(parts[0])
        tujuan_side = classify_station(parts[1])

        is_langsung = berhenti.strip().lower() == "langsung"
        is_serayu = "serayu" in nama_ka.lower()

        arah_kode: Optional[str] = None
        arah_label = ""
        jam_ref_str = ""
        jam_pwt_label = ""
        est_menit: Optional[int] = None

        # Kasus 1: Kereta menuju jalur selatan (tujuan di selatan, atau KA Serayu keluar PWT)
        if tujuan_side == "south" or (is_serayu and asal_side == "pwt"):
            arah_kode = "ke_selatan"
            if is_langsung:
                jam_ref_str = jam_utama
                jam_pwt_label = "Langsung"
                arah_label = "Langsung ke Selatan"
                ref_m = to_minutes(jam_ref_str)
                est_menit = (ref_m + OFFSET_LANGSUNG) if ref_m is not None else None
            else:
                jam_ref_str = brkt_str if to_minutes(brkt_str) is not None else jam_utama
                jam_pwt_label = "Berangkat"
                arah_label = "Menuju Selatan"
                ref_m = to_minutes(jam_ref_str)
                est_menit = (ref_m + OFFSET_BERANGKAT_SELATAN) if ref_m is not None else None

        # Kasus 2: Kereta datang dari jalur selatan masuk ke Purwokerto
        elif asal_side == "south" or (is_serayu and tujuan_side == "pwt"):
            arah_kode = "dari_selatan"
            if is_langsung:
                jam_ref_str = jam_utama
                jam_pwt_label = "Langsung"
                arah_label = "Langsung dari Selatan"
                ref_m = to_minutes(jam_ref_str)
                est_menit = (ref_m - OFFSET_LANGSUNG) if ref_m is not None else None
            else:
                jam_ref_str = tiba_str if to_minutes(tiba_str) is not None else jam_utama
                jam_pwt_label = "Tiba"
                arah_label = "Dari Selatan"
                ref_m = to_minutes(jam_ref_str)
                est_menit = (ref_m - OFFSET_DATANG_SELATAN) if ref_m is not None else None

        # Kasus 3: Kereta hanya memakai jalur utara (mis. Tegal <-> Purwokerto, Gambir <-> Purwokerto)
        else:
            continue

        if arah_kode is None or est_menit is None:
            continue

        if MODE_ARAH == "hanya_ke_selatan" and arah_kode != "ke_selatan":
            continue

        ref_m = to_minutes(jam_ref_str)
        if ref_m is None:
            continue

        # Sertakan jika estimasi lewat palang ATAU jadwal di Stasiun PWT masuk rentang pantauan
        in_est = start_min <= est_menit <= end_min
        in_ref = start_min <= ref_m <= end_min
        if not (in_est or in_ref):
            continue

        crossings.append(
            TrainCrossing(
                nama_ka=nama_ka,
                nomor_ka=nomor_ka,
                jenis=jenis,
                relasi=relasi,
                arah_kode=arah_kode,
                arah_label=arah_label,
                berhenti=berhenti,
                jam_pwt=fmt_minutes(ref_m),
                jam_pwt_label=jam_pwt_label,
                est_palang_menit=est_menit,
                rawan_mulai_menit=max(0, est_menit - BUFFER_SEBELUM_MENIT),
                rawan_selesai_menit=min(1439, est_menit + BUFFER_SESUDAH_MENIT),
            )
        )

    crossings.sort(key=lambda c: c.est_palang_menit)
    return crossings


def compute_safe_windows(
    crossings: List[TrainCrossing], start_min: int, end_min: int
) -> List[Tuple[int, int]]:
    blocked: List[Tuple[int, int]] = []
    for c in crossings:
        b_start = max(start_min, c.rawan_mulai_menit)
        b_end = min(end_min, c.rawan_selesai_menit)
        if b_start < b_end:
            blocked.append((b_start, b_end))

    blocked.sort()
    merged: List[Tuple[int, int]] = []
    for b_start, b_end in blocked:
        if not merged or b_start > merged[-1][1]:
            merged.append((b_start, b_end))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b_end))

    safe: List[Tuple[int, int]] = []
    cursor = start_min
    for b_start, b_end in merged:
        if b_start - cursor >= 5:
            safe.append((cursor, b_start))
        cursor = max(cursor, b_end)
    if end_min - cursor >= 5:
        safe.append((cursor, end_min))
    return safe


def build_message(
    now_wib: datetime,
    slot_key: str,
    crossings: List[TrainCrossing],
) -> str:
    slot = SLOTS[slot_key]
    start_min = to_minutes(slot["start"]) or 0
    end_min = to_minutes(slot["end"]) or 0

    hari = HARI_ID[now_wib.weekday()]
    tgl = f"{now_wib.day:02d} {BULAN_ID[now_wib.month]} {now_wib.year}"

    lines = [
        f"🚧 <b>Info Palang KA Selatan Purwokerto ({slot['label']})</b>",
        f"📅 {hari}, {tgl} | Pantauan <b>{slot['start']} – {slot['end']} WIB</b>",
        "",
    ]

    if not crossings:
        lines.append("✅ Tidak ada jadwal kereta melintas di sisi selatan pada rentang waktu ini.")
    else:
        lines.append(f"🚆 <b>Perkiraan Kereta Melintas ({len(crossings)} KA):</b>")
        for idx, c in enumerate(crossings, start=1):
            ikon_arah = "⬇️" if c.arah_kode == "ke_selatan" else "⬆️"
            tag_jenis = "🚛 Barang" if c.jenis.lower() == "barang" else "🚆 Penumpang"
            lines.append(
                f"{idx}. <b>~{fmt_minutes(c.est_palang_menit)} WIB</b> — "
                f"<b>{html.escape(c.nama_ka)}</b> ({html.escape(c.nomor_ka)})\n"
                f"    {ikon_arah} {html.escape(c.arah_label)} | {tag_jenis}\n"
                f"    📍 Relasi: {html.escape(c.relasi)}\n"
                f"    ⏱️ Rawan tutup: <b>{fmt_minutes(c.rawan_mulai_menit)}–{fmt_minutes(c.rawan_selesai_menit)}</b> "
                f"({c.jam_pwt_label} PWT: {c.jam_pwt})"
            )

        safe_windows = compute_safe_windows(crossings, start_min, end_min)
        lines.append("")
        if safe_windows:
            lines.append("🟢 <b>Jendela Relatif Aman Melintas:</b>")
            for s, e in safe_windows:
                lines.append(f"• {fmt_minutes(s)} – {fmt_minutes(e)} WIB")
        else:
            lines.append("🔴 Rentang ini cukup padat, pertimbangkan jalur alternatif.")

    lines.extend(
        [
            "",
            f'🌐 Sumber: <a href="{SOURCE_URL}">168railway.com (Stasiun Purwokerto)</a>',
            "⚠️ <i>Tetap waspadai keterlambatan kereta atau KLB yang tidak terjadwal.</i>",
        ]
    )
    return "\n".join(lines)


def send_telegram(bot_token: str, chat_id: str, text_html: str) -> None:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = json.dumps(
        {
            "chat_id": str(chat_id),
            "text": text_html,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
    ).encode("utf-8")

    last_err: Optional[Exception] = None
    for attempt in range(1, 4):
        try:
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                if 200 <= resp.status < 300:
                    return
                raise RuntimeError(f"HTTP {resp.status}: {resp.read().decode('utf-8', 'ignore')}")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="ignore")
            last_err = RuntimeError(f"HTTP {exc.code}: {body}")
        except Exception as exc:
            last_err = exc

        if attempt < 3:
            time.sleep(attempt * 5)

    raise RuntimeError(f"Gagal mengirim pesan Telegram setelah 3 percobaan: {last_err}")


def detect_slot(now_wib: datetime, requested: str) -> str:
    if requested in SLOTS:
        return requested
    # Jika dijalankan sebelum jam 12:00 WIB -> slot pagi, selain itu -> slot sore
    return "pagi" if now_wib.hour < 12 else "sore"


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Kirim notifikasi Telegram jadwal KA sisi selatan Stasiun Purwokerto."
    )
    ap.add_argument(
        "--slot",
        choices=["auto", "pagi", "sore"],
        default="auto",
        help="Pilih slot pantauan (pagi: 07:30-08:30, sore: 15:30-16:30, auto: otomatis sesuai WIB).",
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="Hanya cetak hasil pesan ke terminal tanpa mengirim ke Telegram.",
    )
    args = ap.parse_args()

    now_wib = datetime.now(WIB)
    slot_key = detect_slot(now_wib, args.slot)
    slot = SLOTS[slot_key]
    start_min = to_minutes(slot["start"])
    end_min = to_minutes(slot["end"])
    assert start_min is not None and end_min is not None

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    try:
        page_html = fetch_html(SOURCE_URL)
        crossings = parse_crossings(page_html, start_min, end_min)
        message = build_message(now_wib, slot_key, crossings)
    except Exception as exc:
        err_msg = (
            "⚠️ <b>Gagal mengambil jadwal KA Purwokerto</b>\n"
            f"Slot: {slot['label']} ({slot['start']}–{slot['end']} WIB)\n"
            f"Detail: <code>{html.escape(str(exc))}</code>"
        )
        print(err_msg, file=sys.stderr)
        if not args.dry_run and bot_token and chat_id:
            try:
                send_telegram(bot_token, chat_id, err_msg)
            except Exception as send_exc:
                print(f"Gagal kirim alert error ke Telegram: {send_exc}", file=sys.stderr)
        return 1

    if args.dry_run:
        print(f"=== DRY RUN (slot={slot_key}, total={len(crossings)} KA) ===")
        print(message)
        return 0

    if not bot_token or not chat_id:
        print(
            "Error: Environment variable TELEGRAM_BOT_TOKEN dan TELEGRAM_CHAT_ID wajib diisi.",
            file=sys.stderr,
        )
        return 1

    send_telegram(bot_token, chat_id, message)
    print(f"Berhasil mengirim notifikasi slot '{slot_key}' ({len(crossings)} KA) ke Telegram.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
