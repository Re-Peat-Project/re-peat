import io
import numpy as np
import pandas as pd
import contextily as cx
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pyproj import Transformer
OUT = "D:/Github/_repeat-project/_exports/reveg_condition_pilot/"
D = pd.read_csv(OUT + "gedi_diag.csv").reset_index(drop=True)
D["yr"] = D.month.str[:4].astype(int)
D = D[D.yr >= 2023]
xy = D["geo"].str.extract(r"\[([-\d.]+),\s*([-\d.]+)\]").astype(float)
D["lon"], D["lat"] = xy[0], xy[1]
groups = [("ours >50%, GEDI <25%", D[(D.cover_ha > .5) & (D.cover < .25)]),
          ("ours >50%, GEDI >50%", D[(D.cover_ha > .5) & (D.cover > .5)]),
          ("ours <25%, GEDI <25%", D[(D.cover_ha < .25) & (D.cover < .25)])]
t = Transformer.from_crs(4326, 3857, always_xy=True)
fig, axs = plt.subplots(3, 5, figsize=(17, 10.5), dpi=110)
for r, (lab, S) in enumerate(groups):
    S = S.sample(min(5, len(S)), random_state=3)
    for c, (_, x) in enumerate(S.iterrows()):
        ax = axs[r, c]
        X, Y = t.transform(x.lon, x.lat)
        img, ext = cx.bounds2img(X - 150, Y - 150, X + 150, Y + 150, zoom=18, n_connections=1,
                                 source="https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}")
        ax.imshow(img, extent=ext)
        ax.add_patch(plt.Rectangle((X - 50, Y - 50), 100, 100, fill=False, ec="yellow", lw=1.2))
        ax.add_patch(plt.Circle((X, Y), 12.5, fill=False, ec="red", lw=1.5))
        ax.set_xlim(X - 150, X + 150); ax.set_ylim(Y - 150, Y + 150); ax.set_xticks([]); ax.set_yticks([])
        ax.set_title(f"ours {x.cover_ha:.0%} | GEDI {x.cover:.0%}, {x.rh98:.0f} m ({x.month})", fontsize=8)
    axs[r, 0].set_ylabel(lab, fontsize=10)
fig.suptitle("Google imagery, 300 m view. Yellow: the 1-ha cell; red: GEDI footprint (25 m)", x=.01, ha="left")
fig.tight_layout()
fig.savefig(OUT + "gedi_vs_google.png", facecolor="white")
print(OUT + "gedi_vs_google.png")
