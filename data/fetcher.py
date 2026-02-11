"""
데이터 수집 모듈 - pykrx를 사용하여 한국 주식/ETF 데이터 수집
"""
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from pathlib import Path
import pickle
import hashlib

from pykrx import stock


class DataFetcher:
    """pykrx를 사용한 데이터 수집 클래스"""
    
    def __init__(self, cache_dir: str = None):
        """
        Args:
            cache_dir: 캐시 디렉토리 경로. None이면 data/cache 사용
        """
        if cache_dir is None:
            self.cache_dir = Path(__file__).parent / "cache"
        else:
            self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
    
    def _get_cache_key(self, *args) -> str:
        """캐시 키 생성"""
        key_string = "_".join(str(arg) for arg in args)
        return hashlib.md5(key_string.encode()).hexdigest()
    
    def _load_cache(self, cache_key: str) -> Optional[pd.DataFrame]:
        """캐시에서 데이터 로드"""
        cache_path = self.cache_dir / f"{cache_key}.pkl"
        if cache_path.exists():
            try:
                with open(cache_path, "rb") as f:
                    data, timestamp = pickle.load(f)
                # 1일 이내 캐시만 사용
                if datetime.now() - timestamp < timedelta(days=1):
                    return data
            except Exception:
                pass
        return None
    
    def _save_cache(self, cache_key: str, data: pd.DataFrame) -> None:
        """데이터를 캐시에 저장"""
        cache_path = self.cache_dir / f"{cache_key}.pkl"
        try:
            with open(cache_path, "wb") as f:
                pickle.dump((data, datetime.now()), f)
        except Exception:
            pass
    
    def get_ticker_list(self, market: str = "ALL", date: str = None) -> List[str]:
        """
        종목 코드 리스트 조회
        
        Args:
            market: KOSPI, KOSDAQ, ETF, ALL 중 하나
            date: 조회 기준일 (YYYYMMDD 형식). None이면 오늘
        
        Returns:
            종목 코드 리스트
        """
        if date is None:
            date = datetime.now().strftime("%Y%m%d")
        
        cache_key = self._get_cache_key("tickers", market, date)
        cached = self._load_cache(cache_key)
        if cached is not None:
            return cached.tolist() if hasattr(cached, 'tolist') else cached
        
        tickers = []
        
        if market in ["KOSPI", "ALL"]:
            tickers.extend(stock.get_market_ticker_list(date, market="KOSPI"))
        
        if market in ["KOSDAQ", "ALL"]:
            tickers.extend(stock.get_market_ticker_list(date, market="KOSDAQ"))
        
        if market in ["ETF", "ALL"]:
            tickers.extend(stock.get_etf_ticker_list(date))
        
        self._save_cache(cache_key, pd.Series(tickers))
        return tickers
    
    def get_ticker_name(self, ticker: str) -> str:
        """종목명 조회"""
        try:
            return stock.get_market_ticker_name(ticker)
        except Exception:
            try:
                return stock.get_etf_ticker_name(ticker)
            except Exception:
                return ticker
    
    def get_ohlcv(
        self, 
        ticker: str, 
        start_date: str, 
        end_date: str,
        use_cache: bool = True
    ) -> pd.DataFrame:
        """
        OHLCV 데이터 조회
        
        Args:
            ticker: 종목 코드
            start_date: 시작일 (YYYYMMDD)
            end_date: 종료일 (YYYYMMDD)
            use_cache: 캐시 사용 여부
        
        Returns:
            OHLCV DataFrame (columns: 시가, 고가, 저가, 종가, 거래량)
        """
        if use_cache:
            cache_key = self._get_cache_key("ohlcv", ticker, start_date, end_date)
            cached = self._load_cache(cache_key)
            if cached is not None:
                return cached
        
        try:
            # 일반 주식
            df = stock.get_market_ohlcv(start_date, end_date, ticker)
        except Exception:
            try:
                # ETF
                df = stock.get_etf_ohlcv_by_date(start_date, end_date, ticker)
            except Exception:
                return pd.DataFrame()
        
        if df.empty:
            return df
        
        # 컬럼명 통일
        df = df.rename(columns={
            "시가": "open",
            "고가": "high", 
            "저가": "low",
            "종가": "close",
            "거래량": "volume"
        })
        
        # 필요한 컬럼만 선택
        cols = ["open", "high", "low", "close", "volume"]
        df = df[[c for c in cols if c in df.columns]]
        
        if use_cache:
            self._save_cache(cache_key, df)
        
        return df
    
    def get_market_cap_and_volume(self, date: str = None, market: str = "ALL") -> pd.DataFrame:
        """
        시가총액 및 거래대금 데이터 조회
        
        Args:
            date: 기준일 (YYYYMMDD)
            market: KOSPI, KOSDAQ, ALL
        
        Returns:
            DataFrame (columns: 시가총액, 거래대금, market)
        """
        if date is None:
            date = datetime.now().strftime("%Y%m%d")
        
        cache_key = self._get_cache_key("marketcap_volume", date, market)
        cached = self._load_cache(cache_key)
        if cached is not None:
            return cached
        
        dfs = []
        
        if market in ["KOSPI", "ALL"]:
            try:
                df = stock.get_market_cap_by_ticker(date, market="KOSPI")
                df["market"] = "KOSPI"
                dfs.append(df)
            except Exception:
                pass
        
        if market in ["KOSDAQ", "ALL"]:
            try:
                df = stock.get_market_cap_by_ticker(date, market="KOSDAQ")
                df["market"] = "KOSDAQ"
                dfs.append(df)
            except Exception:
                pass
        
        if not dfs:
            return pd.DataFrame()
        
        result = pd.concat(dfs)
        self._save_cache(cache_key, result)
        
        return result
    
    def get_market_cap(self, date: str = None, market: str = "ALL") -> pd.DataFrame:
        """
        시가총액 데이터 조회
        
        Args:
            date: 기준일 (YYYYMMDD)
            market: KOSPI, KOSDAQ, ALL
        
        Returns:
            시가총액 DataFrame (index: 종목코드)
        """
        if date is None:
            date = datetime.now().strftime("%Y%m%d")
        
        cache_key = self._get_cache_key("marketcap", date, market)
        cached = self._load_cache(cache_key)
        if cached is not None:
            return cached
        
        dfs = []
        
        if market in ["KOSPI", "ALL"]:
            df = stock.get_market_cap(date, market="KOSPI")
            df["market"] = "KOSPI"
            dfs.append(df)
        
        if market in ["KOSDAQ", "ALL"]:
            df = stock.get_market_cap(date, market="KOSDAQ")
            df["market"] = "KOSDAQ"
            dfs.append(df)
        
        if not dfs:
            return pd.DataFrame()
        
        result = pd.concat(dfs)
        self._save_cache(cache_key, result)
        
        return result
    
    def get_etf_info(self, date: str = None) -> pd.DataFrame:
        """
        ETF 정보 조회 (기초지수, 유형 등)
        
        Args:
            date: 기준일 (YYYYMMDD)
        
        Returns:
            ETF 정보 DataFrame
        """
        if date is None:
            date = datetime.now().strftime("%Y%m%d")
            
        # 캐싱 적용 (ETF 전체 리스트 순회는 느림)
        # 로직 변경으로 인해 캐시 키 버전 업 (v3)
        cache_key = self._get_cache_key("etf_info_v3", date)
        cached = self._load_cache(cache_key)
        if cached is not None:
            return cached
        
        tickers = self.get_ticker_list(market="ETF", date=date)
        
        info_list = []
        
        # 제외 키워드 정의
        bond_keywords = ["채권", "국채", "국고채", "회사채", "단기채", "액티브", 
                         "KOFR", "CD", "미국채", "종합채", "하이일드", "전단채", 
                         "머니마켓", "은행채", "K-Bond", "K-BOND", "KRW", "USD", "달러",
                         "국고", "통안채", "투자등급", "AAA", "AA-"]
                         
        # '액티브'는 주식형도 있으나 채권형과 결합된 경우를 주의해야 함. 
        # 일단 안전하게 보수적으로 잡거나, '채권' 등과 함께 쓰인 경우를 잡음.
        # 하지만 사용자가 '회사채 액티브'라고 했으므로 위 키워드에 포함됨.
        # 단 '액티브' 단독으로 채권으로 분류하면 '주식형 액티브'도 날아가므로 
        # Bond 키워드에서 '액티브'는 신중해야 함. -> 여기선 제외하고 아래 로직에서 처리
        
        # 순수 채권/금리형 키워드, 커버드콜(상방제한)도 여기서 처리
        strict_bond_keywords = ["채권", "국채", "국고채", "회사채", "단기채", 
                                "KOFR", "CD", "미국채", "종합채", "하이일드", "전단채", 
                                "머니마켓", "은행채", "통안채", "금리", "SOFR",
                                "금융채", "특수채", "커버드콜", "리츠", "인프라"]
        
        commodity_keywords = ["금현물", "원유", "구리", "원자재", "농산물", "콩", "옥수수", "은선물"]
        currency_keywords = ["달러", "엔선물", "유로", "위안", "환율", "USD", "JPY"]
        
        for ticker in tickers:
            try:
                name = stock.get_etf_ticker_name(ticker)
                
                # 키워드 검사
                is_leverage = "레버" in name or "2X" in name
                is_inverse = "인버스" in name or "곱버스" in name or "-1X" in name
                
                # 채권/금리 판단
                is_bond = any(k in name for k in strict_bond_keywords)
                # '액티브'가 있으면서 '주식'이라는 단어가 없으면 채권일 가능성 높지만 애매함.
                # 사용자 불만 사항인 '회사채 액티브', '머니마켓' 등은 위 strict_bond_keywords로 커버됨.
                # 추가로 'TDF', 'TRF', 'OCIO' 등 혼합형도 주식형 ETF 전략에서 제외하는 게 깔끔할 수 있음.
                if "액티브" in name and any(k in name for k in ["채권", "국채", "금리", "은행", "회사"]):
                     is_bond = True
                
                is_commodity = any(k in name for k in commodity_keywords)
                is_currency = any(k in name for k in currency_keywords)
                
                # 리츠/인프라 등도 주식형 전략(추세추종)에는 부적합할 수 있으므로 기타로 분류하거나 제외 고려
                # 여기서는 Commodity에 포함시키거나 별도 처리
                if "리츠" in name or "인프라" in name:
                    # 리츠는 주식으로 볼 수도 있지만, 성격이 다름. 일단 상품 처리
                    is_commodity = True
                
                info_list.append({
                    "ticker": ticker,
                    "name": name,
                    "is_leverage": is_leverage,
                    "is_inverse": is_inverse,
                    "is_bond": is_bond or is_currency, # 통화도 채권/현금성으로 분류하여 제외 유도
                    "is_commodity": is_commodity,
                })
            except Exception:
                continue
        
        df = pd.DataFrame(info_list)
        self._save_cache(cache_key, df)
        
        return df
    
    def get_multiple_ohlcv(
        self,
        tickers: List[str],
        start_date: str,
        end_date: str,
        price_col: str = "close",
        progress_callback=None
    ) -> pd.DataFrame:
        """
        여러 종목의 OHLCV 데이터를 한 번에 조회
        
        Args:
            tickers: 종목 코드 리스트
            start_date: 시작일
            end_date: 종료일
            price_col: 반환할 가격 컬럼 (open, high, low, close)
            progress_callback: 진행률 콜백 함수 (current, total)
        
        Returns:
            가격 DataFrame (index: 날짜, columns: 종목코드)
        """
        price_dict = {}
        total = len(tickers)
        
        for i, ticker in enumerate(tickers):
            df = self.get_ohlcv(ticker, start_date, end_date)
            if not df.empty and price_col in df.columns:
                price_dict[ticker] = df[price_col]
            
            if progress_callback:
                progress_callback(i + 1, total)
        
        if not price_dict:
            return pd.DataFrame()
        
        return pd.DataFrame(price_dict)
    
    def get_average_trading_value(self, target_date: str, days: int = 20, market: str = "ALL") -> pd.Series:
        """
        최근 N일 평균 거래대금 조회 (전 종목)
        
        Args:
            target_date: 기준일 (YYYYMMDD)
            days: 기간 (일)
            market: KOSPI, KOSDAQ, ALL
        
        Returns:
            Series (index: ticker, value: 평균거래대금)
        """
        # 기준일로부터 과거 날짜 계산 (영업일 기준 근사치로 days * 1.5일 전부터 조회 후 필터링)
        end_dt = datetime.strptime(target_date, "%Y%m%d")
        start_dt = end_dt - timedelta(days=int(days * 1.6)) # 여유있게
        
        start_str = start_dt.strftime("%Y%m%d")
        
        # 영업일 가져오기 (KOSPI 기준)
        business_days = stock.get_market_ohlcv(start_str, target_date, "005930").index
        if len(business_days) > days:
            business_days = business_days[-days:]
        
        total_value = None
        count = 0
        
        # 캐싱을 위해 날짜 리스트를 키로 사용
        date_list_key = f"{business_days[0].strftime('%Y%m%d')}_{business_days[-1].strftime('%Y%m%d')}_{market}"
        cache_key = self._get_cache_key("avg_trading_val", date_list_key)
        cached = self._load_cache(cache_key)
        if cached is not None:
            return cached
            
        for dt in business_days:
            dt_str = dt.strftime("%Y%m%d")
            
            try:
                # 해당 일자 전 종목 시세 조회 (빠름)
                df_kospi = stock.get_market_ohlcv(dt_str, market="KOSPI") if market in ["KOSPI", "ALL"] else pd.DataFrame()
                df_kosdaq = stock.get_market_ohlcv(dt_str, market="KOSDAQ") if market in ["KOSDAQ", "ALL"] else pd.DataFrame()
                
                daily_values = pd.Series(dtype=float)
                
                if not df_kospi.empty and "거래대금" in df_kospi.columns:
                    daily_values = pd.concat([daily_values, df_kospi["거래대금"]])
                
                if not df_kosdaq.empty and "거래대금" in df_kosdaq.columns:
                    daily_values = pd.concat([daily_values, df_kosdaq["거래대금"]])
                
                # 인덱스 중복 제거 (혹시 모를 상황 대비)
                daily_values = daily_values[~daily_values.index.duplicated(keep='first')]
                
                if total_value is None:
                    total_value = daily_values.fillna(0)
                else:
                    total_value = total_value.add(daily_values, fill_value=0)
                
                count += 1
                
            except Exception:
                continue
        
        if count == 0 or total_value is None:
            return pd.Series()
            
        result = total_value / count
        self._save_cache(cache_key, result)
        
        return result



# 싱글톤 인스턴스
_fetcher_instance = None


def get_fetcher() -> DataFetcher:
    """DataFetcher 싱글톤 인스턴스 반환"""
    global _fetcher_instance
    if _fetcher_instance is None:
        _fetcher_instance = DataFetcher()
    return _fetcher_instance
