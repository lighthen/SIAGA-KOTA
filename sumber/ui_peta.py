"""
ui_peta.py — Peta graf interaktif Plotly untuk AmbuRoute UAS (offline).
"""

import plotly.graph_objects as go

# Token warna resmi dari skills.md
WARNA = {
    "aksi": "#B3261E",
    "siap": "#2E7D32",
    "terbatas": "#B7791F",
    "diperbaiki": "#4A6FA5",
    "terblokir": "#8B1E1E",
    "rute_jemput": "#1D4ED8",
    "rute_antar": "#15803D",
    "dokter_terbang": "#0E7C86",
    "sekunder": "#5B6770",
    "netral": "#C9C3B6",
    "teks": "#1F2933",
    "latar": "#F7F5F0",
}

SIMBOL_JENIS = {
    "stasiun": "square",
    "rs": "cross",
    "permukiman": "circle",
    "persimpangan": "diamond",
}

UKURAN_JENIS = {
    "stasiun": 17,
    "rs": 18,
    "permukiman": 13,
    "persimpangan": 14,
}


def buat_peta_plotly(
    simpul_list: list,
    ruas_list: list,
    ruas_terblokir: set | None = None,
    ruas_terbatas: set | None = None,
    pasien_terpilih: str | None = None,
    hasil_dispatch: dict | None = None,
    mode_gelap: bool = False,
) -> go.Figure:
    """
    Membangun figure Plotly interaktif untuk jaringan jalan AmbuRoute UAS.
    Angka pada gambar graf hanya jarak (km) per ruas.
    """
    ruas_terblokir = ruas_terblokir or set()
    ruas_terbatas = ruas_terbatas or set()
    peta_simpul = {s["id"]: s for s in simpul_list}

    warna_latar = "#111827" if mode_gelap else WARNA["latar"]
    warna_teks = "#F3F4F6" if mode_gelap else WARNA["teks"]
    warna_sekunder = "#9CA3AF" if mode_gelap else WARNA["sekunder"]
    warna_netral = "#4B5563" if mode_gelap else WARNA["netral"]

    fig = go.Figure()

    # 1. Gambar semua ruas dasar sesuai statusnya
    mid_x, mid_y, mid_text, mid_hover = [], [], [], []
    blokir_x, blokir_y = [], []

    for r in ruas_list:
        sa = peta_simpul[r["dari"]]
        sb = peta_simpul[r["ke"]]
        x0, y0 = sa["koordinat"]["x"], sa["koordinat"]["y"]
        x1, y1 = sb["koordinat"]["x"], sb["koordinat"]["y"]
        rid = r["id"]

        if rid in ruas_terblokir:
            warna = WARNA["terblokir"]
            dash = "dash"
            width = 4
            status_teks = "terblokir"
            blokir_x.append((x0 + x1) / 2.0)
            blokir_y.append((y0 + y1) / 2.0)
        elif rid in ruas_terbatas:
            warna = WARNA["terbatas"]
            dash = "dot"
            width = 3
            status_teks = "terbatas"
        else:
            warna = warna_netral
            dash = "solid"
            width = 2
            status_teks = "normal"

        fig.add_trace(
            go.Scatter(
                x=[x0, x1],
                y=[y0, y1],
                mode="lines",
                line={"color": warna, "width": width, "dash": dash},
                hoverinfo="skip",
                showlegend=False,
            )
        )

        mid_x.append((x0 + x1) / 2.0)
        mid_y.append((y0 + y1) / 2.0)
        mid_text.append(f"{r['jarak_km']:.1f} km")
        mid_hover.append(
            f"Ruas {rid}<br>Tipe: {r['tipe']}<br>Jarak: {r['jarak_km']:.1f} km<br>Status: {status_teks}"
        )

    # Label jarak (km) dan tooltip pada tengah ruas
    fig.add_trace(
        go.Scatter(
            x=mid_x,
            y=mid_y,
            mode="text",
            text=mid_text,
            textfont={"size": 10, "color": warna_sekunder},
            hovertext=mid_hover,
            hoverinfo="text",
            showlegend=False,
        )
    )

    # Penanda silang 'x' untuk ruas terblokir agar tidak bergantung pada warna saja
    if blokir_x:
        fig.add_trace(
            go.Scatter(
                x=blokir_x,
                y=blokir_y,
                mode="markers",
                marker={"symbol": "x", "size": 12, "color": WARNA["terblokir"]},
                name="Ruas terblokir",
                hoverinfo="skip",
            )
        )

    # 2. Sorot rute terpilih dari hasil dispatch
    if hasil_dispatch:
        jenis = hasil_dispatch.get("jenis_penanganan")
        if jenis == "ambulans":
            rute_jemput = hasil_dispatch["stasiun_terpilih"]["rute"]
            rute_antar = hasil_dispatch["rs_terpilih"]["rute"]
            fig.add_trace(
                go.Scatter(
                    x=[peta_simpul[s]["koordinat"]["x"] for s in rute_jemput],
                    y=[peta_simpul[s]["koordinat"]["y"] for s in rute_jemput],
                    mode="lines",
                    line={"color": WARNA["rute_jemput"], "width": 5, "dash": "solid"},
                    name="Rute jemput",
                    hoverinfo="skip",
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=[peta_simpul[s]["koordinat"]["x"] for s in rute_antar],
                    y=[peta_simpul[s]["koordinat"]["y"] for s in rute_antar],
                    mode="lines",
                    line={"color": WARNA["rute_antar"], "width": 5, "dash": "solid"},
                    name="Rute antar",
                    hoverinfo="skip",
                )
            )
        elif jenis == "dokter_terbang":
            dok = hasil_dispatch["dokter_terbang"]["terpilih"]
            rs_id = dok["rs"]
            pasien_id = hasil_dispatch["panggilan"]["lokasi"]
            fig.add_trace(
                go.Scatter(
                    x=[peta_simpul[rs_id]["koordinat"]["x"], peta_simpul[pasien_id]["koordinat"]["x"]],
                    y=[peta_simpul[rs_id]["koordinat"]["y"], peta_simpul[pasien_id]["koordinat"]["y"]],
                    mode="lines",
                    line={"color": WARNA["dokter_terbang"], "width": 4, "dash": "dot"},
                    name="Dokter terbang (udara)",
                    hoverinfo="skip",
                )
            )

    # 3. Gambar simpul berdasarkan jenisnya
    for jenis_simpul, nama_grup in (
        ("stasiun", "Stasiun"),
        ("rs", "Rumah Sakit"),
        ("persimpangan", "Persimpangan"),
        ("permukiman", "Permukiman"),
    ):
        grup = [s for s in simpul_list if s.get("jenis") == jenis_simpul]
        if not grup:
            continue
        warna_simpul = []
        for s in grup:
            if s["id"] == pasien_terpilih:
                warna_simpul.append(WARNA["aksi"])
            elif jenis_simpul == "stasiun":
                warna_simpul.append(WARNA["rute_jemput"])
            elif jenis_simpul == "rs":
                warna_simpul.append(WARNA["siap"])
            else:
                warna_simpul.append(warna_teks)

        fig.add_trace(
            go.Scatter(
                x=[s["koordinat"]["x"] for s in grup],
                y=[s["koordinat"]["y"] for s in grup],
                mode="markers+text",
                text=[s["id"] for s in grup],
                textposition="top center",
                textfont={"size": 12, "color": warna_teks},
                customdata=[s["id"] for s in grup],
                hovertext=[f"{s['id']} — {s['nama']} ({jenis_simpul})" for s in grup],
                hoverinfo="text",
                marker={
                    "symbol": SIMBOL_JENIS[jenis_simpul],
                    "size": UKURAN_JENIS[jenis_simpul],
                    "color": warna_simpul,
                    "line": {"width": 1.5, "color": warna_latar},
                },
                name=nama_grup,
            )
        )

    fig.update_layout(
        plot_bgcolor=warna_latar,
        paper_bgcolor=warna_latar,
        margin={"l": 16, "r": 16, "t": 16, "b": 16},
        height=440,
        dragmode="pan",
        clickmode="event+select",
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.01,
            "xanchor": "left",
            "x": 0,
            "font": {"size": 11, "color": warna_teks},
        },
        xaxis={"visible": False, "scaleanchor": "y", "scaleratio": 1},
        yaxis={"visible": False},
    )
    return fig
