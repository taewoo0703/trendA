"""
스코어 기본 클래스
"""
from abc import ABC, abstractmethod
import pandas as pd
from typing import Optional


class BaseScore(ABC):
    """스코어 계산 기본 클래스"""
    
    name: str = "base"
    description: str = "기본 스코어"
    is_lower_better: bool = False  # 점수가 낮을수록 좋은지 여부
    
    @abstractmethod
    def calculate(self, ohlcv: pd.DataFrame) -> float:
        """
        스코어 계산
        
        Args:
            ohlcv: OHLCV DataFrame (columns: open, high, low, close, volume)
        
        Returns:
            스코어 값
        """
        pass
    
    def calculate_series(self, ohlcv: pd.DataFrame, window: int = None) -> pd.Series:
        """
        롤링 스코어 계산
        """
        if window is None:
            score = self.calculate(ohlcv)
            return pd.Series([score] * len(ohlcv), index=ohlcv.index)
        
        scores = []
        for i in range(len(ohlcv)):
            start_idx = max(0, i - window + 1)
            window_df = ohlcv.iloc[start_idx:i+1]
            if len(window_df) >= window // 2:
                scores.append(self.calculate(window_df))
            else:
                scores.append(None)
        
        return pd.Series(scores, index=ohlcv.index)
