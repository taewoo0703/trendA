"""
전략 기본 클래스
"""
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple
from datetime import date
import pandas as pd

from ..position import Portfolio, TradeLog


class BaseStrategy(ABC):
    """전략 기본 클래스"""
    
    name: str = "base"
    description: str = "기본 전략"
    
    @abstractmethod
    def check_and_execute(
        self,
        portfolio: Portfolio,
        prices: Dict[str, float],
        current_date: date,
        trade_log: TradeLog,
        ticker_names: Dict[str, str]
    ) -> Tuple[Portfolio, List[str]]:
        """
        전략 조건 확인 및 실행
        
        Args:
            portfolio: 현재 포트폴리오
            prices: 현재 가격
            current_date: 현재 날짜
            trade_log: 거래 로그
            ticker_names: 종목명 딕셔너리
        
        Returns:
            (수정된 포트폴리오, 처리된 종목 리스트)
        """
        pass
