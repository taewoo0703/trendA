"""
차트 생성 모듈
"""
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
from typing import Optional


def create_portfolio_chart(
    portfolio_values: pd.Series,
    benchmark_values: pd.Series = None,
    title: str = "포트폴리오 성과"
) -> go.Figure:
    """
    포트폴리오 가치 차트 생성
    
    Args:
        portfolio_values: 포트폴리오 가치 Series
        benchmark_values: 벤치마크 가치 Series
        title: 차트 제목
    
    Returns:
        Plotly Figure
    """
    fig = go.Figure()
    
    # 포트폴리오 라인
    fig.add_trace(go.Scatter(
        x=portfolio_values.index,
        y=portfolio_values.values,
        mode="lines",
        name="포트폴리오",
        line=dict(color="#2196F3", width=2)
    ))
    
    # 벤치마크 라인
    if benchmark_values is not None and not benchmark_values.empty:
        fig.add_trace(go.Scatter(
            x=benchmark_values.index,
            y=benchmark_values.values,
            mode="lines",
            name="벤치마크 (KODEX 200)",
            line=dict(color="#9E9E9E", width=1.5, dash="dash")
        ))
    
    fig.update_layout(
        title=title,
        xaxis_title="날짜",
        yaxis_title="자산 가치 (원)",
        hovermode="x unified",
        legend=dict(yanchor="top", y=0.99, xanchor="left", x=0.01),
        template="plotly_white"
    )
    
    # Y축 포맷
    fig.update_yaxes(tickformat=",")
    
    return fig


def create_drawdown_chart(portfolio_values: pd.Series) -> go.Figure:
    """낙폭(Drawdown) 차트 생성"""
    cummax = portfolio_values.cummax()
    drawdown = (portfolio_values - cummax) / cummax * 100
    
    fig = go.Figure()
    
    fig.add_trace(go.Scatter(
        x=drawdown.index,
        y=drawdown.values,
        mode="lines",
        fill="tozeroy",
        name="Drawdown",
        line=dict(color="#EF5350", width=1)
    ))
    
    fig.update_layout(
        title="낙폭 (Drawdown)",
        xaxis_title="날짜",
        yaxis_title="낙폭 (%)",
        template="plotly_white"
    )
    
    return fig


def create_monthly_returns_heatmap(monthly_returns: pd.DataFrame) -> go.Figure:
    """월별 수익률 히트맵 생성"""
    # Year 열 제외
    data = monthly_returns.drop(columns=["Year"], errors="ignore")
    
    fig = go.Figure(data=go.Heatmap(
        z=data.values,
        x=data.columns,
        y=data.index,
        colorscale=[
            [0, "#EF5350"],   # 빨강 (손실)
            [0.5, "#FFFFFF"], # 흰색 (중립)
            [1, "#4CAF50"]    # 초록 (이익)
        ],
        zmid=0,
        text=np.round(data.values, 1),
        texttemplate="%{text}%",
        textfont={"size": 10},
        hovertemplate="연도: %{y}<br>월: %{x}<br>수익률: %{z:.2f}%<extra></extra>"
    ))
    
    fig.update_layout(
        title="월별 수익률 (%)",
        xaxis_title="월",
        yaxis_title="연도",
        template="plotly_white"
    )
    
    return fig


def create_position_pie_chart(
    positions: dict,
    prices: dict,
    total_value: float
) -> go.Figure:
    """현재 포지션 파이 차트"""
    labels = []
    values = []
    
    for ticker, pos in positions.items():
        price = prices.get(ticker, pos.avg_cost)
        value = pos.current_value(price)
        labels.append(f"{pos.name} ({ticker})")
        values.append(value)
    
    # 현금 추가
    cash = total_value - sum(values)
    if cash > 0:
        labels.append("현금")
        values.append(cash)
    
    fig = go.Figure(data=[go.Pie(
        labels=labels,
        values=values,
        hole=0.4,
        textinfo="percent+label",
        textposition="outside"
    )])
    
    fig.update_layout(
        title="포트폴리오 구성",
        template="plotly_white"
    )
    
    return fig


def create_trade_timeline(trade_log_df: pd.DataFrame) -> go.Figure:
    """거래 타임라인 차트"""
    if trade_log_df.empty:
        return go.Figure()
    
    # 액션별 색상
    colors = {
        "BUY": "#4CAF50",
        "SELL": "#FF9800",
        "STOP_LOSS": "#EF5350",
        "PYRAMID": "#2196F3"
    }
    
    fig = go.Figure()
    
    for action in trade_log_df["action"].unique():
        action_df = trade_log_df[trade_log_df["action"] == action]
        
        fig.add_trace(go.Scatter(
            x=action_df["date"],
            y=action_df["amount"],
            mode="markers",
            name=action,
            marker=dict(
                color=colors.get(action, "#9E9E9E"),
                size=10
            ),
            hovertemplate=(
                "날짜: %{x}<br>"
                "종목: %{customdata[0]}<br>"
                "금액: %{y:,.0f}원<br>"
                "사유: %{customdata[1]}<extra></extra>"
            ),
            customdata=action_df[["name", "reason"]].values
        ))
    
    fig.update_layout(
        title="거래 내역",
        xaxis_title="날짜",
        yaxis_title="거래 금액 (원)",
        template="plotly_white",
        hovermode="closest"
    )
    
    fig.update_yaxes(tickformat=",")
    
    return fig


def create_metrics_gauge(value: float, title: str, min_val: float = 0, max_val: float = 100) -> go.Figure:
    """게이지 차트 생성"""
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=value,
        title={"text": title},
        gauge={
            "axis": {"range": [min_val, max_val]},
            "bar": {"color": "#2196F3"},
            "steps": [
                {"range": [min_val, (max_val - min_val) * 0.3 + min_val], "color": "#FFCDD2"},
                {"range": [(max_val - min_val) * 0.3 + min_val, (max_val - min_val) * 0.7 + min_val], "color": "#FFF9C4"},
                {"range": [(max_val - min_val) * 0.7 + min_val, max_val], "color": "#C8E6C9"}
            ]
        }
    ))
    
    fig.update_layout(height=250, margin=dict(t=50, b=0, l=30, r=30))
    
    return fig


def create_detailed_trend_chart(
    ohlcv: pd.DataFrame, 
    trend_info: dict, 
    title: str = "상세 추세 분석"
) -> go.Figure:
    """
    상세 추세 분석 차트 (캔들 + 평균매매가 + 추세선)
    
    Args:
        ohlcv: OHLCV 데이터
        trend_info: TrendScore.calculate_detailed() 반환값
        title: 차트 제목
    """
    fig = go.Figure()
    
    # 1. 캔들 차트
    fig.add_trace(go.Candlestick(
        x=ohlcv.index,
        open=ohlcv["open"],
        high=ohlcv["high"],
        low=ohlcv["low"],
        close=ohlcv["close"],
        name="캔들"
    ))
    
    # 2. 평균매매가 라인
    if "avg_prices" in trend_info:
        fig.add_trace(go.Scatter(
            x=trend_info["avg_prices"].index,
            y=trend_info["avg_prices"].values,
            mode="lines",
            name="평균매매가",
            line=dict(color="#FF9800", width=1.5, dash="dot")
        ))
    
    # 3. 추세선 (시-종, 고-저)
    if "lines" in trend_info:
        lines = trend_info["lines"]
        
        # 시-종 직선
        if "start_end" in lines:
            se = lines["start_end"]
            fig.add_trace(go.Scatter(
                x=[se["start"][0], se["end"][0]],
                y=[se["start"][1], se["end"][1]],
                mode="lines+markers",
                name="시-종 추세선",
                line=dict(color="#2196F3", width=2),
                marker=dict(size=8, symbol="diamond")
            ))
            
        # 고-저 직선
        if "high_low" in lines:
            hl = lines["high_low"]
            fig.add_trace(go.Scatter(
                x=[hl["start"][0], hl["end"][0]],
                y=[hl["start"][1], hl["end"][1]],
                mode="lines+markers",
                name="고-저 추세선",
                line=dict(color="#E91E63", width=2),
                marker=dict(size=8, symbol="x")
            ))

    fig.update_layout(
        title=title,
        xaxis_title="날짜",
        yaxis_title="가격",
        xaxis_rangeslider_visible=False,
        template="plotly_white",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
    )
    
    return fig


def create_candle_chart(ohlcv: pd.DataFrame, title: str = "캔들 차트") -> go.Figure:
    """단순 캔들 차트 생성"""
    fig = go.Figure(data=[go.Candlestick(
        x=ohlcv.index,
        open=ohlcv['open'],
        high=ohlcv['high'],
        low=ohlcv['low'],
        close=ohlcv['close'],
        name='캔들'
    )])
    
    fig.update_layout(
        title=title,
        xaxis_title="날짜",
        yaxis_title="가격",
        xaxis_rangeslider_visible=False,
        template="plotly_white"
    )
    return fig

