
import os
import io
import glob
import pandas as pd
import numpy as np
import streamlit as st

st.set_page_config(page_title="Megaline Recruiter Dashboard", layout="wide")

# -----------------------------
# Helpers
# -----------------------------
@st.cache_data(show_spinner=False)
def load_csv_any(patterns):
    search_roots = ["data", "."]
    for root in search_roots:
        for pat in patterns:
            for p in glob.glob(os.path.join(root, pat)):
                try:
                    return pd.read_csv(p)
                except Exception:
                    pass
    return None

def kpi_metric(col, label, value, help_txt=None):
    if isinstance(value, float):
        try:
            if abs(value) >= 1000:
                s = f"{value:,.0f}"
            else:
                s = f"{value:,.2f}"
        except Exception:
            s = str(value)
    else:
        s = f"{value:,}" if isinstance(value, (int, np.integer)) else str(value)
    col.metric(label, s, help=help_txt)

# -----------------------------
# Load data (sidebar + upload)
# -----------------------------
st.sidebar.title("Data Sources")

users = load_csv_any(["megaline_users.csv"])
plans = load_csv_any(["megaline_plans.csv"])
calls = load_csv_any(["megaline_calls.csv"])
messages = load_csv_any(["megaline_messages.csv"])
internet = load_csv_any(["megaline_internet.csv"])

with st.sidebar.expander("Upload CSVs (optional)", expanded=not (users is not None and plans is not None)):
    up_users = st.file_uploader("megaline_users.csv", type=["csv"], key="up_users")
    up_plans = st.file_uploader("megaline_plans.csv", type=["csv"], key="up_plans")
    up_calls = st.file_uploader("megaline_calls.csv", type=["csv"], key="up_calls")
    up_messages = st.file_uploader("megaline_messages.csv", type=["csv"], key="up_messages")
    up_internet = st.file_uploader("megaline_internet.csv", type=["csv"], key="up_internet")

if up_users is not None: users = pd.read_csv(up_users)
if up_plans is not None: plans = pd.read_csv(up_plans)
if up_calls is not None: calls = pd.read_csv(up_calls)
if up_messages is not None: messages = pd.read_csv(up_messages)
if up_internet is not None: internet = pd.read_csv(up_internet)

st.sidebar.markdown("**Detected files:**")
st.sidebar.write({
    "users": users is not None,
    "plans": plans is not None,
    "calls": calls is not None,
    "messages": messages is not None,
    "internet": internet is not None,
})

if users is None or plans is None:
    st.warning("Please provide at least **megaline_users.csv** and **megaline_plans.csv** (via `data/` folder or uploads).")
    st.stop()

# -----------------------------
# Prepare & Join
# -----------------------------
users = users.copy()
plans = plans.copy()

id_col = "user_id" if "user_id" in users.columns else users.columns[0]
plan_key_users = "plan" if "plan" in users.columns else ("tariff" if "tariff" in users.columns else None)
plan_key_plans = "plan" if "plan" in plans.columns else ("tariff" if "tariff" in plans.columns else None)
city_col = "city" if "city" in users.columns else (None)

if plan_key_users and plan_key_plans:
    users_plans = users.merge(plans, left_on=plan_key_users, right_on=plan_key_plans, how="left", suffixes=("", "_plan"))
else:
    users_plans = users.copy()

# Normalize dates
for df in [calls, messages, internet]:
    if df is not None and "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df["month"] = df["date"].dt.to_period("M").dt.to_timestamp()

# Aggregate usage per user-month
def group_monthly(df, id_fallback_cols, agg_spec):
    if df is None: 
        return None
    # choose id column
    ucol = "user_id"
    if "user_id" not in df.columns:
        for c in id_fallback_cols:
            if c in df.columns:
                ucol = c
                break
        else:
            ucol = df.columns[0]
    g = df.groupby([ucol, "month"], dropna=False).agg(**agg_spec).reset_index()
    g = g.rename(columns={ucol: "user_id"})
    return g

agg_calls = group_monthly(
    calls,
    [id_col],
    {"total_calls": ("duration", "count") if calls is not None and "duration" in calls.columns else ("id", "count"),
     "mins": ("duration", "sum") if calls is not None and "duration" in calls.columns else ("duration", "sum")}
)
agg_messages = group_monthly(
    messages, [id_col], {"sms_count": ("user_id", "size") if messages is not None and "user_id" in (messages.columns if messages is not None else []) else ("id","count")}
)
if messages is not None and "sms_count" not in (agg_messages.columns if agg_messages is not None else []):
    # fallback if previous grouping didn't work
    try:
        ucol = "user_id" if "user_id" in messages.columns else messages.columns[0]
        agg_messages = messages.groupby([ucol, "month"]).size().reset_index(name="sms_count").rename(columns={ucol:"user_id"})
    except Exception:
        pass

agg_internet = None
if internet is not None:
    ucol = "user_id" if "user_id" in internet.columns else (id_col if id_col in internet.columns else internet.columns[0])
    vol_col = "mb_used" if "mb_used" in internet.columns else ("volume" if "volume" in internet.columns else None)
    if vol_col is not None:
        agg_internet = internet.groupby([ucol, "month"], dropna=False)[vol_col].sum().reset_index().rename(columns={ucol:"user_id", vol_col:"mb_used"})

# Combine
monthly = None
for part in [agg_calls, agg_messages, agg_internet]:
    monthly = part if monthly is None else monthly.merge(part, on=["user_id", "month"], how="outer")
if monthly is not None:
    monthly = monthly.fillna(0)

# -----------------------------
# Sidebar filters and page selector
# -----------------------------
st.sidebar.markdown("---")
page = st.sidebar.radio("Navegación", ["Dashboard", "Exploración", "Top Ciudades", "About"])

# Global filters for users
plan_filter = None
city_filter = None
if plan_key_users and plan_key_users in users_plans.columns:
    plan_filter = st.sidebar.multiselect("Plan", options=sorted(users_plans[plan_key_users].dropna().unique().tolist()))
if city_col and city_col in users_plans.columns:
    city_filter = st.sidebar.multiselect("Ciudad", options=sorted(users_plans[city_col].dropna().unique().tolist()))

filtered_users = users_plans.copy()
if city_filter:
    filtered_users = filtered_users[filtered_users[city_col].isin(city_filter)]
if plan_filter:
    filtered_users = filtered_users[filtered_users[plan_key_users].isin(plan_filter)]

# Helper: monthly filtered by users
def monthly_filtered():
    if monthly is None or filtered_users.empty: 
        return None
    return monthly.merge(filtered_users[[id_col]].rename(columns={id_col:"user_id"}), on="user_id", how="inner")

# -----------------------------
# Pages
# -----------------------------
if page == "Dashboard":
    st.title("📊 Megaline Recruiter Dashboard")
    st.caption("Render + Streamlit • Visualiza el análisis sin instalar nada")

    c1, c2, c3, c4 = st.columns(4)
    kpi_metric(c1, "Usuarios", len(filtered_users))
    if "monthly_fee" in filtered_users.columns:
        kpi_metric(c2, "Tarifa mensual promedio", filtered_users["monthly_fee"].mean(), "Promedio del plan")
    elif "rub_monthly_fee" in filtered_users.columns:
        kpi_metric(c2, "Tarifa mensual promedio (RUB)", filtered_users["rub_monthly_fee"].mean())
    else:
        kpi_metric(c2, "Columnas de plan", filtered_users.columns.size)

    m = monthly_filtered()
    if m is not None:
        kpi_metric(c3, "Minutos/mes (prom)", m.get("mins", pd.Series([0])).mean() if "mins" in m.columns else 0)
        kpi_metric(c4, "Datos MB/mes (prom)", m.get("mb_used", pd.Series([0])).mean() if "mb_used" in m.columns else 0)
    else:
        kpi_metric(c3, "Minutos/mes (prom)", 0)
        kpi_metric(c4, "Datos MB/mes (prom)", 0)

    st.subheader("Distribución de planes")
    if plan_key_users and plan_key_users in filtered_users.columns and not filtered_users.empty:
        plan_counts = filtered_users[plan_key_users].value_counts().reset_index()
        plan_counts.columns = ["plan", "usuarios"]
        st.bar_chart(plan_counts.set_index("plan"))
    else:
        st.info("No hay columna de plan detectable para graficar.")

    if (m is not None) and plan_key_users and plan_key_users in filtered_users.columns and not filtered_users.empty:
        st.subheader("Uso promedio por plan y mes")
        m2 = m.merge(filtered_users[[id_col, plan_key_users]].rename(columns={id_col:"user_id"}), on="user_id", how="inner")
        usage = m2.groupby([plan_key_users, "month"]).agg(
            mean_mins=("mins", "mean") if "mins" in m2.columns else ("user_id", "count"),
            mean_mb=("mb_used", "mean") if "mb_used" in m2.columns else ("user_id", "count"),
            mean_sms=("sms_count", "mean") if "sms_count" in m2.columns else ("user_id", "count"),
        ).reset_index()
        st.write("**Minutos promedio por mes**")
        pivot_mins = usage.pivot(index="month", columns=plan_key_users, values="mean_mins").fillna(0)
        st.line_chart(pivot_mins)
        st.write("**MB promedio por mes**")
        pivot_mb = usage.pivot(index="month", columns=plan_key_users, values="mean_mb").fillna(0)
        st.line_chart(pivot_mb)

elif page == "Exploración":
    st.title("🔎 Exploración de Datos")
    st.write("Explora tablas clave con filtros aplicados.")
    st.write("**Usuarios (filtrados)**")
    st.dataframe(filtered_users.head(500))

    m = monthly_filtered()
    if m is not None:
        st.write("**Métricas mensuales (filtradas)**")
        st.dataframe(m.head(1000))
    else:
        st.info("Sube o incluye CSV de uso (calls/messages/internet) para ver métricas mensuales.")

elif page == "Top Ciudades":
    st.title("🏙️ Top Ciudades por Consumo")
    m = monthly_filtered()
    if m is None or city_col is None or city_col not in filtered_users.columns:
        st.info("Se requieren métricas mensuales y la columna `city` en usuarios para esta vista.")
    else:
        # attach cities
        m_city = m.merge(filtered_users[[id_col, city_col]].rename(columns={id_col:"user_id"}), on="user_id", how="left")
        # By MB
        if "mb_used" in m_city.columns:
            top_mb = m_city.groupby(city_col, as_index=False)["mb_used"].mean().sort_values("mb_used", ascending=False).head(10).set_index(city_col)
            st.subheader("MB promedio por mes — Top 10 ciudades")
            st.bar_chart(top_mb)
        else:
            st.info("No hay datos de internet (`mb_used`) para graficar consumo de MB.")

        # By minutes
        if "mins" in m_city.columns:
            top_mins = m_city.groupby(city_col, as_index=False)["mins"].mean().sort_values("mins", ascending=False).head(10).set_index(city_col)
            st.subheader("Minutos promedio por mes — Top 10 ciudades")
            st.bar_chart(top_mins)
        # By SMS
        if "sms_count" in m_city.columns:
            top_sms = m_city.groupby(city_col, as_index=False)["sms_count"].mean().sort_values("sms_count", ascending=False).head(10).set_index(city_col)
            st.subheader("SMS promedio por mes — Top 10 ciudades")
            st.bar_chart(top_sms)

elif page == "About":
    st.title("👋 Sobre el proyecto")
    st.markdown("""
**Autor:** Raul Rey — Data Analyst  
**Stack:** Python, Pandas, Streamlit, Render  
**Objetivo:** Permitir a reclutadores visualizar insights clave sin instalación local.

**Características:**
- Ingesta flexible de datos (carpeta `data/` o carga manual).
- KPIs y filtros por plan/ciudad.
- Gráficos por plan y **Top 10 ciudades** por consumo.
- Exportación de resumen a CSV.
- Listo para **Render** con `Procfile`.

**Start Command (Render):**
```
streamlit run app.py --server.port=$PORT --server.address=0.0.0.0
```
    """)

# -----------------------------
# Export summary
# -----------------------------
st.markdown("---")
if st.checkbox("Activar exportación de resumen CSV"):
    if monthly is not None:
        m = monthly_filtered()
        if m is not None:
            summary = m.groupby("user_id", as_index=False).agg(
                calls_per_month=("total_calls", "mean") if "total_calls" in m.columns else ("user_id", "size"),
                mins_per_month=("mins", "mean") if "mins" in m.columns else ("user_id", "size"),
                sms_per_month=("sms_count", "mean") if "sms_count" in m.columns else ("user_id", "size"),
                mb_per_month=("mb_used", "mean") if "mb_used" in m.columns else ("user_id", "size"),
            )
            buff = io.StringIO()
            summary.to_csv(buff, index=False)
            st.download_button("⬇️ Descargar resumen CSV", data=buff.getvalue(), file_name="megaline_summary.csv", mime="text/csv")
        else:
            st.info("No hay datos para exportar con los filtros actuales.")
    else:
        st.info("Sube o incluye los CSV de uso para habilitar el resumen (calls/messages/internet).")
