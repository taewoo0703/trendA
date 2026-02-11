"""
포지션 관리 모듈
"""
import pandas as pd
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import date


@dataclass
class Position:
    """개별 포지션"""
    ticker: str
    name: str
    shares: int
    avg_cost: float  # 평균 매수가
    entry_date: date
    
    @property
    def cost_basis(self) -> float:
        """총 매수 금액"""
        return self.shares * self.avg_cost
    
    def current_value(self, price: float) -> float:
        """현재 가치"""
        return self.shares * price
    
    def return_pct(self, price: float) -> float:
        """수익률 (%)"""
        if self.avg_cost == 0:
            return 0.0
        return (price / self.avg_cost - 1) * 100
    
    def add_shares(self, shares: int, price: float):
        """추가 매수 (평균 단가 갱신)"""
        total_cost = self.cost_basis + shares * price
        self.shares += shares
        self.avg_cost = total_cost / self.shares if self.shares > 0 else 0
    
    def remove_shares(self, shares: int) -> int:
        """매도 (실제 매도할 수량 반환)"""
        actual_shares = min(shares, self.shares)
        self.shares -= actual_shares
        return actual_shares


@dataclass
class Portfolio:
    """포트폴리오"""
    cash: float
    positions: Dict[str, Position] = field(default_factory=dict)
    
    def total_value(self, prices: Dict[str, float]) -> float:
        """총 자산 가치"""
        position_value = sum(
            pos.current_value(prices.get(ticker, pos.avg_cost))
            for ticker, pos in self.positions.items()
        )
        return self.cash + position_value
    
    def position_weights(self, prices: Dict[str, float]) -> Dict[str, float]:
        """종목별 비중"""
        total = self.total_value(prices)
        if total == 0:
            return {}
        
        weights = {
            ticker: pos.current_value(prices.get(ticker, pos.avg_cost)) / total
            for ticker, pos in self.positions.items()
        }
        weights["cash"] = self.cash / total
        return weights
    
    def get_position(self, ticker: str) -> Optional[Position]:
        """포지션 조회"""
        return self.positions.get(ticker)
    
    def buy(
        self, 
        ticker: str, 
        name: str,
        amount: float, 
        price: float, 
        current_date: date,
        commission_pct: float = 0.015
    ) -> int:
        """
        매수
        
        Args:
            ticker: 종목 코드
            name: 종목명
            amount: 매수 금액
            price: 매수가
            current_date: 매수일
            commission_pct: 수수료율 (%)
        
        Returns:
            매수한 주식 수
        """
        if price <= 0 or amount <= 0:
            return 0
        
        # 수수료 계산
        commission = amount * commission_pct / 100
        net_amount = amount - commission
        
        if net_amount > self.cash:
            net_amount = self.cash - commission
            if net_amount <= 0:
                return 0
        
        shares = int(net_amount / price)
        if shares <= 0:
            return 0
        
        actual_cost = shares * price + commission
        self.cash -= actual_cost
        
        if ticker in self.positions:
            self.positions[ticker].add_shares(shares, price)
        else:
            self.positions[ticker] = Position(
                ticker=ticker,
                name=name,
                shares=shares,
                avg_cost=price,
                entry_date=current_date
            )
        
        return shares
    
    def sell(
        self, 
        ticker: str, 
        shares: int = None,
        price: float = None,
        commission_pct: float = 0.015
    ) -> float:
        """
        매도
        
        Args:
            ticker: 종목 코드
            shares: 매도 수량 (None이면 전량)
            price: 매도가
            commission_pct: 수수료율 (%)
        
        Returns:
            매도 금액 (수수료 차감 후)
        """
        if ticker not in self.positions:
            return 0.0
        
        pos = self.positions[ticker]
        
        if shares is None:
            shares = pos.shares
        
        actual_shares = pos.remove_shares(shares)
        if actual_shares == 0:
            return 0.0
        
        proceeds = actual_shares * (price or pos.avg_cost)
        commission = proceeds * commission_pct / 100
        net_proceeds = proceeds - commission
        
        self.cash += net_proceeds
        
        # 포지션이 0이면 삭제
        if pos.shares == 0:
            del self.positions[ticker]
        
        return net_proceeds
    
    def liquidate_all(self, prices: Dict[str, float], commission_pct: float = 0.015) -> float:
        """전체 청산"""
        total_proceeds = 0.0
        tickers = list(self.positions.keys())
        
        for ticker in tickers:
            price = prices.get(ticker, self.positions[ticker].avg_cost)
            proceeds = self.sell(ticker, price=price, commission_pct=commission_pct)
            total_proceeds += proceeds
        
        return total_proceeds


@dataclass
class Trade:
    """거래 기록"""
    date: date
    ticker: str
    name: str
    action: str  # BUY, SELL, STOP_LOSS, PYRAMID
    shares: int
    price: float
    amount: float
    commission: float = 0.0
    reason: str = ""


class TradeLog:
    """거래 로그"""
    
    def __init__(self):
        self.trades: List[Trade] = []
    
    def add_trade(self, trade: Trade):
        """거래 추가"""
        self.trades.append(trade)
    
    def to_dataframe(self) -> pd.DataFrame:
        """DataFrame으로 변환"""
        if not self.trades:
            return pd.DataFrame()
        
        data = [
            {
                "date": t.date,
                "ticker": t.ticker,
                "name": t.name,
                "action": t.action,
                "shares": t.shares,
                "price": t.price,
                "amount": t.amount,
                "commission": t.commission,
                "reason": t.reason
            }
            for t in self.trades
        ]
        return pd.DataFrame(data)
