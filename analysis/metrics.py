"""
성과 지표 계산 모듈
"""
import pandas as pd
import numpy as np
from typing import Dict, Optional
from dataclasses import dataclass


@dataclass
class PerformanceMetrics:
    """성과 지표"""
    total_return: float  # 총 수익률 (%)
    cagr: float  # 연환산 수익률 (%)
    volatility: float  # 연환산 변동성 (%)
    sharpe_ratio: float  # 샤프비율
    sortino_ratio: float  # 소르티노 비율
    mdd: float  # 최대 낙폭 (%)
    mdd_duration: int  # MDD 기간 (일)
    win_rate: float  # 승률 (월 기준, %)
    profit_factor: float  # 이익/손실 비율
    calmar_ratio: float  # 칼마비율 (CAGR/MDD)


class MetricsCalculator:
    """성과 지표 계산기"""
    
    def __init__(self, risk_free_rate: float = 0.03):
        """
        Args:
            risk_free_rate: 무위험 수익률 (연율)
        """
        self.risk_free_rate = risk_free_rate
    
    def calculate(
        self, 
        portfolio_values: pd.Series,
        benchmark_values: pd.Series = None
    ) -> PerformanceMetrics:
        """
        성과 지표 계산
        
        Args:
            portfolio_values: 일별 포트폴리오 가치 Series
            benchmark_values: 벤치마크 가치 Series (선택)
        
        Returns:
            PerformanceMetrics 객체
        """
        if portfolio_values.empty or len(portfolio_values) < 2:
            return self._empty_metrics()
        
        # 일별 수익률
        daily_returns = portfolio_values.pct_change().dropna()
        
        # 기간 (연)
        days = (portfolio_values.index[-1] - portfolio_values.index[0]).days
        years = days / 365 if days > 0 else 1
        
        # 총 수익률
        total_return = (portfolio_values.iloc[-1] / portfolio_values.iloc[0] - 1) * 100
        
        # CAGR
        if years > 0:
            cagr = ((portfolio_values.iloc[-1] / portfolio_values.iloc[0]) ** (1 / years) - 1) * 100
        else:
            cagr = total_return
        
        # 연환산 변동성
        volatility = daily_returns.std() * np.sqrt(252) * 100
        
        # 샤프비율
        excess_return = cagr / 100 - self.risk_free_rate
        sharpe_ratio = excess_return / (volatility / 100) if volatility > 0 else 0
        
        # 소르티노 비율 (하방 변동성만 고려)
        downside_returns = daily_returns[daily_returns < 0]
        downside_vol = downside_returns.std() * np.sqrt(252)
        sortino_ratio = excess_return / downside_vol if downside_vol > 0 else 0
        
        # MDD 계산
        mdd, mdd_duration = self._calculate_mdd(portfolio_values)
        
        # 월별 승률
        monthly_returns = portfolio_values.resample("ME").last().pct_change().dropna()
        win_rate = (monthly_returns > 0).sum() / len(monthly_returns) * 100 if len(monthly_returns) > 0 else 0
        
        # 이익/손실 비율
        profit_factor = self._calculate_profit_factor(monthly_returns)
        
        # 칼마비율
        calmar_ratio = cagr / abs(mdd) if mdd != 0 else 0
        
        return PerformanceMetrics(
            total_return=round(total_return, 2),
            cagr=round(cagr, 2),
            volatility=round(volatility, 2),
            sharpe_ratio=round(sharpe_ratio, 2),
            sortino_ratio=round(sortino_ratio, 2),
            mdd=round(mdd, 2),
            mdd_duration=mdd_duration,
            win_rate=round(win_rate, 2),
            profit_factor=round(profit_factor, 2),
            calmar_ratio=round(calmar_ratio, 2)
        )
    
    def _calculate_mdd(self, values: pd.Series) -> tuple:
        """MDD 및 MDD 기간 계산"""
        cummax = values.cummax()
        drawdown = (values - cummax) / cummax * 100
        mdd = drawdown.min()
        
        # MDD 기간 계산
        mdd_duration = 0
        if mdd < 0:
            # 최저점 찾기
            mdd_idx = drawdown.idxmin()
            # 그 이전 최고점 찾기
            peak_idx = cummax[:mdd_idx].idxmax()
            mdd_duration = (mdd_idx - peak_idx).days
        
        return mdd, mdd_duration
    
    def _calculate_profit_factor(self, returns: pd.Series) -> float:
        """이익/손실 비율 계산"""
        gains = returns[returns > 0].sum()
        losses = abs(returns[returns < 0].sum())
        return gains / losses if losses > 0 else float('inf') if gains > 0 else 0
    
    def _empty_metrics(self) -> PerformanceMetrics:
        """빈 지표 반환"""
        return PerformanceMetrics(
            total_return=0, cagr=0, volatility=0, sharpe_ratio=0,
            sortino_ratio=0, mdd=0, mdd_duration=0, win_rate=0,
            profit_factor=0, calmar_ratio=0
        )
    
    def compare_with_benchmark(
        self,
        portfolio_values: pd.Series,
        benchmark_values: pd.Series
    ) -> Dict:
        """벤치마크와 비교"""
        pf_metrics = self.calculate(portfolio_values)
        bm_metrics = self.calculate(benchmark_values)
        
        return {
            "portfolio": pf_metrics,
            "benchmark": bm_metrics,
            "alpha": pf_metrics.cagr - bm_metrics.cagr,
            "information_ratio": self._calculate_ir(portfolio_values, benchmark_values)
        }
    
    def _calculate_ir(
        self, 
        portfolio_values: pd.Series,
        benchmark_values: pd.Series
    ) -> float:
        """정보비율 계산"""
        pf_returns = portfolio_values.pct_change().dropna()
        bm_returns = benchmark_values.pct_change().dropna()
        
        # 인덱스 맞추기
        common_idx = pf_returns.index.intersection(bm_returns.index)
        pf_returns = pf_returns[common_idx]
        bm_returns = bm_returns[common_idx]
        
        excess_returns = pf_returns - bm_returns
        tracking_error = excess_returns.std() * np.sqrt(252)
        
        if tracking_error == 0:
            return 0
        
        return (excess_returns.mean() * 252) / tracking_error
    
    def get_monthly_returns(self, portfolio_values: pd.Series) -> pd.DataFrame:
        """월별 수익률 테이블 생성"""
        if portfolio_values.empty:
            return pd.DataFrame()

        # 월말 기준 리샘플링 및 수익률 계산
        try:
            # pandas 버전에 따라 'ME' 또는 'M' 사용
            monthly = portfolio_values.resample("ME").last().pct_change() * 100
        except ValueError:
            monthly = portfolio_values.resample("M").last().pct_change() * 100
        
        # 첫 달이 NaN일 수 있으므로 0으로 채우거나 제거하지 않고 계산
        # 다만 데이터프레임 변환 시 NaN은 보기 좋지 않으므로 처리
        
        df = pd.DataFrame({
            "year": monthly.index.year,
            "month": monthly.index.month,
            "return": monthly.values
        })
        
        # NaN 값(첫 달 등)은 0으로 처리하거나 제외
        # 여기서는 첫 달 수익률을 계산하기 위해 별도 로직이 필요할 수 있으나,
        # pct_change() 특성상 첫 데이터는 NaN임. 
        # 첫 달 수익률도 보려면 시작 자본금 대비로 구해야 하나 복잡해지므로 NaN은 제외 혹은 0 처리
        df = df.dropna()
        
        if df.empty:
            return pd.DataFrame()
        
        # 피벗 테이블 생성
        pivot = df.pivot(index="year", columns="month", values="return")
        
        # 컬럼명 변경 (숫자 월 -> 영문 약어)
        month_names = {
            1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
            7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec"
        }
        pivot.rename(columns=month_names, inplace=True)
        
        # 연간 수익률 계산 (안전한 로직)
        yearly_returns = {}
        for year in pivot.index:
            try:
                # 해당 연도 데이터
                year_mask = portfolio_values.index.year == year
                year_data = portfolio_values[year_mask]
                
                if year_data.empty:
                    yearly_returns[year] = 0.0
                    continue
                
                # 연말 값
                end_val = year_data.iloc[-1]
                
                # 연초 값 (전년도 말일 or 데이터 시작일)
                prev_mask = portfolio_values.index.year < year
                prev_data = portfolio_values[prev_mask]
                
                if not prev_data.empty:
                    start_val = prev_data.iloc[-1]
                else:
                    start_val = year_data.iloc[0]
                
                if start_val != 0:
                    ret = (end_val / start_val - 1) * 100
                else:
                    ret = 0.0
                    
                yearly_returns[year] = ret
            except Exception:
                yearly_returns[year] = 0.0
        
        # 연간 수익률 컬럼 추가
        pivot["Year"] = pivot.index.map(yearly_returns)
        
        return pivot
