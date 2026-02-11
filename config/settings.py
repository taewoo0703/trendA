"""
설정값 정의
"""
from dataclasses import dataclass, field
from typing import List, Optional
from datetime import date


@dataclass
class UniverseConfig:
    """유니버스 설정"""
    market: str = "ALL"  # KOSPI, KOSDAQ, ETF, ALL
    top_n: int = 200  # 시가총액 상위 N개
    top_n_volume: int = 0  # 거래대금 상위 N개 (0이면 미사용)
    etf_types: List[str] = field(default_factory=list)  # ETF 유형 필터
    custom_tickers: List[str] = field(default_factory=list)  # 사용자 정의 종목


@dataclass
class ScoringConfig:
    """스코어링 설정"""
    lookback_days: int = 130  # 추세 계산 기간 (영업일)
    trend_weight: float = 1.0  # 추세점수 가중치
    deviation_weight: float = 0.0  # 중심선 괴리 가중치


@dataclass
class BacktestConfig:
    """백테스트 설정"""
    start_date: date = None
    end_date: date = None
    initial_capital: float = 100_000_000  # 1억원
    top_n_stocks: int = 10  # 상위 N개 종목 선택
    rebalance_months: int = 1  # 리밸런싱 주기 (개월)
    
    # 손절 설정
    stop_loss_enabled: bool = False
    stop_loss_pct: float = 10.0  # n% 손절
    
    # 피라미딩 설정
    pyramid_enabled: bool = False
    pyramid_max_concentration: float = 30.0  # 최대 집중 비율 (%)
    
    # 기타
    commission_pct: float = 0.015  # 거래 수수료 (%)
    slippage_pct: float = 0.05  # 슬리피지 (%)


@dataclass
class AppConfig:
    """전체 앱 설정"""
    universe: UniverseConfig = field(default_factory=UniverseConfig)
    scoring: ScoringConfig = field(default_factory=ScoringConfig)
    backtest: BacktestConfig = field(default_factory=BacktestConfig)
