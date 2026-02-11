"""
설정 페이지 - 백테스트 파라미터 설정
"""
import streamlit as st
from datetime import date, timedelta
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import UniverseConfig, ScoringConfig, BacktestConfig
from universe.builder import get_universe_options

st.set_page_config(page_title="설정 - Trend Analyzer", page_icon="⚙️", layout="wide")

st.title("⚙️ 백테스트 설정")
st.markdown("백테스트에 사용할 파라미터를 설정합니다.")

# 세션 상태 초기화
if "universe_config" not in st.session_state:
    st.session_state.universe_config = UniverseConfig()
if "scoring_config" not in st.session_state:
    st.session_state.scoring_config = ScoringConfig()
if "backtest_config" not in st.session_state:
    st.session_state.backtest_config = BacktestConfig()

st.divider()

# 탭으로 구분
tab1, tab2, tab3 = st.tabs(["📋 유니버스", "📊 스코어링", "🎯 백테스트"])

with tab1:
    st.subheader("종목풀 설정")
    
    col1, col2 = st.columns(2)
    
    with col1:
        market = st.selectbox(
            "시장 선택",
            options=["ALL", "KOSPI", "KOSDAQ", "ETF"],
            index=["ALL", "KOSPI", "KOSDAQ", "ETF"].index(st.session_state.universe_config.market),
            help="백테스트할 시장을 선택하세요"
        )
        st.session_state.universe_config.market = market
        
        # ETF 선택 시 시가총액/거래대금 필터 비활성화
        is_etf = market == "ETF"
        
        top_n = st.slider(
            "시가총액 상위 N개",
            min_value=20,
            max_value=500,
            value=st.session_state.universe_config.top_n,
            step=10,
            help="시가총액 상위 N개 종목을 유니버스로 선택 (ETF 제외)",
            disabled=is_etf
        )
        st.session_state.universe_config.top_n = top_n
        
        # 거래대금 상위 N개 (0이면 미사용)
        use_volume_filter = st.checkbox(
            "거래대금 필터 사용",
            value=st.session_state.universe_config.top_n_volume > 0,
            help="최근 20일 거래대금 기준 상위 종목 필터링 (ETF 제외)",
            disabled=is_etf
        )
        
        top_n_volume = 0
        if use_volume_filter:
            top_n_volume = st.slider(
                "거래대금 상위 N개",
                min_value=20,
                max_value=500,
                value=st.session_state.universe_config.top_n_volume if st.session_state.universe_config.top_n_volume > 0 else 100,
                step=10,
                disabled=is_etf
            )
            
        st.session_state.universe_config.top_n_volume = top_n_volume
        
        if is_etf:
            st.caption("ℹ️ ETF는 시가총액/거래대금 필터가 적용되지 않습니다.")
    
    with col2:
        if market in ["ETF", "ALL"]:
            st.markdown("##### ETF 유형 필터")
            etf_types = []
            
            if st.checkbox("주식형 ETF", value="STOCK" in st.session_state.universe_config.etf_types):
                etf_types.append("STOCK")
            if st.checkbox("레버리지 ETF", value="LEVERAGE" in st.session_state.universe_config.etf_types):
                etf_types.append("LEVERAGE")
            if st.checkbox("인버스 ETF", value="INVERSE" in st.session_state.universe_config.etf_types):
                etf_types.append("INVERSE")
            if st.checkbox("채권형 ETF", value="BOND" in st.session_state.universe_config.etf_types):
                etf_types.append("BOND")
            if st.checkbox("원자재 ETF", value="COMMODITY" in st.session_state.universe_config.etf_types):
                etf_types.append("COMMODITY")
            
            st.session_state.universe_config.etf_types = etf_types
            
            if not etf_types:
                st.info("선택하지 않으면 레버리지/인버스를 제외한 ETF가 포함됩니다.")
    
    st.divider()
    
    st.markdown("##### 커스텀 종목 (선택사항)")
    custom_tickers = st.text_area(
        "종목 코드 입력 (쉼표로 구분)",
        value=", ".join(st.session_state.universe_config.custom_tickers),
        help="직접 종목 코드를 입력하면 위 설정은 무시됩니다. 예: 005930, 000660, 035720"
    )
    
    if custom_tickers.strip():
        tickers = [t.strip() for t in custom_tickers.split(",") if t.strip()]
        st.session_state.universe_config.custom_tickers = tickers
        st.success(f"✅ {len(tickers)}개 종목 입력됨")
    else:
        st.session_state.universe_config.custom_tickers = []

with tab2:
    st.subheader("스코어링 설정")
    
    st.markdown("##### 스코어 가중치")
    st.info("추세강도와 중심선 괴리의 가중치를 조절하세요. 합계가 100%가 되도록 자동 조정됩니다.")
    
    col1, col2 = st.columns(2)
    
    with col1:
        trend_weight = st.slider(
            "📈 추세강도 가중치 (%)",
            min_value=0,
            max_value=100,
            value=int(st.session_state.scoring_config.trend_weight * 100),
            help="상승추세가 강할수록 높은 점수"
        )
    
    with col2:
        deviation_weight = 100 - trend_weight
        st.metric("📉 중심선 괴리 가중치", f"{deviation_weight}%")
    
    st.session_state.scoring_config.trend_weight = trend_weight / 100
    st.session_state.scoring_config.deviation_weight = deviation_weight / 100
    
    st.divider()
    
    lookback = st.slider(
        "📅 분석 기간 (영업일)",
        min_value=20,
        max_value=250,
        value=st.session_state.scoring_config.lookback_days,
        help="추세 계산에 사용할 과거 데이터 기간"
    )
    st.session_state.scoring_config.lookback_days = lookback
    
    st.markdown(f"약 **{lookback // 20}개월** 데이터를 기반으로 추세를 분석합니다.")

with tab3:
    st.subheader("백테스트 설정")
    
    # 기간 설정
    st.markdown("##### 📅 백테스트 기간")
    col1, col2 = st.columns(2)
    
    with col1:
        default_start = date.today() - timedelta(days=365 * 3)  # 3년 전
        start_date = st.date_input(
            "시작일",
            value=st.session_state.backtest_config.start_date or default_start
        )
        st.session_state.backtest_config.start_date = start_date
    
    with col2:
        end_date = st.date_input(
            "종료일",
            value=st.session_state.backtest_config.end_date or date.today()
        )
        st.session_state.backtest_config.end_date = end_date
    
    st.divider()
    
    # 투자 설정
    st.markdown("##### 💰 투자 설정")
    col1, col2, col3 = st.columns(3)
    
    with col1:
        initial_capital = st.number_input(
            "초기 자본금 (원)",
            min_value=1_000_000,
            max_value=10_000_000_000,
            value=int(st.session_state.backtest_config.initial_capital),
            step=10_000_000,
            format="%d"
        )
        st.session_state.backtest_config.initial_capital = float(initial_capital)
    
    with col2:
        top_n_stocks = st.slider(
            "투자 종목 수",
            min_value=1,
            max_value=50,
            value=st.session_state.backtest_config.top_n_stocks,
            help="스코어 상위 N개 종목에 투자"
        )
        st.session_state.backtest_config.top_n_stocks = top_n_stocks
    
    with col3:
        rebalance_months = st.selectbox(
            "리밸런싱 주기",
            options=[1, 2, 3, 6, 12],
            index=[1, 2, 3, 6, 12].index(st.session_state.backtest_config.rebalance_months),
            format_func=lambda x: f"{x}개월"
        )
        st.session_state.backtest_config.rebalance_months = rebalance_months
    
    st.divider()
    
    # 손절/피라미딩 설정
    st.markdown("##### 🎯 베팅 전략")
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown("**손절 전략**")
        stop_loss_enabled = st.toggle(
            "손절 활성화",
            value=st.session_state.backtest_config.stop_loss_enabled
        )
        st.session_state.backtest_config.stop_loss_enabled = stop_loss_enabled
        
        if stop_loss_enabled:
            stop_loss_pct = st.slider(
                "손절 비율 (%)",
                min_value=1.0,
                max_value=30.0,
                value=st.session_state.backtest_config.stop_loss_pct,
                step=0.5,
                help="매수가 대비 n% 하락 시 손절"
            )
            st.session_state.backtest_config.stop_loss_pct = stop_loss_pct
    
    with col2:
        st.markdown("**피라미딩 전략**")
        pyramid_enabled = st.toggle(
            "피라미딩 활성화",
            value=st.session_state.backtest_config.pyramid_enabled,
            disabled=not stop_loss_enabled,
            help="손절이 활성화되어야 사용 가능"
        )
        st.session_state.backtest_config.pyramid_enabled = pyramid_enabled if stop_loss_enabled else False
        
        if pyramid_enabled and stop_loss_enabled:
            pyramid_max = st.slider(
                "최대 집중 비율 (%)",
                min_value=10.0,
                max_value=50.0,
                value=st.session_state.backtest_config.pyramid_max_concentration,
                step=5.0,
                help="한 종목에 투자할 수 있는 최대 비중"
            )
            st.session_state.backtest_config.pyramid_max_concentration = pyramid_max
    
    st.divider()
    
    # 거래 비용
    st.markdown("##### 💸 거래 비용")
    col1, col2 = st.columns(2)
    
    with col1:
        commission = st.number_input(
            "수수료 (%)",
            min_value=0.0,
            max_value=1.0,
            value=st.session_state.backtest_config.commission_pct,
            step=0.005,
            format="%.3f"
        )
        st.session_state.backtest_config.commission_pct = commission
    
    with col2:
        slippage = st.number_input(
            "슬리피지 (%)",
            min_value=0.0,
            max_value=1.0,
            value=st.session_state.backtest_config.slippage_pct,
            step=0.01,
            format="%.2f"
        )
        st.session_state.backtest_config.slippage_pct = slippage

# 설정 요약
st.divider()
st.subheader("📋 현재 설정 요약")

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown("**유니버스**")
    st.write(f"- 시장: {st.session_state.universe_config.market}")
    st.write(f"- 시가총액 상위: {st.session_state.universe_config.top_n}개")
    if st.session_state.universe_config.custom_tickers:
        st.write(f"- 커스텀: {len(st.session_state.universe_config.custom_tickers)}개")

with col2:
    st.markdown("**스코어링**")
    st.write(f"- 추세강도: {st.session_state.scoring_config.trend_weight * 100:.0f}%")
    st.write(f"- 중심선 괴리: {st.session_state.scoring_config.deviation_weight * 100:.0f}%")
    st.write(f"- 분석기간: {st.session_state.scoring_config.lookback_days}일")

with col3:
    st.markdown("**백테스트**")
    st.write(f"- 기간: {st.session_state.backtest_config.start_date} ~ {st.session_state.backtest_config.end_date}")
    st.write(f"- 투자종목: {st.session_state.backtest_config.top_n_stocks}개")
    st.write(f"- 리밸런싱: {st.session_state.backtest_config.rebalance_months}개월")

# 다음 단계 안내
st.divider()
st.info("👉 설정을 완료했다면 **2_백테스트** 페이지로 이동하여 시뮬레이션을 실행하세요.")
