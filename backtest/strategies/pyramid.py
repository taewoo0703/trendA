"""
피라미딩 전략
"""
from typing import Dict, List, Tuple
from datetime import date

from .base import BaseStrategy
from ..position import Portfolio, Trade, TradeLog


class PyramidStrategy(BaseStrategy):
    """
    피라미딩 전략
    
    손절 후 확보된 현금을 가장 수익률이 좋은 종목에 추가 투자
    """
    
    name = "pyramid"
    description = "피라미딩 (손절 후 최고 성과 종목에 추가 매수)"
    
    def __init__(
        self,
        max_concentration: float = 30.0,
        commission_pct: float = 0.015,
        slippage_pct: float = 0.1
    ):
        """
        Args:
            max_concentration: 최대 집중 비율 (%)
            commission_pct: 수수료율 (%)
            slippage_pct: 슬리피지 (%)
        """
        self.max_concentration = max_concentration
        self.commission_pct = commission_pct
        self.slippage_pct = slippage_pct
    
    def check_and_execute(
        self,
        portfolio: Portfolio,
        prices: Dict[str, float],
        current_date: date,
        trade_log: TradeLog,
        ticker_names: Dict[str, str],
        available_amount: float = None
    ) -> Tuple[Portfolio, List[str]]:
        """
        피라미딩 실행
        
        Args:
            available_amount: 추가 투자할 금액 (None이면 현금 사용)
        
        Returns:
            (수정된 포트폴리오, 추가 매수된 종목 리스트)
        """
        if not portfolio.positions:
            return portfolio, []
        
        # 투자 가능 금액 확인
        amount_to_invest = available_amount if available_amount is not None else portfolio.cash
        if amount_to_invest <= 0:
            return portfolio, []
        
        # 현재 총 자산
        total_value = portfolio.total_value(prices)
        
        # 수익률 순으로 종목 정렬
        returns = []
        for ticker, pos in portfolio.positions.items():
            current_price = prices.get(ticker)
            if current_price is None:
                continue
            
            return_pct = pos.return_pct(current_price)
            current_weight = pos.current_value(current_price) / total_value * 100
            
            returns.append({
                "ticker": ticker,
                "return_pct": return_pct,
                "current_weight": current_weight,
                "price": current_price
            })
        
        if not returns:
            return portfolio, []
        
        # 수익률 내림차순 정렬
        returns.sort(key=lambda x: x["return_pct"], reverse=True)
        
        # 가장 수익률이 좋은 종목에 투자
        pyramided_tickers = []
        
        for item in returns:
            ticker = item["ticker"]
            current_weight = item["current_weight"]
            price = item["price"]
            
            # 최대 집중 비율 확인
            if current_weight >= self.max_concentration:
                continue
            
            # 투자 가능 금액 계산 (최대 집중 비율 초과 방지)
            max_additional_weight = self.max_concentration - current_weight
            max_additional_amount = (max_additional_weight / 100) * total_value
            invest_amount = min(amount_to_invest, max_additional_amount)
            
            if invest_amount < price:  # 최소 1주 매수 가능해야 함
                continue
            
            # 슬리피지 적용
            buy_price = price * (1 + self.slippage_pct / 100)
            
            shares = portfolio.buy(
                ticker=ticker,
                name=ticker_names.get(ticker, ticker),
                amount=invest_amount,
                price=buy_price,
                current_date=current_date,
                commission_pct=self.commission_pct
            )
            
            if shares > 0:
                trade_log.add_trade(Trade(
                    date=current_date,
                    ticker=ticker,
                    name=ticker_names.get(ticker, ticker),
                    action="PYRAMID",
                    shares=shares,
                    price=buy_price,
                    amount=shares * buy_price,
                    commission=shares * buy_price * self.commission_pct / 100,
                    reason=f"피라미딩 (수익률 {item['return_pct']:.1f}%)"
                ))
                
                pyramided_tickers.append(ticker)
                amount_to_invest -= shares * buy_price
            
            # 투자 금액 소진 시 종료
            if amount_to_invest <= 0:
                break
        
        return portfolio, pyramided_tickers
