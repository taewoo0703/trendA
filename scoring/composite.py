"""
복합 점수 계산 모듈
"""
import pandas as pd
from typing import Dict, List, Optional
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from .base import BaseScore
from .trend import TrendScore, CenterlineDeviationScore


class CompositeScore:
    """
    여러 스코어를 가중치로 조합하여 최종 투자결정점수 산출
    """
    
    def __init__(self, weights: Dict[str, float] = None):
        self.available_scores: Dict[str, BaseScore] = {
            "trend": TrendScore(),
            "centerline_deviation": CenterlineDeviationScore(),
        }
        
        self.weights = weights or {
            "trend": 0.7,
            "centerline_deviation": 0.3
        }
        self._normalize_weights()
    
    def _normalize_weights(self):
        total = sum(self.weights.values())
        if total > 0:
            self.weights = {k: v / total for k, v in self.weights.items()}
    
    def set_weights(self, weights: Dict[str, float]):
        self.weights = weights
        self._normalize_weights()
        
    def calculate(self, ohlcv: pd.DataFrame) -> float:
        """단일 종목 계산 - 추세점수만 반환 (괴리점수는 상대비교 필요하므로)"""
        # 주의: 이 메서드는 개별 종목의 '절대적' 점수만 반환함. 
        # 중심선 괴리 같은 '낮을수록 좋은' 지표나 스케일이 다른 지표가 섞여 있으면 
        # 단순 가중합은 의미가 없을 수 있음.
        # 따라서 백테스트 엔진에서는 rank_universe를 주로 사용해야 함.
        pass

    def calculate_all(self, ohlcv: pd.DataFrame) -> Dict[str, float]:
        """모든 개별 스코어 계산"""
        scores = {}
        for score_name, score_obj in self.available_scores.items():
            scores[score_name] = score_obj.calculate(ohlcv)
        return scores
    
    def rank_universe(
        self, 
        price_data: Dict[str, pd.DataFrame],
        top_n: int = 10,
        progress_callback = None
    ) -> pd.DataFrame:
        """
        유니버스 내 종목 점수 계산 및 순위 산출 (Rank 기반 정규화)
        """
        results = []
        total = len(price_data)
        
        # 1. 모든 종목의 Raw Score 계산
        for i, (ticker, ohlcv) in enumerate(price_data.items()):
            if ohlcv.empty or len(ohlcv) < 20:
                continue
                
            scores = self.calculate_all(ohlcv)
            scores["ticker"] = ticker
            results.append(scores)
            
            if progress_callback and i % 10 == 0:
                progress_callback(i + 1, total)
        
        if not results:
            return pd.DataFrame()
            
        df = pd.DataFrame(results)
        
        # 2. 순위 기반 점수화 (0~100점)
        # 각 스코어별로 순위를 매기고 백분위 점수로 변환
        for score_name, weight in self.weights.items():
            if score_name not in df.columns or weight == 0:
                continue
            
            score_obj = self.available_scores[score_name]
            
            # 낮을수록 좋은 지표면 오름차순 순위 (1등이 가장 낮은 값)
            # 높을수록 좋은 지표면 내림차순 순위 (1등이 가장 높은 값)
            ascending = score_obj.is_lower_better
            
            # Rank 계산 (1등 ~ N등)
            ranks = df[score_name].rank(ascending=ascending)
            
            # 백분위 점수 (1등이 100점, 꼴등이 0점에 근접)
            # count가 1이면 100점
            rank_score_col = f"{score_name}_rank_score"
            if len(df) > 1:
                df[rank_score_col] = (len(df) - ranks + 1) / len(df) * 100
            else:
                df[rank_score_col] = 100.0
                
        # 3. 가중 합산
        df["composite"] = 0.0
        for score_name, weight in self.weights.items():
            rank_score_col = f"{score_name}_rank_score"
            if rank_score_col in df.columns:
                df["composite"] += df[rank_score_col] * weight
        
        # 4. 정렬 및 필터링
        df = df.sort_values("composite", ascending=False)
        df["rank"] = range(1, len(df) + 1)
        
        if top_n:
            df = df.head(top_n)
            
        return df.reset_index(drop=True)
