# app.py — versión con 4 temas y toggle "Mostrar valores en barras"
from pathlib import Path
from io import StringIO, BytesIO
import unicodedata
import pandas as pd
import streamlit as st
import plotly.express as px

# ---------------------- Config de página ----------------------
st.set_page_config(page_title="Catálogo Nintendo", page_icon="🎮", layout="wide")

# CSS externo (si existe)
css_path = Path("assets/styles.css")
if css_path.exists():
    st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

# ---------------------- Estilos de gráficos (sin templates) ----------------------
PLOT_STYLES = {
    "Neon": {
        "accent": "#00ffc6",
        "colorway": ["#00ffc6", "#7afcff", "#feff9c", "#b967ff", "#ff71ce"],
        "plot_bg": "rgba(20,24,28,0.6)",
        "grid": "rgba(255,255,255,.08)",
        "hover": "rgba(15,17,19,.95)",
        "font_size": 15,
    },
    "Minimal": {
        "accent": "#9ad1ff",
        "colorway": ["#9ad1ff", "#a3ffd6", "#fff7ae", "#b5c2ff", "#ffd6a3"],
        "plot_bg": "rgba(10,12,14,0.4)",
        "grid": "rgba(255,255,255,.06)",
        "hover": "rgba(18,20,22,.95)",
        "font_size": 15,
    },
    "Monochrome": {
        "accent": "#e5e7eb",
        "colorway": ["#e5e7eb", "#cbd5e1", "#94a3b8", "#64748b", "#475569"],
        "plot_bg": "rgba(8,10,12,0.4)",
        "grid": "rgba(255,255,255,.05)",
        "hover": "rgba(14,16,18,.95)",
        "font_size": 15,
    },
    "Frost": {
        "accent": "#7dd3fc",  # azul hielo
        "colorway": ["#7dd3fc", "#93c5fd", "#a5b4fc", "#b3e1ff", "#c7d2fe"],
        "plot_bg": "rgba(12,18,28,0.5)",
        "grid": "rgba(173,216,230,.18)",
        "hover": "rgba(10,14,22,.95)",
        "font_size": 15,
    },
}

def apply_plotly_theme(style_name: str):
    """
    Devuelve (CURRENT_STYLE, ACCENT, ACCENT_SOFT) sin usar templates,
    para máxima compatibilidad entre versiones de Plotly.
    """
    s = PLOT_STYLES.get(style_name, PLOT_STYLES["Neon"])
    accent = s["accent"]
    accent_soft = f"rgba({int(accent[1:3],16)},{int(accent[3:5],16)},{int(accent[5:7],16)},0.85)"
    return s, accent, accent_soft

def beautify(fig, *, title=None, xtitle=None, ytitle=None, show_legend=False, height=420):
    """Acabado visual consistente por-figura (aplica el estilo elegido)."""
    fig.update_layout(
        font=dict(
            family="Inter, system-ui, -apple-system, Segoe UI, Roboto, Arial",
            size=CURRENT_STYLE["font_size"]
        ),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor=CURRENT_STYLE["plot_bg"],
        margin=dict(l=48, r=24, t=36, b=48),
        colorway=CURRENT_STYLE["colorway"],
        legend=dict(
            bgcolor="rgba(0,0,0,0)", orientation="h",
            yanchor="bottom", y=1.02, xanchor="right", x=1,
            itemclick="toggleothers",
        ),
        hoverlabel=dict(
            bgcolor=CURRENT_STYLE["hover"],
            bordercolor="rgba(255,255,255,.15)"
        ),
        height=height,
        showlegend=show_legend,
        bargap=0.18, bargroupgap=0.08,
    )

    fig.update_xaxes(
        gridcolor=CURRENT_STYLE["grid"],
        zeroline=False, showline=False, ticks="outside",
        tickcolor="rgba(255,255,255,.15)", title_standoff=12,
        title=xtitle if xtitle else None
    )
    fig.update_yaxes(
        gridcolor=CURRENT_STYLE["grid"],
        zeroline=False, showline=False, ticks="outside",
        tickcolor="rgba(255,255,255,.15)", title_standoff=12,
        title=ytitle if ytitle else None
    )

    if title:
        fig.update_layout(title=dict(text=title, x=0.02, xanchor="left", y=0.95))

    # Barras limpias y (opcional) etiquetas de valor
    fig.update_traces(marker_line_width=0, selector=dict(type="bar"))
    if SHOW_VALUES:
        # Solo aplica a trazos de barra
        fig.update_traces(
            texttemplate="%{y}" if any(t.type == "bar" for t in fig.data) else None,
            textposition="outside"
        )
    return fig

# ---------------------- Utilidades de datos ----------------------
def quitar_tildes(s: str) -> str:
    s = str(s).strip().lower()
    s = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")

def normalizar_cols(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = (
        df.columns
        .str.strip()
        .str.lower()
        .str.replace(r"\s+", "_", regex=True)
        .str.replace(r"[^\w_]", "", regex=True)
    )
    return df

@st.cache_data(show_spinner=False)
def cargar_dataset(archivo_subido: bytes | None, nombre: str | None) -> pd.DataFrame:
    """
    Acepta CSV/XLSX subido; si no hay, usa data/NintendoGames.csv.
    Normaliza columnas, fechas, puntajes y genera 'año' y 'genres_list'.
    """
    if archivo_subido and nombre:
        ext = Path(nombre).suffix.lower()
        if ext in [".xlsx", ".xls"]:
            df = pd.read_excel(BytesIO(archivo_subido), engine="openpyxl")
        else:
            raw = archivo_subido.decode("utf-8", errors="ignore")
            df = pd.read_csv(StringIO(raw), low_memory=False)
    else:
        fallback = Path("data/NintendoGames.csv")
        if fallback.suffix.lower() in [".xlsx", ".xls"]:
            df = pd.read_excel(fallback, engine="openpyxl")
        else:
            df = pd.read_csv(fallback, low_memory=False, encoding="utf-8")

    df = normalizar_cols(df)

    # Fecha y año
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce", infer_datetime_format=True)
        df["año"] = df["date"].dt.year

    # Puntajes a numérico (acepta variantes)
    for c in ["meta_score", "userscore", "user_score"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")

    # Texto clave sin tildes
    for c in ["platform", "genres", "title", "developers", "esrb_rating"]:
        if c in df.columns:
            df[c] = df[c].astype(str).map(quitar_tildes)

    # Lista de géneros
    if "genres" in df.columns:
        df["genres_list"] = (
            df["genres"]
            .str.replace(r"[\[\]']", "", regex=True)
            .str.replace(";", ",")
            .str.split(",")
            .apply(lambda xs: [quitar_tildes(x) for x in xs] if isinstance(xs, list) else [])
        )
    else:
        df["genres_list"] = [[] for _ in range(len(df))]

    # Categorías (rendimiento)
    for c in ["platform", "esrb_rating"]:
        if c in df.columns:
            df[c] = df[c].astype("category")

    return df

def opciones_unicas(df: pd.DataFrame, col: str) -> list[str]:
    if col not in df.columns:
        return []
    vals = df[col].dropna().astype(str).tolist()
    return sorted(list(dict.fromkeys(vals)))

def generos_unicos(df: pd.DataFrame) -> list[str]:
    if "genres_list" not in df.columns:
        return []
    todos = set()
    for row in df["genres_list"]:
        for g in row:
            g = g.strip()
            if g:
                todos.add(g)
    return sorted(todos)

def filtrar_por_generos(df: pd.DataFrame, seleccion: list[str], modo_and: bool) -> pd.DataFrame:
    if not seleccion or "genres_list" not in df.columns:
        return df
    if modo_and:
        mask = df["genres_list"].apply(lambda gs: all(g in gs for g in seleccion))
    else:
        mask = df["genres_list"].apply(lambda gs: any(g in gs for g in seleccion))
    return df[mask]

# ---------------------- Sidebar: estilo + datos + filtros ----------------------
st.sidebar.header("🎨 Estilo de gráficos")
if "plot_style" not in st.session_state:
    st.session_state["plot_style"] = "Neon"
style = st.sidebar.selectbox(
    "Tema",
    list(PLOT_STYLES.keys()),
    index=list(PLOT_STYLES.keys()).index(st.session_state["plot_style"])
)
st.session_state["plot_style"] = style
CURRENT_STYLE, ACCENT, ACCENT_SOFT = apply_plotly_theme(style)

st.sidebar.subheader("⚙️ Opciones de gráficos")
SHOW_VALUES = st.sidebar.checkbox("Mostrar valores en barras", value=False)

st.sidebar.header("📥 Datos")
archivo = st.sidebar.file_uploader("Sube CSV o Excel (opcional)", type=["csv", "xlsx", "xls"])
nombre_archivo = archivo.name if archivo else None
archivo_bytes = archivo.getvalue() if archivo else None
df = cargar_dataset(archivo_bytes, nombre_archivo)

st.sidebar.header("🔎 Filtros")

# Botón limpiar filtros
if st.sidebar.button("🔄 Limpiar filtros"):
    for k in list(st.session_state.keys()):
        if any(k.lower().startswith(pref) for pref in
               ["buscar", "plataformas", "géneros", "coincidencia", "año", "metacritic", "puntaje"]):
            st.session_state.pop(k, None)
    st.experimental_rerun()

# Título
busqueda = st.sidebar.text_input("Buscar por título", placeholder="ej. zelda, mario kart…")
busc_norm = quitar_tildes(busqueda) if busqueda else ""

# Plataforma
plataformas = opciones_unicas(df, "platform")
sel_plats = st.sidebar.multiselect("Plataformas", plataformas, default=[])

# Géneros OR/AND
gens = generos_unicos(df)
sel_gens = st.sidebar.multiselect("Géneros", gens, default=[])
modo_generos = st.sidebar.radio("Coincidencia de géneros", ["Cualquiera (OR)", "Todos (AND)"], horizontal=True)
modo_and = modo_generos.startswith("Todos")

# Año
if "año" in df.columns and df["año"].notna().any():
    yr_min, yr_max = int(df["año"].min()), int(df["año"].max())
    sel_yr = st.sidebar.slider("Año", yr_min, yr_max, (yr_min, yr_max))
else:
    sel_yr = None

# Metacritic
col_meta = "meta_score" if "meta_score" in df.columns else None
if col_meta and df[col_meta].notna().any():
    mn, mx = int(df[col_meta].min()), int(df[col_meta].max())
    r_meta = st.sidebar.slider("Metacritic", mn, mx, (mn, mx))
else:
    r_meta = None

# User score
col_user = "user_score" if "user_score" in df.columns else ("userscore" if "userscore" in df.columns else None)
if col_user and df[col_user].notna().any():
    mn, mx = float(df[col_user].min()), float(df[col_user].max())
    r_user = st.sidebar.slider("Puntaje usuarios", float(mn), float(mx), (float(mn), float(mx)))
else:
    r_user = None

mostrar_diag = st.sidebar.checkbox("Mostrar diagnóstico de filtros")

# ---------------------- Aplicación de filtros + bitácora ----------------------
pasos = []
def log_paso(nombre: str, antes: int, despues: int, detalle: str = ""):
    pasos.append({
        "paso": nombre, "antes": antes, "después": despues,
        "variación": despues - antes, "detalle": detalle
    })

filtrado = df.copy()
log_paso("Inicio", 0, len(filtrado))

if busc_norm:
    before = len(filtrado)
    filtrado = filtrado[filtrado["title"].astype(str).map(quitar_tildes).str.contains(busc_norm, na=False)]
    log_paso("Filtro: título", before, len(filtrado), detalle=busqueda)

if sel_plats:
    before = len(filtrado)
    filtrado = filtrado[filtrado["platform"].isin(sel_plats)]
    log_paso("Filtro: plataformas", before, len(filtrado), detalle=", ".join(sel_plats))

if sel_gens:
    before = len(filtrado)
    filtrado = filtrar_por_generos(filtrado, sel_gens, modo_and)
    log_paso(f"Filtro: géneros ({'AND' if modo_and else 'OR'})", before, len(filtrado), detalle=", ".join(sel_gens))

if sel_yr and "año" in filtrado.columns:
    before = len(filtrado)
    a1, a2 = sel_yr
    filtrado = filtrado[(filtrado["año"] >= a1) & (filtrado["año"] <= a2)]
    log_paso("Filtro: año", before, len(filtrado), detalle=f"{a1}–{a2}")

if r_meta and col_meta:
    before = len(filtrado)
    m1, m2 = r_meta
    filtrado = filtrado[(filtrado[col_meta] >= m1) & (filtrado[col_meta] <= m2)]
    log_paso("Filtro: Metacritic", before, len(filtrado), detalle=f"{m1}–{m2}")

if r_user and col_user:
    before = len(filtrado)
    u1, u2 = r_user
    filtrado = filtrado[(filtrado[col_user] >= u1) & (filtrado[col_user] <= u2)]
    log_paso("Filtro: User Score", before, len(filtrado), detalle=f"{u1:.1f}–{u2:.1f}")

# ---------------------- Encabezado + KPIs ----------------------
st.title("🎮 Catálogo Nintendo")
st.caption("Búsqueda flexible por título, plataforma, géneros, año y puntajes.")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Juegos", f"{len(filtrado):,}")
if col_meta and filtrado[col_meta].notna().any():
    c2.metric("Meta ⌀", f"{filtrado[col_meta].mean():.1f}")
if col_user and filtrado[col_user].notna().any():
    c3.metric("Usuarios ⌀", f"{filtrado[col_user].mean():.1f}")
if "año" in filtrado.columns and filtrado["año"].notna().any():
    c4.metric("Rango años", f"{int(filtrado['año'].min())}–{int(filtrado['año'].max())}")

if filtrado.empty:
    st.warning("No hay resultados con los filtros actuales. Relaja alguno (géneros, puntajes, año…).")
    if mostrar_diag and pasos:
        st.subheader("Diagnóstico")
        st.dataframe(pd.DataFrame(pasos))
    st.stop()

# ---------------------- Selector de gráficos ----------------------
ver = st.multiselect(
    "📊 ¿Qué gráficos mostrar?",
    ["Año", "Metacritic", "Plataformas"],
    default=["Año", "Metacritic", "Plataformas"]
)

# --- Lanzamientos por año ---
if "Año" in ver and "año" in filtrado.columns and filtrado["año"].notna().any():
    st.subheader("Lanzamientos por año")
    yr_min, yr_max = int(filtrado["año"].min()), int(filtrado["año"].max())
    nbins = max(1, yr_max - yr_min + 1)
    fig = px.histogram(filtrado, x="año", nbins=nbins, histfunc="count", opacity=0.95)
    fig.update_traces(hovertemplate="Año: %{x}<br>Lanzamientos: %{y}<extra></extra>",
                      marker_color=ACCENT_SOFT)
    fig.update_xaxes(dtick=1)
    if SHOW_VALUES:
        fig.update_traces(texttemplate="%{y}", textposition="outside")
    st.plotly_chart(beautify(fig), use_container_width=True)

# --- Distribución de Metacritic ---
if "Metacritic" in ver and col_meta and filtrado[col_meta].notna().any():
    st.subheader("Distribución de Metacritic")
    fig = px.histogram(filtrado, x=col_meta, nbins=16, opacity=0.95)
    fig.update_traces(hovertemplate="Metacritic: %{x}<br>Juegos: %{y}<extra></extra>",
                      marker_color=ACCENT_SOFT)
    mean_val = float(filtrado[col_meta].mean())
    fig.add_vline(x=mean_val, line_dash="dot", line_width=2, line_color="rgba(255,255,255,.6)")
    fig.add_annotation(x=mean_val, y=1, yref="paper", showarrow=False,
                       text=f"Prom: {mean_val:.1f}", xanchor="left",
                       bgcolor="rgba(0,0,0,.3)", bordercolor="rgba(255,255,255,.15)",
                       borderwidth=1, align="left", font=dict(size=12))
    if SHOW_VALUES:
        fig.update_traces(texttemplate="%{y}", textposition="outside")
    st.plotly_chart(beautify(fig), use_container_width=True)

# --- Top plataformas ---
if "Plataformas" in ver and "platform" in filtrado.columns:
    st.subheader("Top plataformas")

    # value_counts -> DataFrame robusto en pandas 1.x y 2.x
    vc = filtrado["platform"].value_counts().head(10)
    try:
        top_plat = vc.reset_index(name="count")
        if top_plat.columns.tolist() == ["index", "count"]:
            top_plat = top_plat.rename(columns={"index": "platform"})
    except TypeError:
        top_plat = vc.reset_index()
        cols = list(top_plat.columns)
        if len(cols) >= 2:
            top_plat.columns = ["platform", "count"]
        else:
            top_plat = pd.DataFrame({"platform": vc.index, "count": vc.values})

    top_plat = top_plat.sort_values("count")

    fig = px.bar(top_plat, x="count", y="platform", orientation="h", text="count" if SHOW_VALUES else None)
    fig.update_traces(
        hovertemplate="Plataforma: %{y}<br>Juegos: %{x}<extra></extra>",
        textposition="outside" if SHOW_VALUES else "none",
        marker_color=ACCENT_SOFT,
    )
    st.plotly_chart(beautify(fig, height=480), use_container_width=True)

# ---------------------- Tabla con column_config ----------------------
st.subheader("Resultados")
meta_col = col_meta or ("meta_score" if "meta_score" in filtrado.columns else None)
user_col = col_user or ("user_score" if "user_score" in filtrado.columns else ("userscore" if "userscore" in filtrado.columns else None))

column_cfg = {
    "title": st.column_config.TextColumn("Título", width="medium", help="Nombre del juego"),
    "platform": st.column_config.TextColumn("Plataforma"),
}
if "año" in filtrado.columns:
    column_cfg["año"] = st.column_config.NumberColumn("Año", format="%d")
if meta_col and meta_col in filtrado.columns:
    column_cfg[meta_col] = st.column_config.NumberColumn("Meta", format="%.0f")
if user_col and user_col in filtrado.columns:
    column_cfg[user_col] = st.column_config.NumberColumn("Usuarios", format="%.1f")

st.dataframe(
    filtrado,
    use_container_width=True,
    hide_index=True,
    column_config=column_cfg
)

# ---------------------- Descarga ----------------------
csv_bytes = filtrado.to_csv(index=False).encode("utf-8")
st.download_button("⬇️ Descargar CSV filtrado", data=csv_bytes,
                   file_name="resultados_filtrados.csv", mime="text/csv")

# ---------------------- Calidad de datos ----------------------
with st.expander("🔍 Calidad de datos"):
    dups = 0
    if {"title","platform","date"} <= set(df.columns):
        dups = df.duplicated(subset=["title", "platform", "date"], keep=False).sum()
    st.write(f"Duplicados (título + plataforma + fecha): **{dups}**")
    nulos = df.isna().sum().sort_values(ascending=False)
    st.write("Valores nulos por columna:")
    st.dataframe(nulos.to_frame("nulos"))

# ---------------------- Diagnóstico (opcional) ----------------------
if mostrar_diag and pasos:
    st.subheader("Diagnóstico de filtros")
    st.dataframe(pd.DataFrame(pasos))
