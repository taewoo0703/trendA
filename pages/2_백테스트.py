"""
백테스트 실행 페이지
"""
import streamlit as st
from datetime import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import UniverseConfig, ScoringConfig, BacktestConfig
from data.fetcher import get_fetcher
from universe.builder import UniverseBuilder
from backtest.engine import BacktestEngine

st.set_page_config(page_title="백테스트 - Trend Analyzer", page_icon="🚀", layout="wide")

st.title("🚀 백테스트 실행")
st.markdown("설정된 파라미터로 백테스트를 실행합니다.")

# 세션 상태 확인
if "universe_config" not in st.session_state:
    st.warning("⚠️ 설정이 초기화되지 않았습니다. 먼저 **1_설정** 페이지에서 파라미터를 설정해주세요.")
    st.stop()

if "backtest_config" not in st.session_state:
    st.warning("⚠️ 백테스트 설정이 없습니다. 먼저 **1_설정** 페이지에서 파라미터를 설정해주세요.")
    st.stop()

# 백테스트 결과 세션 상태
if "backtest_result" not in st.session_state:
    st.session_state.backtest_result = None

st.divider()

# 현재 설정 표시
st.subheader("📋 현재 설정")
col1, col2, col3, col4 = st.columns(4)

with col1:
    st.metric("시장", st.session_state.universe_config.market)
with col2:
    st.metric("투자 종목 수", f"{st.session_state.backtest_config.top_n_stocks}개")
with col3:
    st.metric("리밸런싱 주기", f"{st.session_state.backtest_config.rebalance_months}개월")
with col4:
    strategies = []
    if st.session_state.backtest_config.stop_loss_enabled:
        strategies.append("손절")
    if st.session_state.backtest_config.pyramid_enabled:
        strategies.append("피라미딩")
    st.metric("추가 전략", ", ".join(strategies) if strategies else "없음")

st.divider()

# 백테스트 실행 버튼
st.subheader("▶️ 백테스트 실행")

# 기간 확인
start_date = st.session_state.backtest_config.start_date
end_date = st.session_state.backtest_config.end_date

if start_date is None or end_date is None:
    st.error("❌ 백테스트 기간이 설정되지 않았습니다. 설정 페이지에서 기간을 설정해주세요.")
    st.stop()

if start_date >= end_date:
    st.error("❌ 시작일이 종료일보다 이후입니다. 올바른 기간을 설정해주세요.")
    st.stop()

days_diff = (end_date - start_date).days
st.info(f"📅 백테스트 기간: {start_date} ~ {end_date} ({days_diff}일, 약 {days_diff // 30}개월)")

# 실행 버튼
if st.button("🚀 백테스트 시작", type="primary", use_container_width=True):
    # 진행률 표시
    progress_bar = st.progress(0)
    status_text = st.empty()
    log_container = st.container()
    
    logs = []
    
    def update_progress(message: str, progress: float):
        progress_bar.progress(progress)
        status_text.text(message)
        logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] {message}")
    
    try:
        # 1. 유니버스 구성
        update_progress("유니버스 구성 중...", 0.05)
        
        universe_builder = UniverseBuilder(st.session_state.universe_config)
        universe_df = universe_builder.build(start_date.strftime("%Y%m%d"))
        
        if universe_df.empty:
            st.error("❌ 유니버스가 비어있습니다. 설정을 확인해주세요.")
            st.stop()
        
        universe_tickers = universe_df["ticker"].tolist()
        ticker_names = dict(zip(universe_df["ticker"], universe_df["name"]))
        
        logs.append(f"유니버스 구성 완료: {len(universe_tickers)}개 종목")
        
        # 2. 백테스트 엔진 실행
        update_progress("백테스트 엔진 초기화...", 0.1)
        
        engine = BacktestEngine(
            config=st.session_state.backtest_config,
            scoring_config=st.session_state.scoring_config,
            progress_callback=update_progress
        )
        
        result = engine.run(
            universe_tickers=universe_tickers,
            ticker_names=ticker_names,
            start_date=start_date.strftime("%Y%m%d"),
            end_date=end_date.strftime("%Y%m%d")
        )
        
        # 결과 저장
        st.session_state.backtest_result = result
        st.session_state.ticker_names = ticker_names
        
        update_progress("백테스트 완료!", 1.0)
        
        # 로그 표시
        with log_container:
            with st.expander("📝 실행 로그", expanded=True):
                for log in logs:
                    st.text(log)
        
        st.success("✅ 백테스트가 완료되었습니다! **3_분석** 페이지에서 결과를 확인하세요.")
        
        # 간단한 결과 미리보기
        if result.portfolio_values is not None and not result.portfolio_values.empty:
            st.divider()
            st.subheader("📊 결과 미리보기")
            
            col1, col2, col3, col4 = st.columns(4)
            
            initial_value = result.portfolio_values.iloc[0]
            final_value = result.portfolio_values.iloc[-1]
            total_return = (final_value / initial_value - 1) * 100
            
            with col1:
                st.metric("초기 자산", f"₩{initial_value:,.0f}")
            with col2:
                st.metric("최종 자산", f"₩{final_value:,.0f}")
            with col3:
                st.metric("총 수익률", f"{total_return:+.2f}%")
            with col4:
                trade_count = len(result.trade_log.trades) if result.trade_log else 0
                st.metric("총 거래 횟수", f"{trade_count}회")
            
            if st.session_state.backtest_config.stop_loss_enabled:
                col1, col2 = st.columns(2)
                with col1:
                    st.metric("손절 횟수", f"{result.stop_loss_count}회")
                with col2:
                    st.metric("피라미딩 횟수", f"{result.pyramid_count}회")
            
    except Exception as e:
        st.error(f"❌ 백테스트 실행 중 오류가 발생했습니다: {str(e)}")
        import traceback
        with st.expander("오류 상세"):
            st.code(traceback.format_exc())

# 이전 결과가 있으면 표시
if st.session_state.backtest_result is not None:
    st.divider()
    st.info("💡 이전 백테스트 결과가 있습니다. **3_분석** 페이지에서 상세 결과를 확인하세요.")
    
    result = st.session_state.backtest_result
    
    if result.portfolio_values is not None and not result.portfolio_values.empty:
        import plotly.graph_objects as go
        
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=result.portfolio_values.index,
            y=result.portfolio_values.values,
            mode="lines",
            name="포트폴리오",
            line=dict(color="#2196F3", width=2)
        ))
        
        if result.benchmark_values is not None and not result.benchmark_values.empty:
            fig.add_trace(go.Scatter(
                x=result.benchmark_values.index,
                y=result.benchmark_values.values,
                mode="lines",
                name="벤치마크",
                line=dict(color="#9E9E9E", width=1.5, dash="dash")
            ))
        
        fig.update_layout(
            title="포트폴리오 가치 추이",
            xaxis_title="날짜",
            yaxis_title="자산 가치 (원)",
            template="plotly_white",
            hovermode="x unified"
        )
        fig.update_yaxes(tickformat=",")
        
        st.plotly_chart(fig, use_container_width=True)
