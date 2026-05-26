"""
Quant System Dashboard — Streamlit app
Run: streamlit run ui/app.py

Pages:
  1. 数据浏览  — browse stock price history and candlestick chart
  2. 因子回测  — run all 22 factors, ranked by performance
  3. 策略详情  — equity curve, positions, yearly breakdown for one factor
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from datetime import date, timedelta

st.set_page_config(
    page_title="量化回测系统",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── Sidebar navigation ──────────────────────────────────────────────────────
st.sidebar.title("📈 量化回测系统")
page = st.sidebar.radio("导航", ["数据浏览", "因子回测", "策略详情"])
st.sidebar.divider()
st.sidebar.caption("数据来源: akshare (Sina)  ·  后复权")


# ─── Helpers ─────────────────────────────────────────────────────────────────

@st.cache_data(ttl=300)
def get_stock_list():
    from data.db import get_conn
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT code, name FROM stocks ORDER BY code"
        ).fetchall()
    return {f"{r[0]} {r[1]}": r[0] for r in rows}


@st.cache_data(ttl=300)
def get_price_history(code: str, start: str, end: str) -> pd.DataFrame:
    from data.db import get_conn
    with get_conn() as conn:
        df = pd.read_sql_query(
            "SELECT trade_date, open_price, close_price, high_price, low_price, "
            "volume, amount, turnover_rate, pct_change "
            "FROM daily_prices WHERE code=? AND trade_date BETWEEN ? AND ? ORDER BY trade_date",
            conn, params=[code, start, end]
        )
    return df


@st.cache_data(ttl=60)
def get_db_stats():
    from data.db import get_conn
    with get_conn() as conn:
        n_stocks = conn.execute("SELECT COUNT(DISTINCT code) FROM daily_prices").fetchone()[0]
        n_rows = conn.execute("SELECT COUNT(*) FROM daily_prices").fetchone()[0]
        last_date = conn.execute(
            "SELECT MAX(trade_date) FROM daily_prices"
        ).fetchone()[0]
    return n_stocks, n_rows, last_date


# ─── Page 1: 数据浏览 ─────────────────────────────────────────────────────────
def page_data_browser():
    st.title("数据浏览")

    n_stocks, n_rows, last_date = get_db_stats()
    c1, c2, c3 = st.columns(3)
    c1.metric("股票数量", f"{n_stocks:,}")
    c2.metric("历史记录", f"{n_rows:,}")
    c3.metric("最新日期", last_date or "—")
    st.divider()

    stock_map = get_stock_list()
    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        chosen = st.selectbox("选择股票", list(stock_map.keys()), index=0)
    with col2:
        start_dt = st.date_input("开始日期", value=date(2020, 1, 1))
    with col3:
        end_dt = st.date_input("结束日期", value=date.today())

    code = stock_map[chosen]
    df = get_price_history(code, start_dt.strftime("%Y%m%d"), end_dt.strftime("%Y%m%d"))

    if df.empty:
        st.warning("该股票在所选时间段内无数据")
        return

    # K-line chart
    fig = go.Figure()
    fig.add_trace(go.Candlestick(
        x=df["trade_date"],
        open=df["open_price"],
        high=df["high_price"],
        low=df["low_price"],
        close=df["close_price"],
        name="K线",
        increasing_line_color="#ef5350",
        decreasing_line_color="#26a69a",
    ))
    # MA20 overlay
    ma20 = df["close_price"].rolling(20).mean()
    fig.add_trace(go.Scatter(x=df["trade_date"], y=ma20, name="MA20",
                             line=dict(color="orange", width=1)))
    fig.update_layout(
        title=f"{chosen} K线图（后复权）",
        xaxis_rangeslider_visible=False,
        height=450,
        margin=dict(l=0, r=0, t=40, b=0),
    )
    st.plotly_chart(fig, use_container_width=True)

    # Volume bar
    fig_vol = px.bar(df, x="trade_date", y="amount", title="成交额（元）",
                     color_discrete_sequence=["#90caf9"])
    fig_vol.update_layout(height=200, margin=dict(l=0, r=0, t=30, b=0),
                          showlegend=False)
    st.plotly_chart(fig_vol, use_container_width=True)

    st.subheader("历史数据")
    display = df.copy()
    display["trade_date"] = display["trade_date"].astype(str)
    display["amount"] = (display["amount"] / 1e8).round(2)
    display = display.rename(columns={
        "trade_date": "日期", "open_price": "开盘", "close_price": "收盘",
        "high_price": "最高", "low_price": "最低",
        "volume": "成交量(手)", "amount": "成交额(亿)", "turnover_rate": "换手率%",
        "pct_change": "涨跌幅%",
    })
    st.dataframe(display.sort_values("日期", ascending=False).reset_index(drop=True),
                 use_container_width=True, height=300)


# ─── Page 2: 因子回测 ─────────────────────────────────────────────────────────
def page_factor_backtest():
    st.title("因子回测")
    st.caption("选择参数后点击「运行回测」，对全部 22 个因子打分并排名")

    with st.form("backtest_form"):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            start_dt = st.date_input("开始日期", value=date(2020, 1, 1))
        with c2:
            end_dt = st.date_input("结束日期", value=date(2023, 12, 31))
        with c3:
            top_n = st.number_input("持仓数量", min_value=3, max_value=30, value=10)
            rebalance = st.number_input("换仓频率(天)", min_value=1, max_value=20, value=5)
        with c4:
            fee = st.number_input("佣金 bp", min_value=0, max_value=30, value=3)
            slippage = st.number_input("滑点 bp", min_value=0, max_value=20, value=5)
        submitted = st.form_submit_button("🚀 运行回测", type="primary")

    if not submitted:
        st.info("设置参数后点击「运行回测」开始。全部 22 个因子大约需要 1-3 分钟。")
        return

    from backtest.engine import BacktestConfig, run_all_factors
    cfg = BacktestConfig(
        start_date=start_dt.strftime("%Y%m%d"),
        end_date=end_dt.strftime("%Y%m%d"),
        top_n=int(top_n),
        rebalance_days=int(rebalance),
        fee_bps=float(fee),
        slippage_bps=float(slippage),
    )

    with st.spinner("正在运行所有因子回测，请稍候..."):
        progress = st.progress(0)
        from factors.registry import ALL_FACTORS
        rows = []
        for i, factor in enumerate(ALL_FACTORS):
            try:
                from backtest.engine import run_backtest
                result = run_backtest(factor, cfg)
                row = {
                    "排名": 0,
                    "因子": factor.name,
                    "描述": factor.description,
                    "年化收益": result.metrics["annualized_return"],
                    "超额收益": result.metrics["excess_return"],
                    "基准收益": result.benchmark_metrics["annualized_return"],
                    "最大回撤": result.metrics["max_drawdown"],
                    "夏普": result.metrics["sharpe"],
                }
                rows.append(row)
            except Exception as e:
                pass
            progress.progress((i + 1) / len(ALL_FACTORS))

    if not rows:
        st.error("回测失败，请检查数据是否已初始化")
        return

    df = pd.DataFrame(rows).sort_values("年化收益", ascending=False).reset_index(drop=True)
    df["排名"] = range(1, len(df) + 1)
    st.session_state["backtest_results"] = df
    st.session_state["backtest_cfg"] = cfg

    # Color-coded table
    st.subheader("因子排名（按年化收益降序）")

    def color_val(val):
        if isinstance(val, float):
            color = "#c8e6c9" if val > 0 else "#ffcdd2"
            return f"background-color: {color}"
        return ""

    pct_cols = ["年化收益", "超额收益", "基准收益", "最大回撤"]
    display = df.copy()
    for col in pct_cols:
        display[col] = display[col].map(lambda x: f"{x:+.1%}")
    display["夏普"] = display["夏普"].map(lambda x: f"{x:.2f}")

    st.dataframe(display[["排名","因子","描述","年化收益","超额收益","基准收益","最大回撤","夏普"]],
                 use_container_width=True, hide_index=True, height=500)

    # Bar chart
    fig = px.bar(
        df.sort_values("年化收益"),
        x="年化收益", y="因子",
        color="年化收益",
        color_continuous_scale=["#ef5350", "#ffffff", "#66bb6a"],
        title="各因子年化收益",
        orientation="h",
    )
    fig.add_vline(x=df["基准收益"].iloc[0], line_dash="dash",
                  annotation_text="基准", line_color="gray")
    fig.update_layout(height=550, margin=dict(l=0, r=0, t=40, b=0),
                      coloraxis_showscale=False)
    st.plotly_chart(fig, use_container_width=True)

    st.caption("点击「策略详情」页查看任意因子的净值曲线和持仓明细")


# ─── Page 3: 策略详情 ─────────────────────────────────────────────────────────
def page_strategy_detail():
    st.title("策略详情")

    from factors.registry import FACTOR_MAP, ALL_FACTORS

    # Factor selector
    col1, col2 = st.columns([2, 3])
    with col1:
        factor_name = st.selectbox(
            "选择因子",
            [f.name for f in ALL_FACTORS],
            index=2,  # breakout_20d
        )
    with col2:
        c1, c2, c3 = st.columns(3)
        with c1:
            start_dt = st.date_input("开始", value=date(2020, 1, 1), key="det_start")
        with c2:
            end_dt = st.date_input("结束", value=date(2023, 12, 31), key="det_end")
        with c3:
            top_n = st.number_input("持仓数", 3, 30, 10, key="det_topn")
            rebalance = st.number_input("换仓(天)", 1, 20, 5, key="det_reb")

    if not st.button("运行", type="primary"):
        st.info("选择因子和参数后点击「运行」")
        return

    from backtest.engine import BacktestConfig, run_backtest
    cfg = BacktestConfig(
        start_date=start_dt.strftime("%Y%m%d"),
        end_date=end_dt.strftime("%Y%m%d"),
        top_n=int(top_n),
        rebalance_days=int(rebalance),
    )

    with st.spinner(f"运行 {factor_name} 回测..."):
        result = run_backtest(FACTOR_MAP[factor_name], cfg)

    s = result.metrics
    b = result.benchmark_metrics

    # Metrics row
    st.subheader(f"{factor_name}  ·  {FACTOR_MAP[factor_name].description}")
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("年化收益", f"{s['annualized_return']:+.1%}",
              delta=f"超额 {s['excess_return']:+.1%}")
    m2.metric("最大回撤", f"{s['max_drawdown']:.1%}")
    m3.metric("夏普比率", f"{s['sharpe']:.2f}")
    m4.metric("基准年化", f"{b['annualized_return']:+.1%}")
    m5.metric("基准最大回撤", f"{b['max_drawdown']:.1%}")

    # Equity curve
    nav_df = pd.DataFrame({
        "日期": result.nav.index,
        "策略净值": result.nav.values / result.nav.iloc[0],
        "基准净值": result.benchmark_nav.values / result.benchmark_nav.iloc[0],
    })
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=nav_df["日期"], y=nav_df["策略净值"],
                             name="策略", line=dict(color="#1976d2", width=2)))
    fig.add_trace(go.Scatter(x=nav_df["日期"], y=nav_df["基准净值"],
                             name="等权基准", line=dict(color="#90a4ae", width=1.5, dash="dot")))
    fig.update_layout(title="净值曲线（归一至1.0）", height=380,
                      margin=dict(l=0, r=0, t=40, b=0),
                      hovermode="x unified")
    st.plotly_chart(fig, use_container_width=True)

    # Drawdown chart
    running_max = result.nav.cummax()
    drawdown = (result.nav - running_max) / running_max * 100
    fig_dd = go.Figure(go.Scatter(
        x=drawdown.index, y=drawdown.values, fill="tozeroy",
        line=dict(color="#ef5350", width=1), name="回撤%"
    ))
    fig_dd.update_layout(title="策略回撤(%)", height=200,
                         margin=dict(l=0, r=0, t=30, b=0))
    st.plotly_chart(fig_dd, use_container_width=True)

    # Yearly breakdown
    st.subheader("分年度收益")
    nav_s = result.nav.copy()
    nav_s.index = pd.to_datetime(nav_s.index, format="%Y%m%d")
    bench_s = result.benchmark_nav.copy()
    bench_s.index = pd.to_datetime(bench_s.index, format="%Y%m%d")

    yearly = []
    for yr in sorted(nav_s.index.year.unique()):
        y_nav = nav_s[nav_s.index.year == yr]
        y_bench = bench_s[bench_s.index.year == yr]
        if len(y_nav) < 5:
            continue
        strat_ret = y_nav.iloc[-1] / y_nav.iloc[0] - 1
        bench_ret = y_bench.iloc[-1] / y_bench.iloc[0] - 1
        yearly.append({"年份": yr, "策略收益": strat_ret, "基准收益": bench_ret,
                       "超额收益": strat_ret - bench_ret})

    if yearly:
        yr_df = pd.DataFrame(yearly)
        fig_yr = go.Figure()
        fig_yr.add_trace(go.Bar(x=yr_df["年份"], y=yr_df["策略收益"],
                                name="策略", marker_color="#1976d2"))
        fig_yr.add_trace(go.Bar(x=yr_df["年份"], y=yr_df["基准收益"],
                                name="基准", marker_color="#90a4ae"))
        fig_yr.update_layout(barmode="group", title="分年度收益对比",
                             height=280, margin=dict(l=0, r=0, t=40, b=0),
                             yaxis_tickformat=".0%")
        st.plotly_chart(fig_yr, use_container_width=True)

        for col in ["策略收益", "基准收益", "超额收益"]:
            yr_df[col] = yr_df[col].map(lambda x: f"{x:+.1%}")
        st.dataframe(yr_df, hide_index=True, use_container_width=True)

    # Recent holdings
    st.subheader("最近持仓记录")
    if not result.trade_log.empty:
        tl = result.trade_log.tail(10).copy()
        tl["持仓"] = tl["holdings"].apply(lambda x: " | ".join(x) if isinstance(x, list) else str(x))
        st.dataframe(tl[["date", "n_positions", "持仓"]].rename(
            columns={"date": "日期", "n_positions": "持仓数"}),
            hide_index=True, use_container_width=True)


# ─── Router ──────────────────────────────────────────────────────────────────
if page == "数据浏览":
    page_data_browser()
elif page == "因子回测":
    page_factor_backtest()
elif page == "策略详情":
    page_strategy_detail()
