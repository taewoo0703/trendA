"""
추세점수 계산 모듈 - 참고.txt 알고리즘 기반
"""
import pandas as pd
import numpy as np
from typing import Tuple

from .base import BaseScore


class TrendScore(BaseScore):
    """
    상승추세강도 점수
    
    사용자 정의 공식:
    1. 평균매매가(avg_price) 계산
    2. 첫 날 기준 정규화 (Start=10000)
    3. 에너지 비율 계산: (시-종 에너지 + 고-저 에너지) / 2
    4. 0 ~ 1 사이 값 (100 곱해서 반환)
    """
    
    name = "trend"
    description = "상승추세강도 점수"
    is_lower_better = False
    
    def _calc_avg_price(self, row: pd.Series) -> float:
        """평균매매가 계산"""
        o, h, l, c = row["open"], row["high"], row["low"], row["close"]
        mid = (o + c) / 2
        lower = (min(o, c) + l) / 2
        upper = (h + max(o, c)) / 2
        return (mid + lower * 2 + upper * 2) / 5
    
    def calculate(self, ohlcv: pd.DataFrame) -> float:
        if len(ohlcv) < 2:
            return 0.0
        
        # 1. 평균매매가 계산
        avg_prices = ohlcv.apply(self._calc_avg_price, axis=1)
        
        # 2. 정규화 (시작일 = 10000)
        start_price = avg_prices.iloc[0]
        if start_price == 0:
            return 0.0
            
        avg_prices_norm = avg_prices / start_price * 10000
        
        # 기본 변수
        n_data = len(ohlcv)
        x_axis_length = n_data - 1
        
        if x_axis_length == 0:
            return 0.0
            
        # 기간 중 최고/최저 (정규화 값 기준)
        total_high_norm = avg_prices_norm.max()
        total_low_norm = avg_prices_norm.min()
        
        # 인덱스 (0 ~ N-1)
        # argmax()는 위치 정수 인덱스를 반환
        total_high_idx = np.argmax(avg_prices_norm.values)
        total_low_idx = np.argmin(avg_prices_norm.values)
        
        total_range = total_high_norm - total_low_norm
        
        if total_range == 0:
            return 0.0
            
        # 에너지 계산
        ideal_trend_energy = x_axis_length * total_range / 2
        
        avg_price_norm_start = avg_prices_norm.iloc[0]
        avg_price_norm_end = avg_prices_norm.iloc[-1]
        
        start_end_trend_energy = (avg_price_norm_end - avg_price_norm_start) * x_axis_length / 2
        high_low_trend_energy = total_range * (total_high_idx - total_low_idx) / 2
        
        if ideal_trend_energy == 0:
            return 0.0
            
        start_end_trend_ratio = start_end_trend_energy / ideal_trend_energy
        high_low_trend_ratio = high_low_trend_energy / ideal_trend_energy
        
        # 최종 추세 점수
        trend_energy = (start_end_trend_ratio + high_low_trend_ratio) / 2
        
        # 퍼센트로 변환 (0~100 사이, 사용자 요청)
        return trend_energy * 100
    
    def calculate_detailed(self, ohlcv: pd.DataFrame) -> dict:
        """
        차트 시각화를 위한 세부 계산 정보 반환
        """
        if len(ohlcv) < 2:
            return {}
            
        # 1. 평균매매가 계산
        avg_prices = ohlcv.apply(self._calc_avg_price, axis=1)
        start_price = avg_prices.iloc[0]
        
        if start_price == 0:
            return {}
            
        avg_prices_norm = avg_prices / start_price * 10000
        
        # 기본 변수
        n_data = len(ohlcv)
        x_axis_length = n_data - 1
        
        # 기간 중 최고/최저 (정규화 값 기준)
        total_high_norm = avg_prices_norm.max()
        total_low_norm = avg_prices_norm.min()
        
        total_high_idx = np.argmax(avg_prices_norm.values)
        total_low_idx = np.argmin(avg_prices_norm.values)
        
        # 실제 인덱스 (날짜)
        high_date = avg_prices_norm.index[total_high_idx]
        low_date = avg_prices_norm.index[total_low_idx]
        start_date = avg_prices_norm.index[0]
        end_date = avg_prices_norm.index[-1]
        
        total_range = total_high_norm - total_low_norm
        
        # 에너지 계산
        ideal_trend_energy = x_axis_length * total_range / 2
        
        avg_price_norm_start = avg_prices_norm.iloc[0]
        avg_price_norm_end = avg_prices_norm.iloc[-1]
        
        start_end_trend_energy = (avg_price_norm_end - avg_price_norm_start) * x_axis_length / 2
        high_low_trend_energy = total_range * (total_high_idx - total_low_idx) / 2
        
        trend_energy = 0
        if ideal_trend_energy != 0:
            trend_energy = ((start_end_trend_energy / ideal_trend_energy) + 
                          (high_low_trend_energy / ideal_trend_energy)) / 2 * 100
        
        return {
            "avg_prices": avg_prices,
            "trend_score": trend_energy,
            "lines": {
                "start_end": {
                    "start": (start_date, avg_price_norm_start / 10000 * start_price),
                    "end": (end_date, avg_price_norm_end / 10000 * start_price),
                    "energy": start_end_trend_energy
                },
                "high_low": {
                    "start": (low_date, total_low_norm / 10000 * start_price),
                    "end": (high_date, total_high_norm / 10000 * start_price),
                    "energy": high_low_trend_energy
                }
            },
            "ideal_energy": ideal_trend_energy
        }


class CenterlineDeviationScore(BaseScore):
    """
    중심선 괴리 점수
    
    사용자 정의 공식:
    - 시-종 직선과 고-저 직선의 중심선
    - 괴리 = Sum(|avg_price - centerline|)
    - 총 합산을 점수로 사용 (낮을수록 좋음)
    """
    
    name = "centerline_deviation"
    description = "중심선 괴리 점수 (합계)"
    is_lower_better = True  # 낮을수록 좋음
    
    def _calc_avg_price(self, row: pd.Series) -> float:
        """평균매매가 계산"""
        o, h, l, c = row["open"], row["high"], row["low"], row["close"]
        mid = (o + c) / 2
        lower = (min(o, c) + l) / 2
        upper = (h + max(o, c)) / 2
        return (mid + lower * 2 + upper * 2) / 5
    
    def _get_line_params(self, x1: float, y1: float, x2: float, y2: float) -> Tuple[float, float]:
        """y = ax + b"""
        if x2 - x1 == 0:
            return 0, y1
        a = (y2 - y1) / (x2 - x1)
        b = y1 - a * x1
        return a, b
    
    def calculate(self, ohlcv: pd.DataFrame) -> float:
        if len(ohlcv) < 3:
            return 0.0
        
        # 1. 평균매매가 및 정규화
        avg_prices = ohlcv.apply(self._calc_avg_price, axis=1)
        start_price = avg_prices.iloc[0]
        if start_price == 0:
            return 0.0
        
        avg_prices_norm = avg_prices / start_price * 10000
        n_data = len(ohlcv)
        
        # 2. 시-종 직선
        # x=0일 때 y=start, x=n-1일 때 y=end
        a1, b1 = self._get_line_params(0, avg_prices_norm.iloc[0], n_data - 1, avg_prices_norm.iloc[-1])
        
        # 3. 고-저 직선
        high_val = avg_prices_norm.max()
        low_val = avg_prices_norm.min()
        high_idx = np.argmax(avg_prices_norm.values)
        low_idx = np.argmin(avg_prices_norm.values)
        
        a2, b2 = self._get_line_params(low_idx, low_val, high_idx, high_val)
        
        # 4. 중심선 (두 직선의 평균)
        a_center = (a1 + a2) / 2
        b_center = (b1 + b2) / 2
        
        # 5. 괴리 합산
        # Vectorized calculation
        x_values = np.arange(n_data)
        centerline_values = a_center * x_values + b_center
        deviations = np.abs(avg_prices_norm.values - centerline_values)
        
        return np.sum(deviations)
