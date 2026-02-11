"""
분석 페이지 - 백테스트 결과 상세 분석
"""
import streamlit as st
import pandas as pd
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from analysis.metrics import MetricsCalculator
from analysis.visualization import (
    create_portfolio_chart,
    create_drawdown_chart,
    create_monthly_returns_heatmap,
    create_trade_timeline
)

st.set_page_config(page_title="분석 - Trend Analyzer", page_icon="📊", layout="wide")

st.title("📊 백테스트 결과 분석")

# 결과 확인
if "backtest_result" not in st.session_state or st.session_state.backtest_result is None:
    st.warning("⚠️ 백테스트 결과가 없습니다. 먼저 **2_백테스트** 페이지에서 시뮬레이션을 실행해주세요.")
    st.stop()

result = st.session_state.backtest_result
ticker_names = st.session_state.get("ticker_names", {})

if result.portfolio_values is None or result.portfolio_values.empty:
    st.error("❌ 백테스트 결과 데이터가 비어있습니다.")
    st.stop()

st.divider()

# 성과 지표 계산
calculator = MetricsCalculator()
metrics = calculator.calculate(result.portfolio_values)

# 주요 지표 표시
st.subheader("📈 주요 성과 지표")

col1, col2, col3, col4, col5 = st.columns(5)

with col1:
    color = "normal" if metrics.total_return >= 0 else "inverse"
    st.metric("총 수익률", f"{metrics.total_return:+.2f}%")

with col2:
    st.metric("연환산 수익률 (CAGR)", f"{metrics.cagr:+.2f}%")

with col3:
    st.metric("최대 낙폭 (MDD)", f"{metrics.mdd:.2f}%")

with col4:
    st.metric("샤프비율", f"{metrics.sharpe_ratio:.2f}")

with col5:
    st.metric("승률 (월)", f"{metrics.win_rate:.1f}%")
from data.fetcher import get_fetcher
import plotly.graph_objects as go

st.divider()

# 탭으로 상세 분석 구분
tab1, tab2, tab3, tab4 = st.tabs(["📈 수익률 차트", "📉 낙폭 분석", "📅 월별 수익률", "💼 거래 내역"])

with tab1:
    st.subheader("포트폴리오 수익률 (vs 벤치마크)")
    
    # 벤치마크 선택
    benchmark_options = {
        "KOSPI (KODEX 200)": "069500",
        "KOSDAQ (KODEX 코스닥150)": "229200"
    }
    selected_benchmarks = st.multiselect(
        "벤치마크 추가 비교", 
        options=list(benchmark_options.keys()),
        default=[]
    )
    
    # 차트 생성
    if not result.portfolio_values.empty:
        equity_df = result.portfolio_values.to_frame(name="value")
        start_date_str = equity_df.index[0].strftime("%Y%m%d")
        end_date_str = equity_df.index[-1].strftime("%Y%m%d")
        initial_capital = equity_df["value"].iloc[0]
        
        fig = go.Figure()
        
        # 내 포트폴리오
        fig.add_trace(go.Scatter(
            x=equity_df.index, y=equity_df["value"],
            mode="lines", name="내 포트폴리오",
            line=dict(color="#2962FF", width=2)
        ))
        
        # 기본 벤치마크 (백테스트 시 지정된 것)
        if result.benchmark_values is not None:
             fig.add_trace(go.Scatter(
                x=result.benchmark_values.index, y=result.benchmark_values,
                mode="lines", name="Benchmark (Default)",
                line=dict(color="#B0BEC5", width=1, dash="dot")
            ))
            
        # 추가 선택 벤치마크
        fetcher = get_fetcher()
        for bm_name in selected_benchmarks:
            bm_ticker = benchmark_options[bm_name]
            try:
                bm_df = fetcher.get_ohlcv(bm_ticker, start_date_str, end_date_str)
                if not bm_df.empty:
                    # 수익률 계산 후 초기 자본금에 맞춰 스케일링
                    bm_df = bm_df.reindex(equity_df.index, method="ffill")
                    bm_start_price = bm_df["close"].iloc[0]
                    if bm_start_price > 0:
                        bm_values = (bm_df["close"] / bm_start_price) * initial_capital
                        fig.add_trace(go.Scatter(
                            x=bm_df.index, y=bm_values,
                            mode="lines", name=bm_name,
                            line=dict(width=1, dash="dash")
                        ))
            except Exception:
                pass
                
        fig.update_layout(
            title="Equity Curve",
            xaxis_title="Date",
            yaxis_title="Value (KRW)",
            template="plotly_white",
            hovermode="x unified",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
        )
        st.plotly_chart(fig, use_container_width=True)

    
    # 벤치마크 비교 지표
    if result.benchmark_values is not None and not result.benchmark_values.empty:
        st.markdown("##### 벤치마크 대비 성과")
        
        bm_metrics = calculator.calculate(result.benchmark_values)
        
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            alpha = metrics.cagr - bm_metrics.cagr
            st.metric("알파", f"{alpha:+.2f}%")
        
        with col2:
            st.metric("벤치마크 CAGR", f"{bm_metrics.cagr:+.2f}%")
        
        with col3:
            st.metric("벤치마크 MDD", f"{bm_metrics.mdd:.2f}%")
        
        with col4:
            st.metric("벤치마크 샤프", f"{bm_metrics.sharpe_ratio:.2f}")

with tab2:
    st.subheader("낙폭 (Drawdown) 분석")
    
    fig = create_drawdown_chart(result.portfolio_values)
    st.plotly_chart(fig, use_container_width=True)
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.metric("최대 낙폭 (MDD)", f"{metrics.mdd:.2f}%")
    
    with col2:
        st.metric("MDD 기간", f"{metrics.mdd_duration}일")
    
    with col3:
        st.metric("칼마비율 (CAGR/MDD)", f"{metrics.calmar_ratio:.2f}")

with tab3:
    st.subheader("월별 수익률 히트맵")
    
    monthly_returns = calculator.get_monthly_returns(result.portfolio_values)
    
    if not monthly_returns.empty:
        fig = create_monthly_returns_heatmap(monthly_returns)
        st.plotly_chart(fig, use_container_width=True)
        
        # 데이터 테이블
        with st.expander("📋 월별 수익률 데이터"):
            st.dataframe(
                monthly_returns.style.format("{:.2f}%", na_rep="-")
                .background_gradient(cmap="RdYlGn", vmin=-10, vmax=10),
                use_container_width=True
            )

with tab4:
    st.subheader("거래 내역")
    
    if result.trade_log and result.trade_log.trades:
        trade_df = result.trade_log.to_dataframe()
        
        # 거래 타임라인 차트
        fig = create_trade_timeline(trade_df)
        st.plotly_chart(fig, use_container_width=True)
        
        # 거래 통계
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric("총 거래 횟수", len(trade_df))
        
        with col2:
            buy_count = len(trade_df[trade_df["action"].isin(["BUY", "PYRAMID"])])
            st.metric("매수 횟수", buy_count)
        
        with col3:
            sell_count = len(trade_df[trade_df["action"].isin(["SELL", "STOP_LOSS"])])
            st.metric("매도 횟수", sell_count)
        
        with col4:
            total_commission = trade_df["commission"].sum()
            st.metric("총 수수료", f"₩{total_commission:,.0f}")
        
        # 액션별 통계
        st.markdown("##### 액션별 거래 현황")
        action_stats = trade_df.groupby("action").agg({
            "amount": ["count", "sum"],
            "commission": "sum"
        }).round(0)
        action_stats.columns = ["횟수", "총 금액", "수수료"]
        st.dataframe(action_stats, use_container_width=True)
        
        # 거래 내역 테이블
        with st.expander("📋 전체 거래 내역"):
            display_df = trade_df.copy()
            display_df["date"] = pd.to_datetime(display_df["date"]).dt.strftime("%Y-%m-%d")
            display_df["price"] = display_df["price"].apply(lambda x: f"₩{x:,.0f}")
            display_df["amount"] = display_df["amount"].apply(lambda x: f"₩{x:,.0f}")
            
            st.dataframe(display_df, use_container_width=True)
            
            # CSV 다운로드
            csv = trade_df.to_csv(index=False, encoding="utf-8-sig")
            st.download_button(
                "📥 거래 내역 다운로드 (CSV)",
                csv,
                "trade_history.csv",
                "text/csv"
            )
    else:
        st.info("거래 내역이 없습니다.")

st.divider()

# 최종 포트폴리오 상태
st.subheader("💼 최종 포트폴리오 상태")

if result.final_portfolio and result.final_portfolio.positions:
    # 마지막 날 가격 (간단하게 처리)
    final_prices = {
        ticker: pos.avg_cost * 1.0  # 실제로는 마지막 가격을 사용해야 함
        for ticker, pos in result.final_portfolio.positions.items()
    }
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.metric("보유 현금", f"₩{result.final_portfolio.cash:,.0f}")
    
    with col2:
        total_value = result.final_portfolio.total_value(final_prices)
        st.metric("총 자산", f"₩{total_value:,.0f}")
    
    # 포지션 테이블
    positions_data = []
    for ticker, pos in result.final_portfolio.positions.items():
        positions_data.append({
            "종목코드": ticker,
            "종목명": pos.name,
            "수량": pos.shares,
            "평균단가": f"₩{pos.avg_cost:,.0f}",
            "매수일": str(pos.entry_date)
        })
    
    if positions_data:
        st.dataframe(pd.DataFrame(positions_data), use_container_width=True)
else:
    st.info("현재 보유 중인 포지션이 없습니다.")

# 리밸런싱 이력
if result.rebalance_dates:
    with st.expander(f"📅 리밸런싱 일정 ({len(result.rebalance_dates)}회)"):
        rebalance_df = pd.DataFrame({
            "리밸런싱 일자": [str(d) for d in result.rebalance_dates]
        })
        st.dataframe(rebalance_df, use_container_width=True)

# 상세 지표
st.divider()
st.subheader("📊 상세 성과 지표")

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown("##### 수익률 지표")
    st.write(f"- 총 수익률: {metrics.total_return:+.2f}%")
    st.write(f"- 연환산 수익률 (CAGR): {metrics.cagr:+.2f}%")
    st.write(f"- 이익/손실 비율: {metrics.profit_factor:.2f}")

with col2:
    st.markdown("##### 위험 지표")
    st.write(f"- 연환산 변동성: {metrics.volatility:.2f}%")
    st.write(f"- 최대 낙폭 (MDD): {metrics.mdd:.2f}%")
    st.write(f"- MDD 기간: {metrics.mdd_duration}일")

with col3:
    st.markdown("##### 위험조정 수익률")
    st.write(f"- 샤프비율: {metrics.sharpe_ratio:.2f}")
    st.write(f"- 소르티노비율: {metrics.sortino_ratio:.2f}")
    st.write(f"- 칼마비율: {metrics.calmar_ratio:.2f}")
