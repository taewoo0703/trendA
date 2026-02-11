"""
종목 탐색 - 현재 시점 스코어링 결과 조회 및 상세 분석
"""
import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import UniverseConfig, ScoringConfig
from data.fetcher import get_fetcher
from universe.builder import UniverseBuilder
from scoring.composite import CompositeScore
from scoring.trend import TrendScore
from analysis.visualization import create_detailed_trend_chart, create_candle_chart

st.set_page_config(page_title="종목 탐색 - Trend Analyzer", page_icon="🔍", layout="wide")

# CSS로 여백 조정 (병렬 배치 최적화)
st.markdown("""
<style>
    .block-container {padding-top: 1rem; padding-bottom: 0rem;}
    div[data-testid="stExpander"] div[role="button"] p {font-size: 1rem;}
</style>
""", unsafe_allow_html=True)

st.title("🔍 종목 스크리닝 & 심층 분석")

# 세션 상태 확인
if "universe_config" not in st.session_state:
    st.warning("⚠️ 설정이 초기화되지 않았습니다. 먼저 **1_설정** 페이지에서 파라미터를 설정해주세요.")
    st.stop()

# 상단 컨트롤 패널
with st.expander("⚙️ 스크리닝 설정", expanded=False):
    col1, col2, col3 = st.columns([1, 1, 2])
    with col1:
        target_date = st.date_input(
            "기준일",
            value=datetime.today(),
            help="해당 날짜 기준으로 데이터를 조회합니다."
        )
    with col2:
        st.write("") # 여백
        st.write("")
        run_btn = st.button("🚀 스크리닝 실행", type="primary", use_container_width=True)

# 실행 버튼 동작
if run_btn:
    # 진행률 표시
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    try:
        fetcher = get_fetcher()
        
        # 1. 유니버스 구성
        status_text.text("유니버스 구성 중...")
        progress_bar.progress(10)
        
        target_str = target_date.strftime("%Y%m%d")
        universe_builder = UniverseBuilder(st.session_state.universe_config)
        universe_df = universe_builder.build(target_str)
        
        if universe_df.empty:
            st.error("❌ 유니버스가 비어있습니다. 설정을 확인해주세요.")
            st.stop()
            
        tickers = universe_df["ticker"].tolist()
        market_caps = dict(zip(universe_df["ticker"], universe_df["market_cap"]))
        names = dict(zip(universe_df["ticker"], universe_df["name"]))
        
        st.info(f"📋 검색 대상: {len(tickers)}개 종목")
        
        # 2. 데이터 가져오기
        status_text.text("데이터 조회 중...")
        progress_bar.progress(30)
        
        lookback = st.session_state.scoring_config.lookback_days
        # 충분한 기간 확보 (휴일 고려 2배 + 10일)
        start_date = target_date - timedelta(days=lookback * 2 + 10)
        start_str = start_date.strftime("%Y%m%d")
        
        ohlcv_data = {}
        total = len(tickers)
        update_interval = max(1, total // 10)
        
        for i, ticker in enumerate(tickers):
            df = fetcher.get_ohlcv(ticker, start_str, target_str)
            if not df.empty and len(df) >= lookback // 2:
                ohlcv_data[ticker] = df.tail(lookback)
            
            if i % update_interval == 0:
                progress = 30 + int(40 * (i / total))
                progress_bar.progress(min(70, progress))
                status_text.text(f"데이터 조회 중... ({i+1}/{total})")
        
        # 3. 스코어 계산
        status_text.text("스코어 계산 및 순위 산출 중...")
        progress_bar.progress(80)
        
        scorer = CompositeScore(weights={
            "trend": st.session_state.scoring_config.trend_weight,
            "centerline_deviation": st.session_state.scoring_config.deviation_weight
        })
        
        ranked_df = scorer.rank_universe(ohlcv_data, top_n=None)
        
        if ranked_df.empty:
            st.warning("계산된 결과가 없습니다.")
            st.stop()
        
        # 세션에 결과 저장
        st.session_state["screening_result"] = ranked_df
        st.session_state["screening_names"] = names
        st.session_state["screening_caps"] = market_caps
        st.session_state["screening_date"] = target_str
        
        progress_bar.progress(100)
        status_text.empty() # 텍스트 지움
        
    except Exception as e:
        st.error(f"스크리닝 중 오류: {str(e)}")

# 메인 레이아웃: 좌우 분할
if "screening_result" in st.session_state:
    result_df = st.session_state["screening_result"]
    names = st.session_state["screening_names"]
    caps = st.session_state["screening_caps"]
    
    # 데이터 가공
    display_df = result_df.copy()
    display_df["name"] = display_df["ticker"].map(names)
    display_df["market_cap_100m"] = display_df["ticker"].map(caps) / 100_000_000
    
    # 컬럼 정리
    cols_order = ["rank", "ticker", "name", "market_cap_100m", "composite", "trend"]
    display_df = display_df[[c for c in cols_order if c in display_df.columns]]
    
    # --- 좌우 분할 ---
    col_list, col_detail = st.columns([4, 6], gap="medium")
    
    with col_list:
        st.subheader("📋 종목 목록")
        st.caption("항목을 클릭하면 우측에 상세 분석이 표시됩니다.")
        
        # on_select 이벤트 감지
        event = st.dataframe(
            display_df,
            column_config={
                "rank": st.column_config.NumberColumn("순위", format="%d", width="small"),
                "ticker": st.column_config.TextColumn("코드", width="small"),
                "name": st.column_config.TextColumn("종목명", width="medium"),
                "market_cap_100m": st.column_config.NumberColumn("시총(억)", format="%d"),
                "composite": st.column_config.ProgressColumn("점수", format="%.1f", min_value=0, max_value=100),
                "trend": st.column_config.NumberColumn("추세", format="%.1f"),
            },
            hide_index=True,
            use_container_width=True,
            height=800,
            on_select="rerun",
            selection_mode="single-row"
        )
    
    with col_detail:
        if len(event.selection.rows):
            # 선택된 종목 정보 가져오기
            selected_index = event.selection.rows[0]
            selected_row = display_df.iloc[selected_index]
            ticker = selected_row["ticker"]
            name = selected_row["name"]
            
            st.subheader(f"📈 {name} ({ticker}) 상세 분석")
            
            # 데이터 조회 (상세 분석용)
            fetcher = get_fetcher()
            end_date_str = st.session_state.get("screening_date", datetime.today().strftime("%Y%m%d"))
            end_dt = datetime.strptime(end_date_str, "%Y%m%d")
            start_dt = end_dt - timedelta(days=200) # 6개월 이상
            
            with st.spinner("데이터 로딩 중..."):
                df = fetcher.get_ohlcv(ticker, start_dt.strftime("%Y%m%d"), end_date_str)
            
            if not df.empty:
                # 주요 지표 계산
                last_close = df["close"].iloc[-1]
                prev_close = df["close"].iloc[-2] if len(df) > 1 else last_close
                change = last_close - prev_close
                pct_change = (change / prev_close) * 100
                
                # 3개월, 6개월 수익률
                ret_3m = 0.0
                ret_6m = 0.0
                if len(df) >= 60:
                    price_3m = df["close"].iloc[-60]
                    ret_3m = (last_close / price_3m - 1) * 100
                if len(df) >= 120:
                    price_6m = df["close"].iloc[-120]
                    ret_6m = (last_close / price_6m - 1) * 100
                
                # 메트릭 표시 (2줄로 구성)
                c1, c2, c3 = st.columns(3)
                c1.metric("현재가", f"{last_close:,.0f}원", f"{pct_change:+.2f}%")
                c2.metric("3개월 수익률", f"{ret_3m:+.2f}%")
                c3.metric("6개월 수익률", f"{ret_6m:+.2f}%")
                
                c4, c5, c6 = st.columns(3)
                c4.metric("시가총액", f"{caps.get(ticker, 0)/100000000:,.0f}억")
                c5.metric("종합 점수", f"{selected_row['composite']:.1f}점")
                c6.metric("추세 강도", f"{selected_row['trend']:.1f}%")

                st.divider()
                
                # 차트 표시
                lookback = st.session_state.scoring_config.lookback_days
                analysis_df = df.tail(lookback)
                
                trend_scorer = TrendScore()
                trend_details = trend_scorer.calculate_detailed(analysis_df)
                
                tab1, tab2 = st.tabs(["일봉 (Daily) & 추세선", "주봉 (Weekly)"])
                
                with tab1:
                    fig_daily = create_detailed_trend_chart(analysis_df, trend_details, title="일봉 추세 분석")
                    st.plotly_chart(fig_daily, use_container_width=True)
                    
                with tab2:
                    df_weekly = df.resample('W-MON').agg({
                        'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last'
                    }).dropna()
                    fig_weekly = create_candle_chart(df_weekly.tail(52), title="주봉 차트 (최근 1년)")
                    st.plotly_chart(fig_weekly, use_container_width=True)
                    
            else:
                st.error("데이터를 불러올 수 없습니다.")
        else:
            st.info("👈 왼쪽 목록에서 종목을 선택하면 상세 정보가 표시됩니다.")
            st.markdown("""
            ### 사용 가이드
            1. **스크리닝 실행**: 상단의 '스크리닝 실행' 버튼을 눌러 점수를 산출합니다.
            2. **종목 선택**: 왼쪽 표에서 관심 있는 종목을 클릭하세요.
            3. **상세 분석**: 우측 패널에서 차트, 추세선, 수익률 등을 확인하세요.
            """)
