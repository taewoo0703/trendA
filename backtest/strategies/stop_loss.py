"""
손절 전략
"""
from typing import Dict, List, Tuple
from datetime import date

from .base import BaseStrategy
from ..position import Portfolio, Trade, TradeLog


class StopLossStrategy(BaseStrategy):
    """
    개별 종목 손절 전략
    
    매수가 대비 n% 하락 시 손절
    """
    
    name = "stop_loss"
    description = "개별 종목 손절"
    
    def __init__(
        self,
        stop_loss_pct: float = 10.0,
        commission_pct: float = 0.015,
        slippage_pct: float = 0.1
    ):
        """
        Args:
            stop_loss_pct: 손절 비율 (%)
            commission_pct: 수수료율 (%)
            slippage_pct: 슬리피지 (%)
        """
        self.stop_loss_pct = stop_loss_pct
        self.commission_pct = commission_pct
        self.slippage_pct = slippage_pct
    
    def check_and_execute(
        self,
        portfolio: Portfolio,
        prices: Dict[str, float],
        current_date: date,
        trade_log: TradeLog,
        ticker_names: Dict[str, str]
    ) -> Tuple[Portfolio, List[str]]:
        """
        손절 조건 확인 및 실행
        
        Returns:
            (수정된 포트폴리오, 손절된 종목 리스트)
        """
        stopped_tickers = []
        tickers_to_check = list(portfolio.positions.keys())
        
        for ticker in tickers_to_check:
            pos = portfolio.positions.get(ticker)
            if pos is None:
                continue
            
            current_price = prices.get(ticker)
            if current_price is None:
                continue
            
            # 수익률 계산
            return_pct = pos.return_pct(current_price)
            
            # 손절 조건 확인
            if return_pct <= -self.stop_loss_pct:
                # 슬리피지 적용된 매도가
                sell_price = current_price * (1 - self.slippage_pct / 100)
                shares = pos.shares
                
                proceeds = portfolio.sell(
                    ticker,
                    price=sell_price,
                    commission_pct=self.commission_pct
                )
                
                trade_log.add_trade(Trade(
                    date=current_date,
                    ticker=ticker,
                    name=ticker_names.get(ticker, ticker),
                    action="STOP_LOSS",
                    shares=shares,
                    price=sell_price,
                    amount=proceeds,
                    commission=proceeds * self.commission_pct / 100,
                    reason=f"손절 ({return_pct:.1f}% < -{self.stop_loss_pct}%)"
                ))
                
                stopped_tickers.append(ticker)
        
        return portfolio, stopped_tickers
