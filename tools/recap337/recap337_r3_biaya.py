"""R3 cost scenarios from the village table of recap337_r3.py (run that first).

    .venv/Scripts/python.exe -W ignore re-peat/tools/recap337/recap337_r3_biaya.py

Scope (Permen LHK 4/2024, lokasi sasaran revitalisasi): villages with rewetting (group A) or revegetation (group B) in a KHG with a block
design. Two components, each with a low / middle / high unit cost:
  1. livelihood packages (paket revitalisasi ekonomi, one per community group): number per village from the population living in the
     intervention area, 1 package per PER_PKG people, at least 1 and at most MAX_PKG;
  2. village facilitation (pendampingan desa, DPG/DMPG style), one per village.
Villages in a "Kota" are listed apart: urban wards, little peat farming. A village in two KHG is counted once, in the KHG where most
of its intervention-area population lives. Adds sheets to R3_desa_intervensi_337KHG.xlsx.
"""
import os
import sys

import numpy as np
import pandas as pd
from openpyxl import load_workbook

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _paths import WS, KLH  # noqa: E402

DIR = KLH + "R3_desa_337KHG/"
XLSX = DIR + "R3_desa_intervensi_337KHG.xlsx"
PER_PKG, MAX_PKG = 2000, 5
PAKET = (100, 150, 200)          # Rp juta per paket: BRG paid Rp 99,9-110 jt (Jambi 2020); cap Rp 200 jt per pokmas (Sumsel 2018)
FASIL = (113, 236.5, 360)        # Rp juta per desa: DMPG Marampiau Rp 113 jt (Agustina dkk.); DPG BRG Rp 360 jt/desa/tahun (2017)
SUMBER = [
    ("Paket revitalisasi ekonomi, rendah", "Rp 100 juta", "Nilai paket BRG di Jambi 2020: Rp 99,9–110 juta per kelompok masyarakat "
     "(Jambi Ekspres, 3 Sep 2020)"),
    ("Paket revitalisasi ekonomi, tinggi", "Rp 200 juta", "Batas bantuan per kelompok masyarakat, program R3 BRG Sumatera Selatan "
     "2018 (ANTARA Sumsel, 10–11 Sep 2018)"),
    ("Pendampingan desa, rendah", "Rp 113 juta", "Nilai investasi program DMPG di Desa Marampiau, Tapin (Agustina dkk., Jurnal "
     "Sylva Scienteae, kajian SROI)"),
    ("Pendampingan desa, tinggi", "Rp 360 juta", "Rata-rata intervensi Desa Peduli Gambut BRG per desa, termasuk fasilitator, satu "
     "tahun (Deputi III BRG, 2017)"),
    ("Nilai tengah", "rata-rata rendah dan tinggi", ""),
    ("Jumlah paket per desa", f"1 per {PER_PKG:,} penduduk".replace(",", "."), f"Penduduk di bagian desa yang berada di sub-KHG "
     f"pembasahan atau revegetasi (WorldPop 2020); paling sedikit 1, paling banyak {MAX_PKG} paket per desa"),
    ("Lokasi sasaran", "Desa kelompok A dan B", "Permen LHK 4/2024: desa di lokasi pembangunan infrastruktur pembasahan atau "
     "penanaman kembali, desa DPG/DMPG"),
    ("Desa di kota", "dipisahkan", "Desa/kelurahan di kabupaten berstatus Kota dilaporkan terpisah dan tidak masuk skenario utama"),
    ("Catatan", "", "Harga belum disesuaikan inflasi; belum termasuk pemantauan, pelatihan lanjutan, dan biaya manajemen. Satuan "
     "biaya program pinjaman mengikuti KLH."),
]


def main():
    d = pd.read_csv(DIR + "R3_desa_intervensi_337KHG.csv", dtype={"khg_code": str})
    d = d[d.kategori_khg.str.startswith("Selesai: desain")].copy()
    d["pop_int"] = d.penduduk_r1 + d.penduduk_r2
    key = ["PROV_2023", "KABKO_2023", "KEC_2023", "DESA_2023"]
    d = d.sort_values("pop_int", ascending=False)
    v = d.groupby(key, as_index=False).agg(khg_code=("khg_code", "first"), khg_nama=("khg_nama", "first"),
                                           pop_int=("pop_int", "sum"), desa_target=("desa_target", "max"),
                                           desa_dmpg_dpg=("desa_dmpg_dpg", "max"), kelompok_r3=("kelompok_r3", "min"))
    v = v[~v.kelompok_r3.str.startswith("C")].copy()
    v["kota"] = v.KABKO_2023.str.startswith("Kota")
    v["paket"] = np.clip(np.ceil(v.pop_int / PER_PKG), 1, MAX_PKG).astype(int)
    for i, s in enumerate(("rendah", "tengah", "tinggi")):
        v[f"biaya_{s}_juta"] = v.paket * PAKET[i] + FASIL[i]

    def tot(g, label):
        r = {"Lingkup": label, "Desa": len(g), "Desa target": int(g.desa_target.sum()), "Desa DMPG/DPG": int(g.desa_dmpg_dpg.sum()),
             "Penduduk di area intervensi": round(g.pop_int.sum()), "Paket revitalisasi": int(g.paket.sum())}
        for i, s in enumerate(("rendah", "tengah", "tinggi")):
            r[f"Paket (Rp miliar, {s})"] = round(g.paket.sum() * PAKET[i] / 1000, 1)
            r[f"Pendampingan (Rp miliar, {s})"] = round(len(g) * FASIL[i] / 1000, 1)
            r[f"Jumlah R3 (Rp miliar, {s})"] = round(g[f"biaya_{s}_juta"].sum() / 1000, 1)
        return r
    main_ = v[~v.kota]
    rk = pd.DataFrame([tot(main_, "Skenario utama: desa A/B di kabupaten"),
                       tot(main_[main_.desa_target], "Hanya desa target (2.004 desa KLH) di kabupaten"),
                       tot(v[v.kota], "Desa/kelurahan A/B di kota (di luar skenario utama)"),
                       tot(v, "Seluruh desa A/B (kabupaten + kota)")])
    per_prov = pd.DataFrame([tot(g, p) for p, g in main_.groupby("PROV_2023")]).rename(columns={"Lingkup": "Provinsi"})
    per_khg = pd.DataFrame([dict(tot(g, c), **{"Nama KHG": n}) for (c, n), g in main_.groupby(["khg_code", "khg_nama"])]) \
        .rename(columns={"Lingkup": "Kode KHG"})
    per_khg = per_khg[["Kode KHG", "Nama KHG"] + [c for c in per_khg.columns if c not in ("Kode KHG", "Nama KHG")]]
    desa = v.rename(columns={"pop_int": "penduduk_area_intervensi"}).round(1)

    wb = load_workbook(XLSX)
    for n in ("Biaya R3 - ringkasan", "Biaya R3 - per provinsi", "Biaya R3 - per KHG", "Biaya R3 - desa", "Biaya R3 - asumsi"):
        if n in wb.sheetnames:
            del wb[n]
    wb.save(XLSX)
    with pd.ExcelWriter(XLSX, engine="openpyxl", mode="a") as w:
        rk.to_excel(w, sheet_name="Biaya R3 - ringkasan", index=False)
        per_prov.sort_values("Desa", ascending=False).to_excel(w, sheet_name="Biaya R3 - per provinsi", index=False)
        per_khg.to_excel(w, sheet_name="Biaya R3 - per KHG", index=False)
        desa.to_excel(w, sheet_name="Biaya R3 - desa", index=False)
        pd.DataFrame(SUMBER, columns=["Asumsi", "Nilai", "Sumber / keterangan"]).to_excel(w, sheet_name="Biaya R3 - asumsi", index=False)
    print(rk.T.to_string())
    print(per_prov.sort_values("Desa", ascending=False).head(8)[["Provinsi", "Desa", "Paket revitalisasi",
                                                                  "Jumlah R3 (Rp miliar, tengah)"]].to_string(index=False))


if __name__ == "__main__":
    main()
