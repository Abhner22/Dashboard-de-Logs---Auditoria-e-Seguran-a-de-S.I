import os

import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Relatório de Logs", page_icon="📊", layout="wide")

# ---------------------------------------------------------------------------
# CONFIGURAÇÃO (só mexa aqui se o arquivo mudar de lugar)
# ---------------------------------------------------------------------------
PASTA_DO_APP = os.path.dirname(os.path.abspath(__file__))
# Por padrão, procura o arquivo de logs na mesma pasta do app.py
CAMINHO_PADRAO = os.path.join(PASTA_DO_APP, "LOG 2MI.gz")
ARQUIVO_CACHE = os.path.join(PASTA_DO_APP, "logs_cache.parquet")

COLUNAS = [
    "timestamp", "level", "service", "host", "trace_id", "client_ip", "country",
    "method", "route", "status", "duration_ms", "user_id", "event", "order_id",
    "order_value", "user_agent",
]
CATEGORIAS = [
    "level", "service", "host", "client_ip", "country", "method", "route",
    "event", "user_agent",
]


# ---------------------------------------------------------------------------
# LEITURA DOS DADOS
# ---------------------------------------------------------------------------
def converter_para_parquet(caminho_gz: str, caminho_parquet: str) -> None:
    """Lê o .gz em pedaços, enxuga as colunas e salva um cache rápido (parquet)."""
    barra = st.progress(0.0, text="Lendo o arquivo de logs...")
    partes = []
    linhas_lidas = 0
    leitor = pd.read_json(
        caminho_gz,
        lines=True,
        chunksize=200_000,
        compression="gzip",
        convert_dates=False,
        dtype=False,
    )
    for parte in leitor:
        parte = parte.reindex(columns=COLUNAS)
        parte["timestamp"] = pd.to_datetime(parte["timestamp"], format="ISO8601", utc=True).dt.tz_localize(None)
        partes.append(parte)
        linhas_lidas += len(parte)
        barra.progress(
            min(linhas_lidas / 2_000_000, 0.95),
            text=f"{linhas_lidas:,} linhas lidas...".replace(",", "."),
        )

    barra.progress(0.97, text="Organizando os dados...")
    df = pd.concat(partes, ignore_index=True)
    for coluna in CATEGORIAS:
        df[coluna] = df[coluna].astype("category")
    df["order_value"] = df["order_value"].fillna(0)
    df.to_parquet(caminho_parquet, index=False)
    barra.progress(1.0, text=f"Pronto! {len(df):,} linhas.".replace(",", "."))


@st.cache_resource(show_spinner="Carregando dados...")
def carregar(caminho_parquet: str) -> pd.DataFrame:
    return pd.read_parquet(caminho_parquet)


def fmt(n) -> str:
    return f"{int(n):,}".replace(",", ".")


# ---------------------------------------------------------------------------
# PRIMEIRA EXECUÇÃO: criar o cache
# ---------------------------------------------------------------------------
st.title("📊 Relatório interativo de logs")

caminho = st.sidebar.text_input("Arquivo de logs (.gz)", CAMINHO_PADRAO)

if not os.path.exists(ARQUIVO_CACHE):
    st.info(
        "Primeira execução: o app precisa ler o arquivo de 2 milhões de linhas e "
        "criar um cache. Isso leva alguns minutos, **mas só acontece uma vez**."
    )
    if st.button("▶️ Processar arquivo de logs", type="primary"):
        if not os.path.exists(caminho):
            st.error("Não encontrei o arquivo nesse caminho. Confira o caminho na barra lateral.")
        else:
            converter_para_parquet(caminho, ARQUIVO_CACHE)
            st.rerun()
    st.stop()

if st.sidebar.button("🔄 Reprocessar arquivo"):
    os.remove(ARQUIVO_CACHE)
    st.cache_resource.clear()
    st.rerun()

df = carregar(ARQUIVO_CACHE)

# ---------------------------------------------------------------------------
# FILTROS (barra lateral)
# ---------------------------------------------------------------------------
st.sidebar.header("Filtros")

data_min, data_max = df["timestamp"].min(), df["timestamp"].max()
periodo = st.sidebar.date_input(
    "Período",
    value=(data_min.date(), data_max.date()),
    min_value=data_min.date(),
    max_value=data_max.date(),
)
if isinstance(periodo, tuple) and len(periodo) == 2:
    inicio, fim = periodo
else:
    inicio = fim = periodo[0] if isinstance(periodo, tuple) else periodo


def opcoes(coluna):
    return sorted(df[coluna].cat.categories.astype(str))


sel_level = st.sidebar.multiselect("Nível (level)", opcoes("level"), default=opcoes("level"))
sel_service = st.sidebar.multiselect("Serviço", opcoes("service"), default=opcoes("service"))
sel_country = st.sidebar.multiselect("País", opcoes("country"), default=opcoes("country"))
sel_event = st.sidebar.multiselect("Evento (vazio = todos)", opcoes("event"))

mask = (
    (df["timestamp"] >= pd.Timestamp(inicio))
    & (df["timestamp"] < pd.Timestamp(fim) + pd.Timedelta(days=1))
    & df["level"].isin(sel_level)
    & df["service"].isin(sel_service)
    & df["country"].isin(sel_country)
)
if sel_event:
    mask &= df["event"].isin(sel_event)
f = df[mask]

if f.empty:
    st.warning("Nenhum evento com esses filtros.")
    st.stop()

st.caption(
    f"Mostrando {fmt(len(f))} de {fmt(len(df))} eventos "
    f"({f['timestamp'].min():%d/%m/%Y %H:%M} a {f['timestamp'].max():%d/%m/%Y %H:%M}, horário UTC)"
)

# ---------------------------------------------------------------------------
# INDICADORES (KPIs)
# ---------------------------------------------------------------------------
duracoes = f.loc[f["duration_ms"] > 0, "duration_ms"]
usuarios = f.loc[f["user_id"] != "anonymous", "user_id"].nunique()

c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Total de eventos", fmt(len(f)))
c2.metric("% WARN/ERROR", f"{f['level'].isin(['WARN', 'ERROR']).mean() * 100:.1f}%")
c3.metric("% erros 5xx", f"{(f['status'] >= 500).mean() * 100:.2f}%")
c4.metric("Latência p95", f"{duracoes.quantile(0.95):.0f} ms" if len(duracoes) else "-")
c5.metric("Usuários distintos", fmt(usuarios))
c6.metric("IPs distintos", fmt(f["client_ip"].nunique()))

aba1, aba2, aba3, aba4, aba5 = st.tabs(
    ["📈 Visão geral", "⚡ Desempenho", "🛡️ Segurança", "🛒 Checkout", "🔎 Buscar / dados"]
)

# ---------------------------------------------------------------------------
# ABA 1 - VISÃO GERAL
# ---------------------------------------------------------------------------
with aba1:
    janela = st.selectbox(
        "Agrupar eventos por",
        ["1 minuto", "5 minutos", "1 hora", "1 dia"],
        index=2,
    )
    freq = {"1 minuto": "1min", "5 minutos": "5min", "1 hora": "1h", "1 dia": "1D"}[janela]
    serie = (
        f.groupby([f["timestamp"].dt.floor(freq), "level"], observed=True)
        .size()
        .reset_index(name="eventos")
    )
    fig = px.area(serie, x="timestamp", y="eventos", color="level", title="Eventos ao longo do tempo")
    st.plotly_chart(fig, use_container_width=True)

    col_a, col_b = st.columns(2)
    por_servico = f["service"].value_counts().loc[lambda s: s > 0].reset_index()
    por_servico.columns = ["service", "eventos"]
    col_a.plotly_chart(
        px.bar(por_servico, x="eventos", y="service", orientation="h", title="Eventos por serviço"),
        use_container_width=True,
    )
    por_level = f["level"].value_counts().loc[lambda s: s > 0].reset_index()
    por_level.columns = ["level", "eventos"]
    col_b.plotly_chart(
        px.pie(por_level, names="level", values="eventos", title="Distribuição por nível", hole=0.4),
        use_container_width=True,
    )

    col_c, col_d = st.columns(2)
    por_evento = f["event"].value_counts().loc[lambda s: s > 0].head(15).reset_index()
    por_evento.columns = ["event", "eventos"]
    col_c.plotly_chart(
        px.bar(por_evento, x="eventos", y="event", orientation="h", title="Top 15 eventos"),
        use_container_width=True,
    )
    por_status = f["status"].value_counts().loc[lambda s: s > 0].reset_index()
    por_status.columns = ["status", "eventos"]
    por_status["status"] = por_status["status"].astype(str)
    fig_status = px.bar(por_status, x="status", y="eventos", title="Códigos de status HTTP")
    fig_status.update_xaxes(type="category")
    col_d.plotly_chart(fig_status, use_container_width=True)

    por_pais = f["country"].value_counts().loc[lambda s: s > 0].reset_index()
    por_pais.columns = ["country", "eventos"]
    st.plotly_chart(
        px.bar(por_pais, x="country", y="eventos", title="Eventos por país"),
        use_container_width=True,
    )

# ---------------------------------------------------------------------------
# ABA 2 - DESEMPENHO
# ---------------------------------------------------------------------------
with aba2:
    st.caption("Considera só eventos com duração maior que 0 ms.")
    lat = f[f["duration_ms"] > 0]
    if lat.empty:
        st.info("Sem dados de duração nesse filtro.")
    else:
        tabela = (
            lat.groupby("service", observed=True)["duration_ms"]
            .agg(
                eventos="count",
                media="mean",
                p50=lambda s: s.quantile(0.5),
                p95=lambda s: s.quantile(0.95),
                p99=lambda s: s.quantile(0.99),
                maximo="max",
            )
            .round(1)
            .reset_index()
        )
        st.subheader("Latência por serviço (ms)")
        st.dataframe(tabela, use_container_width=True, hide_index=True)

        p95_tempo = (
            lat.groupby([lat["timestamp"].dt.floor("1h"), "service"], observed=True)["duration_ms"]
            .quantile(0.95)
            .reset_index()
        )
        st.plotly_chart(
            px.line(p95_tempo, x="timestamp", y="duration_ms", color="service", title="Latência p95 por hora"),
            use_container_width=True,
        )

        amostra = lat.sample(min(len(lat), 100_000), random_state=1)
        st.plotly_chart(
            px.histogram(amostra, x="duration_ms", nbins=60, title="Distribuição de latência (amostra de 100 mil eventos)"),
            use_container_width=True,
        )

        rotas = (
            lat.groupby("route", observed=True)["duration_ms"]
            .agg(requisicoes="count", p95=lambda s: s.quantile(0.95))
            .round(1)
            .sort_values("p95", ascending=False)
            .head(15)
            .reset_index()
        )
        st.subheader("Rotas mais lentas (p95, mínimo de 100 requisições)")
        st.dataframe(rotas[rotas["requisicoes"] >= 100], use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
# ABA 3 - SEGURANÇA
# ---------------------------------------------------------------------------
with aba3:
    waf = f[f["service"] == "waf-edge"]
    if waf.empty:
        st.info("Nenhum evento do WAF (waf-edge) nesse filtro.")
    else:
        s1, s2, s3 = st.columns(3)
        s1.metric("Eventos do WAF", fmt(len(waf)))
        s2.metric("Requisições bloqueadas (403)", fmt((waf["status"] == 403).sum()))
        s3.metric("Rate limit (429)", fmt((waf["status"] == 429).sum()))

        col_a, col_b = st.columns(2)
        ev = waf["event"].value_counts().loc[lambda s: s > 0].reset_index()
        ev.columns = ["event", "eventos"]
        col_a.plotly_chart(
            px.bar(ev, x="eventos", y="event", orientation="h", title="Tipos de evento no WAF"),
            use_container_width=True,
        )
        rotas_alvo = waf["route"].value_counts().loc[lambda s: s > 0].head(15).reset_index()
        rotas_alvo.columns = ["route", "eventos"]
        col_b.plotly_chart(
            px.bar(rotas_alvo, x="eventos", y="route", orientation="h", title="Rotas mais atacadas"),
            use_container_width=True,
        )

        col_c, col_d = st.columns(2)
        ips = waf["client_ip"].value_counts().loc[lambda s: s > 0].head(15).reset_index()
        ips.columns = ["client_ip", "eventos"]
        col_c.plotly_chart(
            px.bar(ips, x="eventos", y="client_ip", orientation="h", title="Top 15 IPs com mais eventos no WAF"),
            use_container_width=True,
        )
        agentes = waf["user_agent"].value_counts().loc[lambda s: s > 0].head(10).reset_index()
        agentes.columns = ["user_agent", "eventos"]
        col_d.plotly_chart(
            px.bar(agentes, x="eventos", y="user_agent", orientation="h", title="User agents no WAF"),
            use_container_width=True,
        )

        ataques = (
            waf.groupby([waf["timestamp"].dt.floor("1h"), "event"], observed=True)
            .size()
            .reset_index(name="eventos")
        )
        st.plotly_chart(
            px.line(ataques, x="timestamp", y="eventos", color="event", title="Eventos do WAF por hora"),
            use_container_width=True,
        )

    # Falhas de login em qualquer serviço
    login = f[f["route"].astype(str).str.contains("login", case=False)]
    if not login.empty:
        st.subheader("Rotas de login")
        resumo = login["status"].value_counts().loc[lambda s: s > 0].reset_index()
        resumo.columns = ["status", "eventos"]
        st.dataframe(resumo, use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
# ABA 4 - CHECKOUT
# ---------------------------------------------------------------------------
with aba4:
    pedidos = f[f["order_id"].notna()]
    if pedidos.empty:
        st.info("Nenhum evento de pedido nesse filtro.")
    else:
        por_evento = (
            pedidos.groupby("event", observed=True)["order_id"]
            .nunique()
            .sort_values(ascending=False)
            .reset_index(name="pedidos")
        )
        k1, k2, k3 = st.columns(3)
        total_pedidos = pedidos["order_id"].nunique()
        k1.metric("Pedidos distintos", fmt(total_pedidos))
        rejeitados = pedidos.loc[pedidos["event"] == "checkout_rejected", "order_id"].nunique()
        k2.metric("Pedidos rejeitados", fmt(rejeitados))
        k3.metric("Taxa de rejeição", f"{rejeitados / total_pedidos * 100:.1f}%")

        st.plotly_chart(
            px.bar(por_evento, x="pedidos", y="event", orientation="h", title="Pedidos distintos por tipo de evento"),
            use_container_width=True,
        )

        col_a, col_b = st.columns(2)
        falhas = pedidos[pedidos["level"].isin(["WARN", "ERROR"])]["event"].value_counts().loc[lambda s: s > 0].reset_index()
        falhas.columns = ["event", "eventos"]
        col_a.plotly_chart(
            px.bar(falhas, x="eventos", y="event", orientation="h", title="Eventos de falha em pedidos"),
            use_container_width=True,
        )
        por_hora = (
            pedidos[pedidos["event"] == "checkout_received"]
            .groupby(pedidos["timestamp"].dt.floor("1h"))["order_id"]
            .nunique()
            .reset_index(name="pedidos")
        )
        col_b.plotly_chart(
            px.line(por_hora, x="timestamp", y="pedidos", title="Pedidos recebidos por hora"),
            use_container_width=True,
        )

        com_valor = pedidos[pedidos["order_value"] > 0]
        if not com_valor.empty:
            concluidas = com_valor[com_valor["event"] == "purchase_completed"]
            if concluidas.empty:
                base = com_valor
                titulo = "Valor dos pedidos por hora (1 evento por pedido)"
            else:
                base = concluidas
                titulo = "Valor das compras concluídas por hora"
            # cada pedido conta uma única vez, mesmo que tenha vários eventos com valor
            base = base.drop_duplicates(subset="order_id")
            receita = (
                base.groupby(base["timestamp"].dt.floor("1h"))["order_value"]
                .sum()
                .reset_index()
            )
            st.plotly_chart(
                px.line(receita, x="timestamp", y="order_value", title=titulo),
                use_container_width=True,
            )

# ---------------------------------------------------------------------------
# ABA 5 - BUSCA E DADOS
# ---------------------------------------------------------------------------
with aba5:
    st.subheader("Rastrear um pedido, trace ou usuário")
    b1, b2, b3 = st.columns(3)
    q_trace = b1.text_input("trace_id")
    q_order = b2.text_input("order_id (ex.: ord_000000000003)")
    q_user = b3.text_input("user_id (ex.: usr_77395)")

    achados = df
    if q_trace:
        achados = achados[achados["trace_id"] == q_trace.strip()]
    if q_order:
        achados = achados[achados["order_id"] == q_order.strip()]
    if q_user:
        achados = achados[achados["user_id"] == q_user.strip()]

    if q_trace or q_order or q_user:
        st.dataframe(achados.sort_values("timestamp").head(2000), use_container_width=True, hide_index=True)
    else:
        st.caption("Amostra dos primeiros 1.000 eventos do filtro atual:")
        st.dataframe(f.head(1000), use_container_width=True, hide_index=True)
