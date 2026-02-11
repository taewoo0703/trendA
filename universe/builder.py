"""
유니버스 구성 모듈 - 백테스트 대상 종목풀 설정
"""
import pandas as pd
from datetime import datetime
from typing import List, Optional
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from data.fetcher import get_fetcher
from config.settings import UniverseConfig


class UniverseBuilder:
    """유니버스 구성 클래스"""
    
    def __init__(self, config: UniverseConfig = None):
        self.config = config or UniverseConfig()
        self.fetcher = get_fetcher()
    
    def build(self, date: str = None) -> pd.DataFrame:
        """
        유니버스 구성
        
        Args:
            date: 기준일 (YYYYMMDD). None이면 오늘
        
        Returns:
            유니버스 DataFrame (columns: ticker, name, market, market_cap)
        """
        if date is None:
            date = datetime.now().strftime("%Y%m%d")
        
        # 사용자 정의 종목이 있으면 우선 사용
        if self.config.custom_tickers:
            return self._build_custom_universe(self.config.custom_tickers)
        
        # 시장별 유니버스 구성
        universe_df = pd.DataFrame()
        
        if self.config.market in ["KOSPI", "KOSDAQ", "ALL"]:
            stock_universe = self._build_stock_universe(date)
            universe_df = pd.concat([universe_df, stock_universe])
        
        if self.config.market in ["ETF", "ALL"]:
            etf_universe = self._build_etf_universe(date)
            universe_df = pd.concat([universe_df, etf_universe])
        
        return universe_df.reset_index(drop=True)
    
    def _build_custom_universe(self, tickers: List[str]) -> pd.DataFrame:
        """사용자 정의 종목으로 유니버스 구성"""
        data = []
        for ticker in tickers:
            name = self.fetcher.get_ticker_name(ticker)
            data.append({
                "ticker": ticker,
                "name": name,
                "market": "CUSTOM",
                "market_cap": 0
            })
        return pd.DataFrame(data)
    
    def _build_stock_universe(self, date: str) -> pd.DataFrame:
        """주식 유니버스 구성 (시가총액/거래대금 필터, ETF 제외)"""
        market = "ALL" if self.config.market == "ALL" else self.config.market
        
        # 1. 시가총액 데이터 조회 및 상위 N개 선정
        market_cap_df = self.fetcher.get_market_cap(date, market)
        
        if market_cap_df.empty:
            return pd.DataFrame()
            
        # ETF 제외 로직 추가
        # pykrx의 get_market_cap 결과에는 ETF가 포함될 수 있음 (특히 ALL일 때)
        # 따라서 ETF 리스트를 가져와서 제외해야 함
        etf_tickers = set(self.fetcher.get_ticker_list(market="ETF", date=date))
        
        # 주식만 필터링
        stock_tickers = [t for t in market_cap_df.index if t not in etf_tickers]
        market_cap_df = market_cap_df.loc[stock_tickers]
        
        # 시가총액 상위
        market_cap_df = market_cap_df.sort_values("시가총액", ascending=False)
        top_cap_tickers = set(market_cap_df.head(self.config.top_n).index)
        
        final_tickers = top_cap_tickers
        
        # 2. 거래대금 상위 N개 필터 (설정된 경우)
        if self.config.top_n_volume > 0:
            # 최근 20일 평균 거래대금 조회
            avg_volume_data = self.fetcher.get_average_trading_value(date, days=20, market=market)
            
            if not avg_volume_data.empty:
                avg_volume_data = avg_volume_data.sort_values(ascending=False)
                top_vol_tickers = set(avg_volume_data.head(self.config.top_n_volume).index)
                
                # 교집합 (시가총액 상위 AND 거래대금 상위)
                final_tickers = final_tickers.intersection(top_vol_tickers)
        
        # 결과 DataFrame 구성
        result = []
        for ticker in final_tickers:
            if ticker not in market_cap_df.index:
                continue
                
            name = self.fetcher.get_ticker_name(ticker)
            result.append({
                "ticker": ticker,
                "name": name,
                "market": market_cap_df.loc[ticker, "market"],
                "market_cap": market_cap_df.loc[ticker, "시가총액"]
            })
        
        return pd.DataFrame(result)
    
    def _build_etf_universe(self, date: str) -> pd.DataFrame:
        """ETF 유니버스 구성"""
        etf_info = self.fetcher.get_etf_info(date)
        
        if etf_info.empty:
            return pd.DataFrame()
        
        # ETF 유형 필터링
        if self.config.etf_types:
            mask = pd.Series([False] * len(etf_info))
            
            for etf_type in self.config.etf_types:
                if etf_type == "LEVERAGE":
                    mask |= etf_info["is_leverage"]
                elif etf_type == "INVERSE":
                    mask |= etf_info["is_inverse"]
                elif etf_type == "BOND":
                    mask |= etf_info["is_bond"]
                elif etf_type == "COMMODITY":
                    mask |= etf_info["is_commodity"]
                elif etf_type == "STOCK":
                    # 레버리지/인버스/채권/원자재가 아닌 것
                    mask |= ~(
                        etf_info["is_leverage"] | 
                        etf_info["is_inverse"] | 
                        etf_info["is_bond"] | 
                        etf_info["is_commodity"]
                    )
            
            etf_info = etf_info[mask]
        else:
            # 기본: 레버리지/인버스 제외
            etf_info = etf_info[
                ~etf_info["is_leverage"] & ~etf_info["is_inverse"]
            ]
        
        # 결과 구성
        result = []
        for _, row in etf_info.iterrows():
            result.append({
                "ticker": row["ticker"],
                "name": row["name"],
                "market": "ETF",
                "market_cap": 0  # ETF는 시가총액 대신 순자산 사용 가능
            })
        
        return pd.DataFrame(result)


def get_universe_options() -> dict:
    """유니버스 옵션 목록 반환"""
    return {
        "market": ["ALL", "KOSPI", "KOSDAQ", "ETF"],
        "top_n": [50, 100, 200, 300, 500],
        "etf_types": ["STOCK", "LEVERAGE", "INVERSE", "BOND", "COMMODITY"]
    }
