"""Checks of version 20261207 (numbers from the files)."""
import glob, re, zipfile
import pandas as pd, pyogrio

W = "D:/Github/_repeat-project/_exports/"
B, K = W + "BPGMN_337KHG_RE-PEAT_20261207/", W + "KLH_kawasan_hutan_337KHG_20261207/"


def xtext(p):
    z = zipfile.ZipFile(p)
    return " ".join(re.sub(r"<[^>]+>", " ", z.read(n).decode("utf-8", "ignore")) for n in z.namelist()
                    if n.endswith(".xml") and ("sharedStrings" in n or "document" in n or "slide" in n or "sheet" in n))


files = {"rekap_bpgmn": B + "1_Rekap/Rekap_337_KHG_RE-PEAT.xlsx", "rekap_klh": K + "Rekap_337_KHG_RE-PEAT_kawasan_hutan.xlsx",
         "laporan": K + "Laporan_Metodologi_337_KHG_RE-PEAT.docx", "laporan_bpgmn": B + "3_Laporan/Laporan_Metodologi_337_KHG_RE-PEAT.docx",
         "paparan": K + "Paparan_337_KHG_RE-PEAT.pptx", "r3": K + "R3_desa_337KHG/R3_desa_intervensi_337KHG.xlsx"}
OLD = ["8.668", "8.834", "14.203,8", "14.219,6", "800,7", "816,5", "8,668", "8,834", "14,203.8"]
NEW = ["8.694", "14.206,4", "803,2"]
BAD = ["Pelaksana", "Koreksi", "koreksi", "BPGM", "SiTMAT", "defisit SiTMAT", "Per 28 November", "Per 1 Desember", "Per 6 Desember", "dihitung ulang 27 Nov"]
for k, p in files.items():
    t = xtext(p)
    print(f"{k:14s} old:{[o for o in OLD if o in t]} new:{[n for n in NEW if n in t]} flagged:{[b for b in BAD if b in t]}")
print("layers BPGMN:", {l: pyogrio.read_info(B + '2_Spasial/RE-PEAT_337KHG_spasial.gpkg', layer=l)['features'] for l, _ in
                        pyogrio.list_layers(B + "2_Spasial/RE-PEAT_337KHG_spasial.gpkg") if l.startswith("sekat")})
print("layers KLH:", {l: pyogrio.read_info(K + 'RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg', layer=l)['features'] for l, _ in
                      pyogrio.list_layers(K + "RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg") if l.startswith("sekat")})
lc = pd.read_csv(K + "kawasan_337KHG_long.csv")
print(lc.columns.tolist()[:15])
st = "status" if "status" in lc else [c for c in lc.columns if "status" in c][0]
print(lc.groupby(st)[[c for c in ("sekat_terhitung", "sekat_perkiraan", "anggaran_miliar") if c in lc]].sum().round(1).to_string())
