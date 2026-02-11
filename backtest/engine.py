"""
백테스팅 엔진 메인 모듈
"""
import pandas as pd
import numpy as np
from datetime import datetime, date, timedelta
from typing import Dict, List, Optional, Tuple, Callable
from dateutil.relativedelta import relativedelta
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import BacktestConfig, ScoringConfig
from data.fetcher import get_fetcher
from scoring.composite import CompositeScore
from .position import Portfolio, Trade, TradeLog
from .rebalancer import Rebalancer
from .strategies.stop_loss import StopLossStrategy
from .strategies.pyramid import PyramidStrategy
from dataclasses import dataclass, field


@dataclass
class RebalanceRecord:
    """리밸런싱 시점의 기록"""
    date: date
    universe_size: int
    top_tickers: List[Dict]  # 상위 종목 상세 정보 리스트 (랭킹 기준)
    holdings: List[Dict]     # 리밸런싱 전 보유 종목 상세 (수익률 등)
    portfolio_value: float
    cash: float



class BacktestResult:
    """백테스트 결과"""
    
    def __init__(self):
        self.portfolio_values: pd.Series = None  # 일별 포트폴리오 가치
        self.benchmark_values: pd.Series = None  # 벤치마크 가치
        self.trade_log: TradeLog = None
        self.final_portfolio: Portfolio = None
        self.rebalance_dates: List[date] = []
        self.stop_loss_count: int = 0
        self.pyramid_count: int = 0
        self.rebalance_records: List[RebalanceRecord] = []  # 상세 기록


class BacktestEngine:
    """백테스팅 엔진"""
    
    def __init__(
        self,
        config: BacktestConfig,
        scoring_config: ScoringConfig = None,
        progress_callback: Callable[[str, float], None] = None
    ):
        """
        Args:
            config: 백테스트 설정
            scoring_config: 스코어링 설정
            progress_callback: 진행률 콜백 (message, progress_pct)
        """
        self.config = config
        self.scoring_config = scoring_config or ScoringConfig()
        self.progress_callback = progress_callback
        
        self.fetcher = get_fetcher()
        self.scorer = CompositeScore(weights={
            "trend": self.scoring_config.trend_weight,
            "centerline_deviation": self.scoring_config.deviation_weight
        })
        self.rebalancer = Rebalancer(
            commission_pct=config.commission_pct,
            slippage_pct=config.slippage_pct
        )
        
        # 전략 초기화
        self.stop_loss_strategy = StopLossStrategy(
            stop_loss_pct=config.stop_loss_pct,
            commission_pct=config.commission_pct,
            slippage_pct=config.slippage_pct
        ) if config.stop_loss_enabled else None
        
        self.pyramid_strategy = PyramidStrategy(
            max_concentration=config.pyramid_max_concentration,
            commission_pct=config.commission_pct,
            slippage_pct=config.slippage_pct
        ) if config.pyramid_enabled else None
    
    def _report_progress(self, message: str, progress: float):
        """진행률 보고"""
        if self.progress_callback:
            self.progress_callback(message, progress)
    
    def _get_rebalance_dates(
        self,
        start_date: date,
        end_date: date,
        months: int
    ) -> List[date]:
        """리밸런싱 날짜 목록 생성"""
        dates = []
        current = start_date
        
        while current <= end_date:
            dates.append(current)
            current = current + relativedelta(months=months)
        
        return dates
    
    def run(
        self,
        universe_tickers: List[str],
        ticker_names: Dict[str, str],
        start_date: str,
        end_date: str,
        benchmark_ticker: str = "069500"  # KODEX 200
    ) -> BacktestResult:
        """
        백테스트 실행
        
        Args:
            universe_tickers: 유니버스 종목 리스트
            ticker_names: 종목명 딕셔너리
            start_date: 시작일 (YYYYMMDD)
            end_date: 종료일 (YYYYMMDD)
            benchmark_ticker: 벤치마크 종목 코드
        
        Returns:
            BacktestResult 객체
        """
        result = BacktestResult()
        result.trade_log = TradeLog()
        
        # 날짜 변환
        start_dt = datetime.strptime(start_date, "%Y%m%d").date()
        end_dt = datetime.strptime(end_date, "%Y%m%d").date()
        
        # 스코어링을 위한 lookback 포함한 데이터 시작일
        lookback_start = start_dt - timedelta(days=self.scoring_config.lookback_days * 2)
        lookback_start_str = lookback_start.strftime("%Y%m%d")
        
        self._report_progress("데이터 로딩 중...", 0.0)
        
        # 가격 데이터 로드
        price_data = {}
        ohlcv_data = {}
        
        for i, ticker in enumerate(universe_tickers):
            df = self.fetcher.get_ohlcv(ticker, lookback_start_str, end_date)
            if not df.empty:
                ohlcv_data[ticker] = df
                price_data[ticker] = df["close"]
            
            self._report_progress(
                f"데이터 로딩 중... ({i+1}/{len(universe_tickers)})",
                (i + 1) / len(universe_tickers) * 0.3
            )
        
        if not price_data:
            return result
        
        # 가격 DataFrame 생성
        prices_df = pd.DataFrame(price_data)
        prices_df = prices_df.ffill()  # 결측값 전일 가격으로 채움
        
        # 벤치마크 데이터 로드
        benchmark_df = self.fetcher.get_ohlcv(benchmark_ticker, start_date, end_date)
        if not benchmark_df.empty:
            benchmark_prices = benchmark_df["close"]
            result.benchmark_values = benchmark_prices / benchmark_prices.iloc[0] * self.config.initial_capital
        
        # 백테스트 기간 필터링
        prices_df = prices_df[prices_df.index >= pd.Timestamp(start_dt)]
        prices_df = prices_df[prices_df.index <= pd.Timestamp(end_dt)]
        
        if prices_df.empty:
            return result
        
        # 리밸런싱 날짜 생성
        rebalance_dates = self._get_rebalance_dates(
            start_dt, end_dt, self.config.rebalance_months
        )
        result.rebalance_dates = rebalance_dates
        
        # 포트폴리오 초기화
        portfolio = Portfolio(cash=self.config.initial_capital)
        
        # 일별 포트폴리오 가치 기록
        portfolio_values = []
        
        self._report_progress("백테스트 실행 중...", 0.3)
        
        # 일별 루프
        trading_days = prices_df.index.tolist()
        
        for day_idx, current_ts in enumerate(trading_days):
            current_date = current_ts.date() if hasattr(current_ts, 'date') else current_ts
            current_prices = prices_df.loc[current_ts].to_dict()
            
            # 리밸런싱 날짜인지 확인
            is_rebalance_day = any(
                current_date >= rb_date and 
                (day_idx == 0 or trading_days[day_idx - 1].date() < rb_date)
                for rb_date in rebalance_dates
            )
            
            if is_rebalance_day:
                # 스코어 계산을 위한 데이터 준비
                current_ohlcv_data = {}
                for ticker in universe_tickers:
                    if ticker not in ohlcv_data:
                        continue
                    
                    # 현재 날짜까지의 lookback 데이터
                    ticker_ohlcv = ohlcv_data[ticker]
                    # loc 사용 시 날짜 인덱싱 주의 (timezone 등)
                    # 여기선 단순화를 위해 날짜 비교 사용
                    mask = ticker_ohlcv.index <= current_ts
                    sliced = ticker_ohlcv[mask].tail(self.scoring_config.lookback_days)
                    
                    if len(sliced) >= self.scoring_config.lookback_days // 2:
                        current_ohlcv_data[ticker] = sliced
                
                # 순위 산출 (Composite Score 내부에서 Rank 기반 점수화 수행)
                ranked_df = self.scorer.rank_universe(current_ohlcv_data, top_n=self.config.top_n_stocks)
                
                top_records = []
                
                if not ranked_df.empty:
                    # 상위 N개 종목 선정
                    sorted_tickers = ranked_df["ticker"].tolist()
                    
                    # 점수 딕셔너리 (리밸런서 전달용)
                    scores = dict(zip(ranked_df["ticker"], ranked_df["composite"]))
                    
                    # 리밸런싱 기록 저장 준비 (상위 30개)
                    top_n_record = 30
                    if "rank" in ranked_df.columns:
                        ranked_sorted = ranked_df.sort_values("rank")
                        record_df = ranked_sorted.head(top_n_record).copy()
                        record_df["name"] = record_df["ticker"].map(ticker_names)
                        top_records = record_df.to_dict("records")
                else:
                    sorted_tickers = []
                    scores = {}
                
                # 보유 종목 상세 기록 (리밸런싱 전 성과)
                holdings_records = []
                for ticker, pos in portfolio.positions.items():
                    current_price = current_prices.get(ticker, pos.avg_cost)
                    try:
                        name = ticker_names.get(ticker, pos.name)
                        # 수익금 및 수익률
                        market_value = pos.shares * current_price
                        cost_basis = pos.cost_basis
                        profit = market_value - cost_basis
                        return_pct = (current_price / pos.avg_cost - 1) * 100 if pos.avg_cost > 0 else 0
                        
                        holdings_records.append({
                            "ticker": ticker,
                            "name": name,
                            "shares": pos.shares,
                            "avg_cost": pos.avg_cost,
                            "current_price": current_price,
                            "return_pct": return_pct,
                            "profit": profit,
                            "market_value": market_value
                        })
                    except Exception:
                        continue
                
                rebalance_record = RebalanceRecord(
                    date=current_date,
                    universe_size=len(ranked_df),
                    top_tickers=top_records,
                    holdings=holdings_records,
                    portfolio_value=portfolio.total_value(current_prices),
                    cash=portfolio.cash
                )
                result.rebalance_records.append(rebalance_record)
                
                # 리밸런싱 실행
                portfolio = self.rebalancer.rebalance(
                    portfolio=portfolio,
                    target_tickers=sorted_tickers,
                    ticker_names=ticker_names,
                    prices=current_prices,
                    current_date=current_date,
                    trade_log=result.trade_log,
                    scores=scores,
                    equal_weight=True
                )
            
            # 손절 전략 실행
            if self.stop_loss_strategy:
                portfolio, stopped = self.stop_loss_strategy.check_and_execute(
                    portfolio=portfolio,
                    prices=current_prices,
                    current_date=current_date,
                    trade_log=result.trade_log,
                    ticker_names=ticker_names
                )
                result.stop_loss_count += len(stopped)
                
                # 피라미딩 전략 실행 (손절 후)
                if self.pyramid_strategy and stopped:
                    portfolio, pyramided = self.pyramid_strategy.check_and_execute(
                        portfolio=portfolio,
                        prices=current_prices,
                        current_date=current_date,
                        trade_log=result.trade_log,
                        ticker_names=ticker_names
                    )
                    result.pyramid_count += len(pyramided)
            
            # 포트폴리오 가치 기록
            portfolio_value = portfolio.total_value(current_prices)
            portfolio_values.append({
                "date": current_ts,
                "value": portfolio_value
            })
            
            self._report_progress(
                f"백테스트 실행 중... ({day_idx + 1}/{len(trading_days)})",
                0.3 + (day_idx + 1) / len(trading_days) * 0.7
            )
        
        # 결과 정리
        pv_df = pd.DataFrame(portfolio_values)
        pv_df = pv_df.set_index("date")
        result.portfolio_values = pv_df["value"]
        result.final_portfolio = portfolio
        
        self._report_progress("백테스트 완료!", 1.0)
        
        return result
