from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import pydeck as pdk
import streamlit as st

from analytics import classify_action, district_times, load_routed, run_scenarios, two_sfca
from data import load_data

st.set_page_config(page_title="EduAccess Taraz", layout="wide")

INK, MUTED, LINE, ACCENT, GREY = "#111111", "#555555", "#E8E8E8", "#1F5FBF", "#C9C9C9"

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap');
:root {{ color-scheme: light; }}
html, body, .stApp, [class*="css"] {{ font-family:'Inter',sans-serif; background:#fff; }}
.stApp :is(p, span, label, li, h1, h2, h3, h4, small, button, a) {{ color:{INK} !important; }}
.stApp [data-testid="stSidebar"] {{ background:#FAFAFA; border-right:1px solid {LINE}; }}
.block-container {{ max-width:1200px; padding-top:4rem; }}
header[data-testid="stHeader"] {{ background:#fff; }}
footer {{ visibility:hidden; }}
.stApp h1 {{ font-size:26px; font-weight:600; letter-spacing:-.02em; margin:0; line-height:1.4; }}
.stApp h3 {{ font-size:15px; font-weight:600; margin:28px 0 8px; }}
.stApp .sub {{ color:{MUTED} !important; font-size:14px; margin:2px 0 22px; }}
.stApp .kpi {{ border-top:1px solid {INK}; padding-top:8px; }}
.stApp .kpi .l {{ color:{MUTED} !important; font-size:13px; }}
.stApp .kpi .v {{ color:{INK} !important; font-size:30px; font-weight:600; letter-spacing:-.02em; }}
.stApp div[data-testid="stCaptionContainer"] * {{ color:{MUTED} !important; font-size:13px; }}
.stApp div[data-testid="stTabs"] [role="tablist"] {{ border-bottom:1px solid {LINE}; gap:24px; }}
.stApp div[data-testid="stTabs"] button {{ padding:8px 0; }}
.stApp div[data-testid="stTabs"] button * {{ color:{MUTED} !important; font-size:15px; }}
.stApp div[data-testid="stTabs"] button[aria-selected="true"] * {{ color:{INK} !important; font-weight:600; }}
.stApp div[data-testid="stMetric"] {{ border-top:1px solid {LINE}; padding-top:8px; }}
.stApp div[data-testid="stMetricLabel"] * {{ color:{MUTED} !important; }}
.stApp div[data-testid="stMetricValue"] * {{ color:{INK} !important; }}
.stApp div[data-testid="stSlider"] [role="slider"] {{ background:{ACCENT} !important; }}
</style>
""", unsafe_allow_html=True)

ZONE_COLORS = {"Central": GREY, "Peripheral": ACCENT}
FLAGS = {
    "Investigate school capacity / new provision": "Provision",
    "Investigate transport connection / school choice": "Transport",
    "Monitor; no automatic intervention": "Monitor",
}


def style(fig, h=460):
    fig.update_layout(template="simple_white", height=h, margin=dict(l=0, r=0, t=10, b=0),
                      font=dict(family="Inter", color=INK, size=12), legend_title_text="",
                      legend=dict(orientation="h", y=1.08, x=0))
    fig.update_xaxes(showgrid=True, gridcolor=LINE)
    return fig


@st.cache_data
def scenarios_cached(walk, speed, w_school, sfca_set):
    sub = schools if sfca_set == "All schools" else schools[schools.tier.isin(["top", "strong"])]
    return run_scenarios(districts, schools, amenities, walk, speed, w_school, sub)[0]


districts, schools, amenities = load_data()
_routed = load_routed(Path(__file__).parent / "data" / "route_km.csv")
districts["district"] = districts.district.str.replace("*", "", regex=False).str.strip()

with st.sidebar:
    st.markdown("**Model**")
    walk = st.slider("Walk threshold, km", 0.2, 2.0, 0.8, 0.1)
    speed = st.slider("Bus speed, km/h", 8, 35, 18)
    w_school = st.slider("School weight", 0.0, 1.0, 0.8, 0.05)
    st.caption(f"Amenity weight {1 - w_school:.2f}")
    sfca_set = st.radio("2SFCA schools", ["Top & strong", "All schools"],
                        help="Top & strong matches the strong-school travel time. "
                             "All schools counts every seat, including local regular schools.")

times = district_times(districts, schools, amenities, walk, speed)
times["district"] = times.district.str.replace("*", "", regex=False).str.strip()
times["composite_min"] = w_school * times.strong_school_min + (1 - w_school) * times.amenity_min
sfca_schools = schools if sfca_set == "All schools" else schools[schools.tier.isin(["top", "strong"])]
access, gini = two_sfca(districts, sfca_schools, walk, speed)
times["access_2sfca"] = access
times["zone"] = times.is_periphery.map({True: "Peripheral", False: "Central"})
times["flag"] = times.apply(classify_action, axis=1).map(FLAGS)


def wavg(df):
    return (df.composite_min * df.children).sum() / df.children.sum()


c_avg, p_avg = wavg(times[~times.is_periphery]), wavg(times[times.is_periphery])

st.markdown("<h1>EduAccess Taraz</h1>", unsafe_allow_html=True)
_real = (Path(__file__).parent / "data" / "schools.csv").exists()
_src = ("Spatial accessibility model for Taraz using OpenStreetMap data. "
        if _real else "Spatial accessibility model for Taraz. Illustrative sample data. ")
_tt = "Travel times use OSRM road distances." if _routed else "Travel times estimated from straight-line distance."
st.markdown(f'<div class="sub">{_src}{_tt}</div>',
            unsafe_allow_html=True)

kpis = [("Study areas", f"{len(districts)}", "Representative points"),
        ("Schools in model", f"{len(schools)}", "Full city inventory" if _real else "Sample, not all city schools"),
        ("Children, city-wide", f"{districts.children.sum():,.0f}", "Population x child share, all areas"),
        ("Access Gini", f"{gini:.2f}" if pd.notna(gini) else "n/a", "0 = equal, 1 = unequal")]
for col, (l, v, n) in zip(st.columns(4), kpis):
    col.markdown(f'<div class="kpi"><div class="l">{l}</div><div class="v">{v}</div>'
                 f'<div class="l">{n}</div></div>', unsafe_allow_html=True)
st.write("")

t_over, t_map, t_eq, t_scn, t_meth = st.tabs(["Overview", "Map", "Equity", "Scenarios", "Method"])

with t_over:
    left, right = st.columns([2, 1], gap="large")
    with left:
        st.markdown("### Composite access time, min")
        df = times.sort_values("composite_min", ascending=False)
        fig = px.bar(df, x="composite_min", y="district", orientation="h", color="zone",
                     color_discrete_map=ZONE_COLORS, labels={"composite_min": "", "district": ""})
        fig.update_yaxes(autorange="reversed")
        st.plotly_chart(style(fig, 480), width="stretch")
    with right:
        st.markdown("### Center vs periphery")
        st.metric("Center", f"{c_avg:.1f} min")
        st.metric("Periphery", f"{p_avg:.1f} min")
        st.metric("Ratio", f"{p_avg / c_avg:.2f}x")
    st.markdown("### Areas")
    cols = ["district", "zone", "children", "strong_school_min", "any_school_min",
            "amenity_min", "composite_min"]
    if times.flag.nunique() > 1:
        cols.append("flag")
    st.dataframe(
        times.sort_values("composite_min", ascending=False)[cols], hide_index=True,
        width="stretch", height=35 * len(times) + 40,
        column_config={
            "district": "Area", "zone": "Zone",
            "children": st.column_config.NumberColumn("Children", format="localized"),
            "strong_school_min": st.column_config.NumberColumn("Strong school", format="%.1f"),
            "any_school_min": st.column_config.NumberColumn("Any school", format="%.1f"),
            "amenity_min": st.column_config.NumberColumn("Amenity", format="%.1f"),
            "composite_min": st.column_config.NumberColumn("Composite", format="%.1f"),
            "flag": "Flag"})
    st.caption("Minutes to nearest facility. Strong school = top or strong tier. "
               "Composite = school weight x strong school + amenity weight x amenity.")

with t_map:
    layer = st.radio("Layer", ["Areas", "Schools", "Amenities"], horizontal=True,
                     label_visibility="collapsed")
    if layer == "Areas":
        m = times.merge(districts[["district", "lat", "lon"]], on="district")
        m["r"] = 120 + m.composite_min * 10
        m["c"] = m.is_periphery.map(lambda p: [31, 95, 191, 200] if p else [150, 150, 150, 200])
        m["label"] = m.district
        m["info"] = m.composite_min.round(1).astype(str) + " min"
        tip = "{label}: {info}"
    elif layer == "Schools":
        m = schools.copy()
        m["r"] = 170
        m["c"] = m.tier.map({"top": [31, 95, 191, 230], "strong": [96, 140, 210, 230],
                             "regular": [170, 170, 170, 230]})
        m["label"], m["info"] = m.name, m.tier
        tip = "{label}: {info}"
    else:
        m = amenities.copy()
        m["r"], m["c"] = 190, [[17, 17, 17, 220]] * len(m)
        m["label"], m["info"] = m.name, m.type
        tip = "{label}: {info}"
    deck = pdk.Deck(
        layers=[pdk.Layer("ScatterplotLayer", data=m, get_position="[lon, lat]", get_radius="r",
                          get_fill_color="c", pickable=True)],
        initial_view_state=pdk.ViewState(latitude=districts.lat.mean(), longitude=districts.lon.mean(), zoom=12),
        tooltip={"text": tip},
        map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json")
    st.pydeck_chart(deck, width="stretch")
    st.caption("Points are representative locations, not boundaries.")

with t_eq:
    a, b = st.columns(2, gap="large")
    with a:
        st.markdown(f"### 2SFCA score, {sfca_set.lower()}")
        df = times.sort_values("access_2sfca", ascending=False)
        fig = px.bar(df, x="access_2sfca", y="district", orientation="h", color="zone",
                     color_discrete_map=ZONE_COLORS, labels={"access_2sfca": "", "district": ""})
        fig.update_yaxes(autorange="reversed")
        st.plotly_chart(style(fig, 480), width="stretch")
    with b:
        st.markdown(f"### Lorenz curve, Gini {gini:.2f}")
        s = times.sort_values("access_2sfca")
        w, x = s.children.to_numpy(), s.access_2sfca.to_numpy()
        if (w * x).sum() > 0:
            xp = [0] + list(w.cumsum() / w.sum())
            yp = [0] + list((w * x).cumsum() / (w * x).sum())
            fig = go.Figure()
            fig.add_scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(color=GREY, dash="dash"),
                            name="Equality")
            fig.add_scatter(x=xp, y=yp, mode="lines", line=dict(color=ACCENT, width=2.5),
                            name="Access")
            fig.update_xaxes(title="Share of children")
            fig.update_yaxes(title="Share of access", showgrid=True, gridcolor=LINE)
            st.plotly_chart(style(fig, 480), width="stretch")
    st.caption("2SFCA = seats per child within a 30 min catchment. With all schools, a periphery area can score high "
           "because its local school has few competing children, even when strong schools are far. "
           "Low Gini means even access, not good access.")

with t_scn:
    sc = scenarios_cached(walk, speed, w_school, sfca_set)
    st.markdown("### Sensitivity")
    st.dataframe(sc, hide_index=True, width="stretch", column_config={
        "code": "Code", "scenario": "Scenario",
        "center_weighted_min": st.column_config.NumberColumn("Center, min", format="%.1f"),
        "periphery_weighted_min": st.column_config.NumberColumn("Periphery, min", format="%.1f"),
        "periphery_center_ratio": st.column_config.NumberColumn("Ratio", format="%.2f"),
        "school_access_gini": st.column_config.NumberColumn("Gini", format="%.3f")})
    long = sc.melt(id_vars="code", value_vars=["center_weighted_min", "periphery_weighted_min"])
    long["Zone"] = long.variable.map({"center_weighted_min": "Central",
                                      "periphery_weighted_min": "Peripheral"})
    fig = px.bar(long, x="code", y="value", color="Zone", barmode="group",
                 color_discrete_map=ZONE_COLORS, labels={"value": "min", "code": ""})
    st.plotly_chart(style(fig, 340), width="stretch")
    st.caption("\"Current\" follows the sidebar. Other rows are fixed alternatives. Parameter sensitivity only, not the effect of building anything.")

with t_meth:
    st.markdown("### Model")
    st.latex(r"R_j = \frac{S_j}{\sum_k P_k W(t_{kj})} \qquad A_i = \sum_j R_j W(t_{ij})")
    st.markdown(
        "Gaussian two-step floating catchment area (2SFCA), 30 min catchment. "
        "Travel time = walk if under the threshold, otherwise access walk + wait + bus. "
        "Distance is straight-line x 1.28.")
    st.markdown("### Data status")
    def src(name, n, label):
        return [label, f"data/{name}.csv, {n} rows", "Loaded"] if (Path(__file__).parent / "data" / f"{name}.csv").exists() \
            else [label, f"Seed sample, {n} rows", "Unverified"]
    st.dataframe(pd.DataFrame([
        src("districts", len(districts), "Areas"),
        src("schools", len(schools), "Schools"),
        src("amenities", len(amenities), "Amenities"),
        ["Children", "Population x child share", "Estimated"],
        ["Travel distance", "OSRM road network" if _routed else "Straight-line x 1.28", "Routed" if _routed else "Approximate"]],
        columns=["Dataset", "Source", "Status"]), hide_index=True, width="stretch")
    st.markdown("### Export")
    c1, c2 = st.columns(2)
    c1.download_button("Areas CSV", times.to_csv(index=False).encode("utf-8-sig"),
                       "areas.csv", "text/csv")
    c2.download_button("Scenarios CSV", sc.to_csv(index=False).encode("utf-8-sig"),
                       "scenarios.csv", "text/csv")
