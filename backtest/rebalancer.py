"""
리밸런싱 로직
"""
import pandas as pd
from typing import Dict, List, Tuple
from datetime import date
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from .position import Portfolio, Trade, TradeLog


class Rebalancer:
    """리밸런싱 실행 클래스"""
    
    def __init__(
        self,
        commission_pct: float = 0.015,
        slippage_pct: float = 0.1
    ):
        self.commission_pct = commission_pct
        self.slippage_pct = slippage_pct
    
    def _apply_slippage(self, price: float, is_buy: bool) -> float:
        """슬리피지 적용"""
        if is_buy:
            return price * (1 + self.slippage_pct / 100)
        else:
            return price * (1 - self.slippage_pct / 100)
    
    def calculate_target_weights(
        self,
        tickers: List[str],
        scores: Dict[str, float] = None,
        equal_weight: bool = True
    ) -> Dict[str, float]:
        """
        목표 비중 계산
        
        Args:
            tickers: 투자할 종목 리스트
            scores: 종목별 점수 (스코어 비례 비중 사용 시)
            equal_weight: True면 동일 비중, False면 스코어 비례
        
        Returns:
            종목별 목표 비중
        """
        if not tickers:
            return {}
        
        if equal_weight or scores is None:
            weight = 1.0 / len(tickers)
            return {ticker: weight for ticker in tickers}
        
        # 스코어 비례 비중
        # 음수 스코어는 0으로 처리
        positive_scores = {
            ticker: max(0, scores.get(ticker, 0))
            for ticker in tickers
        }
        
        total_score = sum(positive_scores.values())
        if total_score == 0:
            weight = 1.0 / len(tickers)
            return {ticker: weight for ticker in tickers}
        
        return {
            ticker: score / total_score
            for ticker, score in positive_scores.items()
        }
    
    def rebalance(
        self,
        portfolio: Portfolio,
        target_tickers: List[str],
        ticker_names: Dict[str, str],
        prices: Dict[str, float],
        current_date: date,
        trade_log: TradeLog,
        scores: Dict[str, float] = None,
        equal_weight: bool = True
    ) -> Portfolio:
        """
        포트폴리오 리밸런싱 수행
        
        Args:
            portfolio: 현재 포트폴리오
            target_tickers: 목표 종목 리스트
            ticker_names: 종목명 딕셔너리
            prices: 현재 가격 딕셔너리
            current_date: 현재 날짜
            trade_log: 거래 로그
            scores: 종목별 점수
            equal_weight: 동일 비중 여부
        
        Returns:
            리밸런싱된 포트폴리오
        """
        # 목표 비중 계산
        target_weights = self.calculate_target_weights(
            target_tickers, scores, equal_weight
        )
        
        # 현재 총 자산
        total_value = portfolio.total_value(prices)
        
        # 1. 먼저 매도할 종목 처리 (목표에 없는 종목)
        current_tickers = list(portfolio.positions.keys())
        for ticker in current_tickers:
            if ticker not in target_weights:
                pos = portfolio.positions[ticker]
                price = self._apply_slippage(prices.get(ticker, pos.avg_cost), is_buy=False)
                shares = pos.shares
                proceeds = portfolio.sell(ticker, price=price, commission_pct=self.commission_pct)
                
                trade_log.add_trade(Trade(
                    date=current_date,
                    ticker=ticker,
                    name=ticker_names.get(ticker, ticker),
                    action="SELL",
                    shares=shares,
                    price=price,
                    amount=proceeds,
                    commission=proceeds * self.commission_pct / 100,
                    reason="리밸런싱 - 유니버스 탈락"
                ))
        
        # 2. 현재 비중 계산
        current_weights = portfolio.position_weights(prices)
        
        # 3. 비중 조정 (매도 먼저, 매수 나중)
        # 비중 초과 종목 매도
        for ticker, target_weight in target_weights.items():
            current_weight = current_weights.get(ticker, 0)
            
            if current_weight > target_weight * 1.05:  # 5% 이상 초과 시
                excess_weight = current_weight - target_weight
                excess_amount = excess_weight * total_value
                
                if ticker in portfolio.positions:
                    pos = portfolio.positions[ticker]
                    price = self._apply_slippage(prices.get(ticker, pos.avg_cost), is_buy=False)
                    shares_to_sell = int(excess_amount / price)
                    
                    if shares_to_sell > 0:
                        proceeds = portfolio.sell(
                            ticker, shares=shares_to_sell, 
                            price=price, commission_pct=self.commission_pct
                        )
                        
                        trade_log.add_trade(Trade(
                            date=current_date,
                            ticker=ticker,
                            name=ticker_names.get(ticker, ticker),
                            action="SELL",
                            shares=shares_to_sell,
                            price=price,
                            amount=proceeds,
                            commission=proceeds * self.commission_pct / 100,
                            reason="리밸런싱 - 비중 조정"
                        ))
        
        # 비중 부족 종목 매수
        total_value = portfolio.total_value(prices)
        current_weights = portfolio.position_weights(prices)
        
        for ticker, target_weight in target_weights.items():
            current_weight = current_weights.get(ticker, 0)
            
            if current_weight < target_weight * 0.95:  # 5% 이상 부족 시
                deficit_weight = target_weight - current_weight
                deficit_amount = deficit_weight * total_value
                
                price = prices.get(ticker)
                if price is None or price <= 0:
                    continue
                
                price = self._apply_slippage(price, is_buy=True)
                
                shares = portfolio.buy(
                    ticker=ticker,
                    name=ticker_names.get(ticker, ticker),
                    amount=deficit_amount,
                    price=price,
                    current_date=current_date,
                    commission_pct=self.commission_pct
                )
                
                if shares > 0:
                    trade_log.add_trade(Trade(
                        date=current_date,
                        ticker=ticker,
                        name=ticker_names.get(ticker, ticker),
                        action="BUY",
                        shares=shares,
                        price=price,
                        amount=shares * price,
                        commission=shares * price * self.commission_pct / 100,
                        reason="리밸런싱 - 신규 편입" if current_weight == 0 else "리밸런싱 - 비중 조정"
                    ))
        
        return portfolio
