"""English copies of the two presentation diagrams: <name>_en.drawio and <name>_en.png.

  python translate_en.py        # after editing a diagram or the table below

Every label of the Indonesian diagram must have an entry in EN (the script stops otherwise), so a diagram change cannot leave
Indonesian text in the English copy. PNG export with the draw.io desktop app (DRAWIO below), same scale as the Indonesian PNGs.
"""
import html
import os
import re
import subprocess
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
DRAWIO = r"C:\Program Files\draw.io\draw.io.exe"
EN = {
    # alur_kerja
    "<b>Analisis per KHG</b> (langkah yang sama untuk setiap KHG)": "<b>Analysis per KHG</b> (the same steps for every KHG)",
    "1 · Model elevasi (DEM)": "1 · Elevation model (DEM)",
    "DEM satelit dikoreksi dengan titik tanah ICESat-2 menjadi permukaan tanah, lalu dihaluskan. Pilihan: LiDAR, DeltaDTM, DEMNAS.":
        "Satellite DEM corrected to the ground surface with ICESat-2 ground points, then smoothed. Options: LiDAR, DeltaDTM, DEMNAS.",
    "2 · Sub-KHG": "2 · Sub-KHG",
    "KHG dibagi menjadi wilayah tangkapan kecil yang mengalir ke ruas kanal primer/sekunder atau sungai yang sama.":
        "The KHG is divided into small catchments that drain to the same primary/secondary canal reach or river.",
    "3 · Neraca air": "3 · Water balance",
    "Hujan dikurangi penguapan per sub-KHG (CHIRPS, MOD16); defisit pasokan per KHG dari stasiun SiTMAT.":
        "Rainfall minus evapotranspiration per sub-KHG (CHIRPS, MOD16); supply deficit per KHG from SiTMAT stations.",
    "4 · Prioritas sub-KHG": "4 · Sub-KHG priority",
    "Skor kebutuhan: kebakaran, kanal, kekurangan sekat (aturan IPG), jarak ke air, kekeringan, nilai yang terancam.":
        "Need score: fire, canals, block shortfall (IPG rule), distance to water, dryness, values at risk.",
    "5 · Sekat dan intervensi": "5 · Blocks and interventions",
    "Sub-KHG prioritas tertinggi: lokasi sekat dihitung. Sub-KHG lain: sekat perkiraan, penimbunan, revegetasi, sumur bor, pompa.":
        "Highest-priority sub-KHG: block locations computed. Other sub-KHG: estimated blocks, canal infill, revegetation, deep wells, "
        "pumps.",
    # dua_jenis_sekat
    "KHG dibagi menjadi sub-KHG<br>dan diberi peringkat kebutuhan": "KHG divided into sub-KHG<br>and ranked by need",
    "Termasuk sub-KHG prioritas tertinggi<br>yang didesain rinci (umumnya 5 per KHG)?":
        "Among the highest-priority sub-KHG<br>designed in detail (usually 5 per KHG)?",
    "<b>Sekat terhitung</b><br>Dihitung model desain: usulan sekat setiap muka tanah naik 0,4 m, lalu dipilih sekat yang paling "
    "menaikkan muka air kanal sampai 90% dari kenaikan total. Sekat yang sudah ada diperhitungkan.":
        "<b>Computed blocks</b><br>From the block design model: a candidate block wherever the ground rises 0.4 m, then the blocks "
        "that raise the canal water level most are selected, up to 90% of the total rise. Existing blocks are taken into account.",
    "<b>Sekat perkiraan</b><br>Aturan kebutuhan sekat KLH (IPG) per kanal: sekat di ujung hilir (outlet), lalu setiap muka tanah "
    "(rata-rata 1 km) melintasi kontur 0,4 m, paling jauh tiap 2 km. Sekat yang sudah ada diperhitungkan. Lokasi indikatif.":
        "<b>Estimated blocks</b><br>KLH block requirement rule (IPG) per canal: a block at the downstream end (outlet), then wherever "
        "the ground (1 km average) crosses a 0.4 m contour, at most every 2 km. Existing blocks are taken into account. Indicative "
        "locations.",
    "ya": "yes",
    "tidak": "no",
    "Dipakai untuk: desain teknis dan survei lapangan": "Used for: technical design and field survey",
    "Dipakai untuk: anggaran dan perencanaan awal; perlu desain rinci sebelum dibangun":
        "Used for: budget and early planning; needs detailed design before construction",
    "<b>Intervensi lain per sub-KHG</b>: penimbunan kanal di sub-KHG berfungsi lindung, revegetasi dan sumur bor di area bekas "
    "terbakar, pompa bila ada sumber air sungai.":
        "<b>Other interventions per sub-KHG</b>: canal infill in sub-KHG with a peat protection function, revegetation and deep "
        "wells in burned areas, pumps where a river supplies water.",
}


def translate(name):
    src = open(os.path.join(HERE, name + ".drawio"), encoding="utf-8").read()
    missing = []

    def rep(m):
        v = html.unescape(m.group(1))
        if not v.strip():
            return m.group(0)
        if v not in EN:
            missing.append(v)
            return m.group(0)
        return 'value="' + html.escape(EN[v], quote=True) + '"'
    out = re.sub(r'value="([^"]*)"', rep, src)
    if missing:
        sys.exit(f"{name}: no English for {missing}")
    dst = os.path.join(HERE, name + "_en.drawio")
    open(dst, "w", encoding="utf-8").write(out)
    w_id = Image.open(os.path.join(HERE, name + ".png")).size[0]
    png = os.path.join(HERE, name + "_en.png")
    subprocess.run([DRAWIO, "-x", "-f", "png", "-b", "10", "--width", str(w_id), "-o", png, dst], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(name, "->", png, Image.open(png).size)


if __name__ == "__main__":
    for n in ("alur_kerja", "dua_jenis_sekat"):
        translate(n)
