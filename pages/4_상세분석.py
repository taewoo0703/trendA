"""
백테스트 상세 분석 - 기간별 성과 및 상세 종목 분석
"""
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime, timedelta
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import BacktestConfig, ScoringConfig
from data.fetcher import get_fetcher
from scoring.trend import TrendScore
from analysis.visualization import create_detailed_trend_chart, create_candle_chart

st.set_page_config(page_title="백테스트 상세 분석", page_icon="🔬", layout="wide")

# CSS: 테이블 헤더 및 간격 조정
st.markdown("""
<style>
    .stDataFrame {margin-bottom: 20px;}
    .block-container {padding-top: 1rem; padding-bottom: 2rem;}
</style>
""", unsafe_allow_html=True)

st.title("🔬 백테스트 상세 분석 (기간별 성과)")

# 1. Validation
if "backtest_result" not in st.session_state:
    st.warning("⚠️ 백테스트 결과가 없습니다. **2_백테스트**에서 실행 후 확인해주세요.")
    st.stop()

result = st.session_state["backtest_result"]
if not hasattr(result, "rebalance_records") or not result.rebalance_records:
    st.error("⚠️ 리밸런싱 기록이 없습니다. 백테스트를 다시 실행해주세요.")
    st.stop()

records = result.rebalance_records

# --- Row 1: Summary & Date Selection ---
col_date, col_metrics = st.columns([1, 4])
with col_date:
    date_options = [r.date for r in records]
    selected_date = st.selectbox(
        "📅 분석 시점",
        options=date_options,
        format_func=lambda d: d.strftime("%Y-%m-%d"),
        index=len(date_options) - 1
    )

selected_record = next((r for r in records if r.date == selected_date), None)
if not selected_record:
    st.stop()

with col_metrics:
    # 수익률 등 계산
    idx = date_options.index(selected_date)
    pct_change, profit = 0.0, 0.0
    if idx > 0:
        prev = records[idx-1]
        profit = selected_record.portfolio_value - prev.portfolio_value
        if prev.portfolio_value > 0:
            pct_change = (profit / prev.portfolio_value) * 100
    
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("총 자산", f"{selected_record.portfolio_value:,.0f}원")
    m2.metric("기간 손익", f"{profit:,.0f}원", f"{pct_change:+.2f}%")
    m3.metric("현금 비중", f"{selected_record.cash / selected_record.portfolio_value * 100:.1f}%")
    m4.metric("종목 수", f"{len(selected_record.top_tickers)} / {selected_record.universe_size}")

st.divider()

# --- Row 2: Account Equity Chart ---
st.subheader("📉 계좌 수익률 추이")

# 벤치마크 선택
benchmark_options = {
    "KOSPI (KODEX 200)": "069500",
    "KOSDAQ (KODEX 코스닥150)": "229200"
}
selected_benchmarks = st.multiselect(
    "벤치마크 비교 (Buy & Hold)", 
    options=list(benchmark_options.keys()),
    default=[]
)

if not result.portfolio_values.empty:
    equity_df = result.portfolio_values.to_frame(name="value")
    start_date_str = equity_df.index[0].strftime("%Y%m%d")
    end_date_str = equity_df.index[-1].strftime("%Y%m%d")
    initial_capital = equity_df["value"].iloc[0]
    
    fig_eq = go.Figure()
    
    # 내 계좌
    fig_eq.add_trace(go.Scatter(
        x=equity_df.index, y=equity_df["value"],
        mode="lines", name="내 계좌", line=dict(color="green", width=2)
    ))
    
    # 벤치마크 추가
    fetcher = get_fetcher()
    for bm_name in selected_benchmarks:
        bm_ticker = benchmark_options[bm_name]
        try:
            bm_df = fetcher.get_ohlcv(bm_ticker, start_date_str, end_date_str)
            if not bm_df.empty:
                # 수익률 계산 후 초기 자본금에 맞춰 스케일링
                bm_df = bm_df.reindex(equity_df.index, method="ffill") # 날짜 맞춤
                bm_start_price = bm_df["close"].iloc[0]
                if bm_start_price > 0:
                    bm_values = (bm_df["close"] / bm_start_price) * initial_capital
                    fig_eq.add_trace(go.Scatter(
                        x=bm_df.index, y=bm_values,
                        mode="lines", name=bm_name,
                        line=dict(width=1, dash="dot")
                    ))
        except Exception:
            st.warning(f"벤치마크({bm_name}) 데이터 로드 실패")
    
    # Vertical Line for Selected Date (Unix ms)
    sel_ts = pd.Timestamp(selected_date).timestamp() * 1000
    fig_eq.add_vline(
        x=sel_ts,
        line_dash="dash", line_color="red", annotation_text="현재"
    )
    
    # Marker
    today_ts = pd.Timestamp(selected_date)
    if today_ts in equity_df.index:
        val = equity_df.loc[today_ts, "value"]
        fig_eq.add_trace(go.Scatter(
            x=[sel_ts], y=[val],
            mode="markers", marker=dict(color="red", size=8), showlegend=False
        ))
    
    fig_eq.update_layout(
        height=350, margin=dict(t=30, b=0),
        xaxis_title="Date", yaxis_title="Value (KRW)",
        template="plotly_white",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
    )
    st.plotly_chart(fig_eq, use_container_width=True)

st.divider()

# --- Row 3: All Rankings (Expandable) ---
with st.expander("📊 전체 랭킹 보기 (Click to Expand)", expanded=False):
    if selected_record.top_tickers:
        df_rank = pd.DataFrame(selected_record.top_tickers)
        st.dataframe(
            df_rank,
            column_config={
                "rank": "순위",
                "ticker": "코드",
                "name": "종목명",
                "composite": st.column_config.ProgressColumn("점수", format="%.1f", min_value=0, max_value=100),
                "trend": st.column_config.NumberColumn("추세", format="%.1f"),
                "centerline_deviation": st.column_config.NumberColumn("괴리", format="%.0f"),
            },
            hide_index=True,
            use_container_width=True
        )
    else:
        st.info("랭킹 정보가 없습니다.")

st.divider()

# --- Row 4: Holdings & Detail Analysis (2 Columns) ---
col_holdings, col_detail = st.columns([1, 1], gap="large")

# 4.1 Data Preparation for Holdings Table
df_holdings = pd.DataFrame(selected_record.holdings) if selected_record.holdings else pd.DataFrame()
target_tickers = set()
if selected_record.top_tickers:
    target_tickers = set(t["ticker"] for t in selected_record.top_tickers)

# 이전 달 기록 가져오기 (월간 수익률 계산용)
idx = date_options.index(selected_date)
prev_prices = {}
if idx > 0:
    prev_record = records[idx-1]
    # 이전 달의 holdings와 top_tickers에서 가격 추출
    if prev_record.holdings:
        for h in prev_record.holdings:
            prev_prices[h["ticker"]] = h["current_price"]
    if prev_record.top_tickers:
        for t in prev_record.top_tickers:
            # top_tickers에 이미 current_price 정보가 포함되어 있거나 
            # 없으면 당시 리밸런싱 시점의 종가를 사용해야 함
            # 여기서는 편의상 record 저장 시 ticker_names 매핑 전의 정보를 활용하거나 
            # 결과분석에서 가져온 가격 정보를 사용
            if "current_price" in t:
                prev_prices[t["ticker"]] = t["current_price"]
            elif "price" in t: # engine.py에서 저장 시의 필드명 확인 필요
                 prev_prices[t["ticker"]] = t["price"]

# 기존 보유 종목 처리
final_holdings = []
if not df_holdings.empty:
    for _, row in df_holdings.iterrows():
        status = "🟢유지" if row["ticker"] in target_tickers else "🔴매도"
        
        # 월간 수익률 계산
        current_price = row["current_price"]
        prev_price = prev_prices.get(row["ticker"])
        
        if prev_price and prev_price > 0:
            monthly_return = (current_price / prev_price - 1) * 100
        else:
            # 지난달 가격 정보 없으면 (이번달 신규였거나 등) 그냥 0 또는 보유기간 수익률과 동일 처리
            monthly_return = row.get("return_pct", 0) 
            
        final_holdings.append({
            "status": status,
            "ticker": row["ticker"],
            "name": row["name"],
            "total_return": row.get("return_pct", 0), # 보유기간 수익률
            "monthly_return": monthly_return, # 월간 수익률
            "profit": row.get("profit", 0),
            "market_value": row.get("market_value", 0),
            "avg_cost": row.get("avg_cost", 0)
        })

# 신규 진입 종목 추가
if selected_record.top_tickers:
    existing_tickers = set(df_holdings["ticker"]) if not df_holdings.empty else set()
    for t in selected_record.top_tickers:
        if t["ticker"] not in existing_tickers:
            final_holdings.append({
                "status": "🆕신규",
                "ticker": t["ticker"],
                "name": t.get("name", ""),
                "total_return": 0.0,
                "monthly_return": 0.0,
                "profit": 0.0,
                "market_value": 0.0,
                "avg_cost": 0.0
            })

df_final = pd.DataFrame(final_holdings)
if not df_final.empty:
    status_order = {"🔴매도": 0, "🆕신규": 1, "🟢유지": 2}
    df_final["status_code"] = df_final["status"].map(status_order)
    df_final.sort_values("status_code", inplace=True)

# 4.2 Holdings Table Display
with col_holdings:
    st.subheader("📋 포트폴리오 현황 (통합)")
    if not df_final.empty:
        event = st.dataframe(
            df_final[["status", "ticker", "name", "monthly_return", "total_return", "profit", "market_value"]],
            column_config={
                "status": "상태",
                "ticker": "코드",
                "name": "종목명",
                "monthly_return": st.column_config.NumberColumn("월간 수익률", format="%.2f%%"),
                "total_return": st.column_config.NumberColumn("보유기간 수익률", format="%.2f%%"),
                "profit": st.column_config.NumberColumn("손익", format="%d"),
                "market_value": st.column_config.NumberColumn("평가액", format="%d"),
            },
            hide_index=True,
            use_container_width=True,
            on_select="rerun",
            selection_mode="single-row",
            height=600
        )
    else:
        st.info("표시할 종목이 없습니다.")

# 4.3 Detail Analysis Chart
with col_detail:
    st.subheader("📈 상세 종목 분석 (매매 시점 표시)")
    
    selected_row = None
    if not df_final.empty and len(event.selection.rows) > 0:
        row_idx = event.selection.rows[0]
        selected_row = df_final.iloc[row_idx]
    
    if selected_row is not None:
        ticker = selected_row["ticker"]
        name = selected_row["name"]
        status = selected_row["status"]
        
        st.markdown(f"**{name} ({ticker}) - {status}**")
        
        # 데이터 로드
        fetcher = get_fetcher()
        lookback = st.session_state.get("scoring_config", ScoringConfig()).lookback_days
        # 차트 기간: 분석 시점 기준 뒤로 넉넉히 (매수 시점 포함 위해)
        end_str = selected_date.strftime("%Y%m%d")
        start_date_obj = selected_date - timedelta(days=lookback * 2) 
        
        with st.spinner("분석 중..."):
            df = fetcher.get_ohlcv(ticker, start_date_obj.strftime("%Y%m%d"), end_str)
            
            if not df.empty:
                # 뷰 데이터: 정확히 추세 계산 기간(lookback) 만큼만 표시
                df_view = df[df.index.date <= selected_date].tail(lookback)
                
                # 추세선 계산 (최근 lookback 기준)
                trend_scorer = TrendScore()
                # 추세선은 이미 df_view 전체가 계산 대상임
                trend_details = trend_scorer.calculate_detailed(df_view)
                
                # 기본 차트 생성 (전체 뷰 데이터 기준)
                
                fig = go.Figure()
                
                # 1. 캔들 차트
                fig.add_trace(go.Candlestick(
                    x=df_view.index,
                    open=df_view["open"], high=df_view["high"],
                    low=df_view["low"], close=df_view["close"],
                    name="Candle"
                ))
                
                # 2. 추세선 (계산된 구간만 표시)
                if "lines" in trend_details:
                    lines = trend_details["lines"]
                    # 시-종
                    if "start_end" in lines:
                        se = lines["start_end"]
                        fig.add_trace(go.Scatter(
                            x=[se["start"][0], se["end"][0]],
                            y=[se["start"][1], se["end"][1]],
                            mode="lines", name="Trend(Start-End)",
                            line=dict(color="blue", width=2, dash="dot")
                        ))
                    # 고-저
                    if "high_low" in lines:
                        hl = lines["high_low"]
                        fig.add_trace(go.Scatter(
                            x=[hl["start"][0], hl["end"][0]],
                            y=[hl["start"][1], hl["end"][1]],
                            mode="lines", name="Trend(High-Low)",
                            line=dict(color="orange", width=2, dash="dot")
                        ))

                # 3. 매매 시점 표시 (Trade Log)
                if result.trade_log:
                    # Trade Log가 DataFrame인지 객체인지 확인
                    t_log = result.trade_log if isinstance(result.trade_log, pd.DataFrame) else result.trade_log.to_dataframe()
                    
                    if not t_log.empty:
                        # 해당 종목의 매매 내역 필터링
                        ticker_trades = t_log[t_log["ticker"] == ticker].copy()
                        # 차트 기간 내 매매만 필터링
                        ticker_trades["date"] = pd.to_datetime(ticker_trades["date"])
                        view_start = pd.Timestamp(df_view.index[0])
                        view_end = pd.Timestamp(df_view.index[-1])
                        
                        mask = (ticker_trades["date"] >= view_start) & (ticker_trades["date"] <= view_end)
                        visible_trades = ticker_trades[mask]
                        
                        last_buy_price = None
                        
                        for _, trade in visible_trades.iterrows():
                            action = trade["action"]
                            price = trade["price"]
                            date_ts = trade["date"]
                            reason = trade.get("reason", "")
                            
                            is_sell = "SELL" in action
                            # 비중 조절(리밸런싱 매도)인 경우 구분
                            is_trimming = is_sell and ("REBALANCING" in reason or "TRIMMING" in reason)
                            
                            if is_trimming:
                                color = "orange"
                                symbol = "triangle-down"
                                text_label = "비중조절"
                                offset = 1.02
                            elif is_sell:
                                color = "red"
                                symbol = "triangle-down"
                                text_label = "매도"
                                offset = 1.05
                            else:
                                color = "green"
                                symbol = "triangle-up"
                                text_label = "매수"
                                offset = 0.95
                                
                            # 마커 표시 (Scatter 방식)
                            fig.add_trace(go.Scatter(
                                x=[pd.Timestamp(date_ts).timestamp() * 1000], 
                                y=[price * offset],
                                mode="markers+text",
                                marker=dict(symbol=symbol, size=12, color=color),
                                text=text_label, 
                                textposition="top center" if is_sell else "bottom center",
                                name=f"Trade ({action})"
                            ))
                            
                            if "BUY" in action:
                                last_buy_price = price
                            
                            # 매수 가격 선 표시
                            if "BUY" in action:
                                fig.add_hline(
                                    y=price, 
                                    line_dash="dot", line_color="green", opacity=0.5,
                                    annotation_text=f"Buy: {price:,.0f}", 
                                    annotation_position="bottom right"
                                )

                fig.update_layout(
                    title=f"{name} ({ticker}) 상세 분석",
                    xaxis_title="Date", yaxis_title="Price",
                    template="plotly_white",
                    height=500,
                    xaxis_rangeslider_visible=False
                )
                st.plotly_chart(fig, use_container_width=True)
                
            else:
                st.error("데이터 로드 실패")
    else:
        st.info("👈 왼쪽 목록에서 종목을 선택하세요.")
