import json
import os
import re
import threading
import time
import uuid
from collections import defaultdict
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import quote
from dotenv import load_dotenv
import httpx
import uvicorn
from extra_modules import EXTRA_MODULES
from lessons import LESSONS
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

BASE_DIR = Path(__file__).resolve().parent
# The website (pages, scripts, icon) lives in frontend/. This file is the backend: the API and the page server.
FRONTEND_DIR = BASE_DIR / "frontend"
HTML_PATH = FRONTEND_DIR / "index.html"
STATE_PATH = BASE_DIR / "cleartrade_state.json"
load_dotenv(BASE_DIR / ".env")
# ---------------------------------------------------------------------------
# Groq API Configuration
# ---------------------------------------------------------------------------
# Paste your Groq API key below (or set the GROQ_API_KEY environment variable)
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
# Fastest production model on Groq (~1,000 tokens/sec).
# Alternative for deeper reasoning (~500 tokens/sec): "openai/gpt-oss-120b"
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

# ---------------------------------------------------------------------------
# Who is asking? (Supabase login)
# ---------------------------------------------------------------------------
# Every /api request must carry the user's Supabase access token. We ask Supabase who the token
# belongs to, and keep that person's data in their own row of public.user_state.
# If Supabase is not configured (local development), there is one shared local file instead.
PUBLIC_API = {"/api/config", "/api/candles"}
_current_user: ContextVar = ContextVar("current_user", default=None)
_token_cache: dict = {}
TOKEN_TTL_SECONDS = 60
DB_SETUP_HINT = "Your database is not set up yet. Run the latest supabase_setup.sql in the Supabase SQL Editor."


def _supabase():
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_ANON_KEY", "").strip()
    return (url, key) if url and key else None


def _verify_token(token: str):
    """Return the Supabase user id for this token, or None if it is not valid."""
    cached = _token_cache.get(token)
    if cached and cached[1] > time.time():
        return cached[0]
    url, key = _supabase()
    try:
        resp = httpx.get(f"{url}/auth/v1/user", headers={"apikey": key, "Authorization": f"Bearer {token}"}, timeout=8.0)
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail="Could not reach the login service. Try again in a moment.")
    if resp.status_code in (401, 403):
        _token_cache.pop(token, None)
        return None
    if resp.status_code != 200:
        raise HTTPException(status_code=503, detail="The login service is not responding. Try again in a moment.")
    user_id = resp.json().get("id")
    if user_id:
        if len(_token_cache) > 500:
            _token_cache.clear()
        _token_cache[token] = (user_id, time.time() + TOKEN_TTL_SECONDS)
    return user_id


async def require_user(request: Request) -> None:
    path = request.url.path
    if not path.startswith("/api/") or path in PUBLIC_API or not _supabase():
        return
    header = request.headers.get("authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    user_id = await run_in_threadpool(_verify_token, token) if token else None
    if not user_id:
        raise HTTPException(status_code=401, detail="Please log in again.")
    _current_user.set({"id": user_id, "token": token})


app = FastAPI(title="ClearTrade", version="1.0", dependencies=[Depends(require_user)])


# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------
class OnboardingPayload(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    age_under_18: bool = False
    guardian_consent: bool = False
    experience: Literal["beginner", "intermediate", "experienced"]
    goals: list[str] = Field(default_factory=list)
    beliefs: list[str] = Field(default_factory=list)
    risk_comfort: Literal["cautious", "balanced", "curious"] = "cautious"
    answers: dict[str, str] = Field(default_factory=dict, max_length=12)


class QuizSubmission(BaseModel):
    question_index: int = Field(ge=0)
    selected_option_index: int = Field(ge=0)


class OrderPayload(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    side: Literal["BUY", "SELL"]
    quantity: float = Field(gt=0, le=100000)
    price: float = Field(gt=0, le=1000000)
    stop_loss: Optional[float] = Field(default=None, gt=0, le=1000000)
    take_profit: Optional[float] = Field(default=None, gt=0, le=1000000)
    trigger_reason: Optional[str] = Field(default="", max_length=60)


class TutorMessagePayload(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class TutorFeedbackPayload(BaseModel):
    message_id: str
    rating: Optional[Literal["helpful", "not_helpful"]] = None
    reported_wrong: bool = False
    reason: Optional[str] = Field(default="", max_length=400)


# ---------------------------------------------------------------------------
# Module, FAQ & Misconception Engine
# ---------------------------------------------------------------------------
MODULE_CATALOG = {
    "math_myth": {
        "id": "math_myth",
        "title": "Math & Probability: Why You Don't Need Calculus",
        "focus": "Clearing the 'trading requires advanced math' misconception",
        "summary": (
            "Successful trading relies far more on basic arithmetic, position sizing, "
            "and risk-to-reward thinking than advanced math formulas. Knowing how much "
            "you can lose per trade matters more than predicting exact numbers."
        ),
        "key_takeaway": "Risk 1%–2% of account equity per trade using simple percentage math.",
        "questions": [
            {
                "question": "If you have a $100,000 account and cap a single trade's loss at 1%, what is your max dollar risk?",
                "options": ["$100", "$1,000", "$10,000"],
                "answer_index": 1,
                "hint": "1% means one out of every hundred. Divide the account size by 100.",
                "explanation": "1% of $100,000 is $1,000 (100,000 × 0.01). Position sizing keeps one bad trade from hurting your account.",
            },
            {
                "question": "You buy at $50 and set a stop-loss at $48. How much do you risk on each share?",
                "options": ["$48", "$50", "$2"],
                "answer_index": 2,
                "hint": "You only lose the gap between where you got in and where you get out.",
                "explanation": "Risk per share is entry minus stop: $50 − $48 = $2.",
            },
            {
                "question": "Your max risk is $1,000 and you would lose $5 per share if stopped out. How many shares fit your limit?",
                "options": ["200 shares", "500 shares", "5,000 shares"],
                "answer_index": 0,
                "hint": "How many $5 losses add up to $1,000?",
                "explanation": "Position size = max risk ÷ risk per share = $1,000 ÷ $5 = 200 shares.",
            },
            {
                "question": "You risk $100 to try to make $300. What is the reward-to-risk ratio?",
                "options": ["1:1", "3:1", "1:3"],
                "answer_index": 1,
                "hint": "Reward comes first in this ratio. Compare the amount you could make with the amount you could lose.",
                "explanation": "$300 reward ÷ $100 risk = 3, so reward-to-risk is 3:1.",
            },
            {
                "question": "Over 10 trades you win 4 at +$300 each and lose 6 at −$100 each. What is the net result, before fees?",
                "options": ["−$200, because you lost more often than you won", "$0", "+$600"],
                "answer_index": 2,
                "hint": "Total the wins and total the losses separately, then subtract.",
                "explanation": "Wins are 4 × $300 = $1,200 and losses are 6 × $100 = $600, so the net is +$600 despite a 40% win rate.",
            },
        ],
    },
    "luck_vs_edge": {
        "id": "luck_vs_edge",
        "title": "Edge vs. Gambling: Short-Term Moves Explained",
        "focus": "Separating repeatable process and expectancy from pure luck",
        "summary": (
            "Randomness exists in short-term price action, so treating a single win or loss "
            "as proof of skill—or trading without rules—turns trading into gambling. "
            "An 'edge' comes from a repeatable setup, clear rules, and disciplined execution over many trades."
        ),
        "key_takeaway": "Judge a trade by rule execution and risk control, not one outcome.",
        "questions": [
            {
                "question": "You win a trade after ignoring your stop-loss and doubling size. What is the clearest lesson?",
                "options": [
                    "Breaking rules works when you feel confident",
                    "A lucky outcome on a risky rule-break still carries poor risk habits",
                    "Short-term price moves always follow a single candle",
                ],
                "answer_index": 1,
                "hint": "Ask what would happen if you did the same thing 100 times.",
                "explanation": "Short-term wins can happen by chance even with bad risk habits; repeatable process protects you over time.",
            },
            {
                "question": "What best describes a trading 'edge'?",
                "options": [
                    "A repeatable setup with clear rules that holds up over many trades",
                    "A strong feeling that a price is about to jump",
                    "Winning your last three trades",
                ],
                "answer_index": 0,
                "hint": "Think about what can be repeated and measured, not felt.",
                "explanation": "An edge comes from a defined, repeatable process whose results are judged across many trades.",
            },
            {
                "question": "You followed every rule and the trade still lost. How should you judge it?",
                "options": [
                    "The rules are broken and should be dropped right away",
                    "Double the next position to win the money back",
                    "It can still be a good trade, since one loss is expected some of the time",
                ],
                "answer_index": 2,
                "hint": "A single outcome includes some randomness. What did you control?",
                "explanation": "Good process does not guarantee a win. Judge rule execution and risk control, not one result.",
            },
            {
                "question": "Which sample tells you the most about whether a strategy works?",
                "options": [
                    "One very large winning trade",
                    "100 trades taken with the same rules",
                    "A friend's best trade of the year",
                ],
                "answer_index": 1,
                "hint": "Luck has a harder time hiding when there is more consistent data.",
                "explanation": "Many trades under the same rules reduce the influence of chance, though they never remove it.",
            },
            {
                "question": "Which behavior is closest to gambling?",
                "options": [
                    "Writing down your exit level before entering",
                    "Risking the same small percentage on each trade",
                    "Buying on impulse with no plan for when to get out",
                ],
                "answer_index": 2,
                "hint": "Look for the choice that has no rules and no limit on the downside.",
                "explanation": "Trading without entry, exit, or risk rules leaves the result to chance.",
            },
        ],
    },
    "chart_context": {
        "id": "chart_context",
        "title": "Reading Price Action & Trend Context on Charts",
        "focus": "Understanding support, resistance, trend structure, and volume",
        "summary": (
            "Charts show where buyers and sellers previously agreed or disagreed on price. "
            "Looking at trend direction, key levels, and timeframe context helps you avoid "
            "chasing spikes blindly."
        ),
        "key_takeaway": "Always check broader trend and key price levels before placing an order.",
        "questions": [
            {
                "question": "What does a support zone generally represent on a price chart?",
                "options": [
                    "A price area where buying interest has previously slowed declines",
                    "A guaranteed floor that price can never break",
                    "An indicator that predicts tomorrow's closing price",
                ],
                "answer_index": 0,
                "hint": "Charts record what already happened. Nothing on them is a promise.",
                "explanation": "Support is a historical demand zone where buyers stepped in before—not a guarantee against breakdowns.",
            },
            {
                "question": "What is a resistance zone?",
                "options": [
                    "A price area where buyers always win",
                    "A price area where selling interest has previously slowed rises",
                    "The lowest price an asset has ever traded",
                ],
                "answer_index": 1,
                "hint": "It is the mirror image of support. Think about what stops a price going up.",
                "explanation": "Resistance is an area where sellers stepped in before and rallies stalled. It can still be broken.",
            },
            {
                "question": "A chart shows a series of higher highs and higher lows. What does this describe?",
                "options": ["A downtrend", "A sideways range", "An uptrend"],
                "answer_index": 2,
                "hint": "Picture climbing stairs: where is each new step compared with the last?",
                "explanation": "Higher highs and higher lows are the basic structure of an uptrend.",
            },
            {
                "question": "Price breaks above a key level on much higher volume than usual. What does the volume add?",
                "options": [
                    "It shows more participation in the move, though it can still fail",
                    "It guarantees the price will keep rising",
                    "It means the level was never real",
                ],
                "answer_index": 0,
                "hint": "Volume counts how much was traded. It says something about interest, not certainty.",
                "explanation": "High volume means more traders took part, which many treat as stronger evidence, but breakouts can reverse.",
            },
            {
                "question": "A 5-minute chart is spiking upward. What should you check before acting?",
                "options": [
                    "Nothing, because speed matters most",
                    "The broader trend and key levels on a longer timeframe",
                    "Only the color of the latest candle",
                ],
                "answer_index": 1,
                "hint": "Zoom out. A small move can look very different in a bigger picture.",
                "explanation": "Longer timeframe context helps you avoid chasing a spike into resistance or against the main trend.",
            },
        ],
    },
    "paper_psychology": {
        "id": "paper_psychology",
        "title": "Paper Trading vs. Real Money: Fees, Emotion & Overconfidence",
        "focus": "Avoiding false confidence from a $100,000 virtual simulator",
        "summary": (
            "Paper trading with $100,000 removes real financial stress, commissions/spreads, "
            "and slippage. Use the simulator to practice mechanics and test ideas calmly, "
            "not to assume identical live profits."
        ),
        "key_takeaway": "Virtual profits don't test real fear, greed, fees, or slippage.",
        "questions": [
            {
                "question": "Why can paper trading with $100,000 create overconfidence?",
                "options": [
                    "Virtual money has no real emotional pressure or real-world loss",
                    "Paper charts use fake symbols",
                    "Simulated orders never get filled",
                ],
                "answer_index": 0,
                "hint": "Think about how you would feel if the money on screen were your own savings.",
                "explanation": "Without real money on the line—or real fees and slippage—decision-making feels much easier than in live markets.",
            },
            {
                "question": "What is slippage?",
                "options": [
                    "A fee for closing your account",
                    "Getting filled at a different price than you expected",
                    "Forgetting to set a stop-loss",
                ],
                "answer_index": 1,
                "hint": "It happens most when prices move fast between clicking and filling.",
                "explanation": "Slippage is the difference between the expected price and the actual fill price.",
            },
            {
                "question": "How do fees and spreads affect real trading results?",
                "options": [
                    "They only matter on losing trades",
                    "They increase profits on frequent trades",
                    "They reduce net results, and the effect adds up the more you trade",
                ],
                "answer_index": 2,
                "hint": "A cost is paid whether the trade wins or loses.",
                "explanation": "Each trade can carry costs, so frequent trading can erode gains that looked fine in a simulator.",
            },
            {
                "question": "What is the best use of a paper trading account?",
                "options": [
                    "Proving how much money you will make live",
                    "Practicing order mechanics and building rule-following habits",
                    "Taking the biggest positions possible for fun",
                ],
                "answer_index": 1,
                "hint": "Which of these skills carries over to a real account?",
                "explanation": "Paper trading is for learning mechanics and habits, not forecasting live profits.",
            },
            {
                "question": "You doubled your paper account by betting most of it on one trade. What is the sensible takeaway?",
                "options": [
                    "Do the same with real money while you are on a streak",
                    "You no longer need risk rules",
                    "The size was far too risky to repeat, even though it worked this time",
                ],
                "answer_index": 2,
                "hint": "Imagine the same trade had moved the other way.",
                "explanation": "Oversized virtual wins build habits that can cause severe losses with real money.",
            },
        ],
    },
}

BEGINNER_FAQS = [
    {
        "id": "faq-1",
        "category": "Getting Started",
        "question": "How much money do I need to start trading?",
        "answer": (
            "You need $0 to learn—start with a paper simulator like ClearTrade's $100,000 virtual account. "
            "When transitioning to real money later, never use funds you need for bills or emergencies, "
            "and focus on percentage risk (1%–2% per trade) rather than dollar size."
        ),
        "takeaway": "Learn mechanics on paper first; size live trades by percentage risk, not hype.",
    },
    {
        "id": "faq-2",
        "category": "Risk Management",
        "question": "What is a stop-loss and why should I use one?",
        "answer": (
            "A stop-loss is a pre-planned price level where you exit a losing trade to cap your downside. "
            "It removes emotional hesitation when a trade moves against you and ensures one mistake "
            "cannot wipe out your account."
        ),
        "takeaway": "Decide where you are wrong before you enter the trade.",
    },
    {
        "id": "faq-3",
        "category": "Misconceptions",
        "question": "Do I need to win most of my trades to be profitable?",
        "answer": (
            "No. Profitability depends on both win rate and risk-to-reward ratio. For example, if your "
            "average winning trade makes $300 and your average losing trade loses $100 (a 3:1 reward-to-risk), "
            "you can be profitable even if you win only 40% of the time."
        ),
        "takeaway": "Keep losses small and let planned winners outweigh them.",
    },
    {
        "id": "faq-4",
        "category": "Charts & Orders",
        "question": "What is the difference between a Market Order and a Limit Order?",
        "answer": (
            "A Market Order buys or sells immediately at the best available current price—prioritizing speed "
            "over exact price. A Limit Order lets you set the maximum price you'll pay (or minimum you'll accept), "
            "executing only if the market reaches your price."
        ),
        "takeaway": "Use limit orders when price precision matters; market orders when immediate fill matters.",
    },
    {
        "id": "faq-5",
        "category": "Charts & Orders",
        "question": "Why did a stock drop right after good news came out?",
        "answer": (
            "Markets are forward-looking. Often, traders buy in anticipation of good news ('buy the rumor') "
            "and take profits once the news is officially announced ('sell the news'), causing a short-term pullback."
        ),
        "takeaway": "Price reflects future expectations, not just current headlines.",
    },
    {
        "id": "faq-6",
        "category": "Psychology",
        "question": "Why does paper trading feel easier than live trading?",
        "answer": (
            "Paper trading has no real financial loss at stake, so fear and greed stay quiet. It also skips "
            "real-world friction like bid-ask spreads, commissions, and slippage during fast price moves."
        ),
        "takeaway": "Use paper trading to build habits, not to predict live emotional discipline.",
    },
]


# ---------------------------------------------------------------------------
# Candle Analysis Library
# ---------------------------------------------------------------------------
# Each candle is [open, high, low, close] on an arbitrary 0-100 drawing scale (higher = higher price).
# "trend" is the move leading into the pattern, which the page draws as faded context candles.
CANDLE_PATTERNS = [
    {
        "id": "hammer", "name": "Hammer", "category": "single", "signal": "bullish", "trend": "down",
        "candles": [[46, 48, 26, 48]],
        "look": "Small body at the top of the range, a lower wick at least twice the body, almost no upper wick. Appears after a decline.",
        "meaning": "Sellers pushed price far down, but buyers drove it back up before the close. The sharp rejection of lower prices hints that selling pressure may be fading.",
        "confirm": "The next candle closes above the hammer's high, ideally on stronger volume.",
        "caution": "In a sideways market or without a prior decline it means very little. If price breaks below the wick low, the idea is wrong.",
    },
    {
        "id": "inverted_hammer", "name": "Inverted Hammer", "category": "single", "signal": "bullish", "trend": "down",
        "candles": [[46, 66, 45, 47]],
        "look": "Small body at the bottom, a long upper wick at least twice the body, little or no lower wick. Appears after a decline.",
        "meaning": "Buyers tried to push price up but could not hold it by the close. Still, buyers showed up for the first time in a downtrend, so some traders watch for a turn.",
        "confirm": "The next candle opens and closes higher than the inverted hammer's close.",
        "caution": "Weaker than a hammer on its own, because the close shows sellers still won the session. It needs confirmation more than most patterns.",
    },
    {
        "id": "hanging_man", "name": "Hanging Man", "category": "single", "signal": "bearish", "trend": "up",
        "candles": [[60, 61, 40, 58]],
        "look": "Looks like a hammer, but appears after a rise. Small body at the top, long lower wick, almost no upper wick.",
        "meaning": "Sellers pushed price sharply lower during the session before buyers recovered most of it. After an advance, this first sign of selling strength can warn that the rally is tiring.",
        "confirm": "The next candle closes below the hanging man's body, showing sellers have taken over.",
        "caution": "Same shape as a hammer, so the prior trend is what tells them apart. Many hanging men are followed by more gains.",
    },
    {
        "id": "shooting_star", "name": "Shooting Star", "category": "single", "signal": "bearish", "trend": "up",
        "candles": [[59, 80, 56, 57]],
        "look": "Small body at the bottom, a long upper wick at least twice the body, little or no lower wick. Appears after a rise.",
        "meaning": "Buyers pushed price well higher but sellers dragged it back to near the open. The rejection of higher prices suggests buying strength is running out.",
        "confirm": "The next candle closes below the shooting star's body.",
        "caution": "A long upper wick on a quiet day is not a signal by itself. Look for it at a clear resistance level after a real advance.",
    },
    {
        "id": "doji", "name": "Doji", "category": "single", "signal": "neutral", "trend": "none",
        "candles": [[50, 62, 38, 50.5]],
        "look": "Open and close are almost the same, so the body is a thin line, with wicks on both sides.",
        "meaning": "Buyers and sellers fought to a standstill. It shows indecision: the previous trend has paused, and either side could take over next.",
        "confirm": "Wait for the next candle. A strong close in one direction shows who won the standoff.",
        "caution": "A doji alone does not predict a reversal. After a long trend it matters more; in a choppy range it is just noise.",
    },
    {
        "id": "dragonfly_doji", "name": "Dragonfly Doji", "category": "single", "signal": "bullish", "trend": "down",
        "candles": [[50, 51, 30, 50.5]],
        "look": "Open, high and close are at nearly the same level at the top, with a long lower wick. Shaped like a T.",
        "meaning": "Price fell hard during the session, then buyers pushed it all the way back to the open. Strong rejection of lower prices, most meaningful at the end of a decline or near support.",
        "confirm": "The next candle closes above the dragonfly's high.",
        "caution": "Low-volume sessions can produce this shape without any real buying interest.",
    },
    {
        "id": "gravestone_doji", "name": "Gravestone Doji", "category": "single", "signal": "bearish", "trend": "up",
        "candles": [[50, 70, 49.5, 50]],
        "look": "Open, low and close are at nearly the same level at the bottom, with a long upper wick. Shaped like an upside-down T.",
        "meaning": "Buyers pushed price up, then sellers took it all the way back to the open. Strong rejection of higher prices, most meaningful after a rally or near resistance.",
        "confirm": "The next candle closes below the gravestone's low.",
        "caution": "Appearing in the middle of a range, or with a tiny range overall, makes it unreliable.",
    },
    {
        "id": "spinning_top", "name": "Spinning Top", "category": "single", "signal": "neutral", "trend": "none",
        "candles": [[48, 60, 36, 52]],
        "look": "Small body with upper and lower wicks of similar length.",
        "meaning": "Price moved a lot in both directions but finished near where it started. Neither side is in control, and momentum may be slowing.",
        "confirm": "Look at the following candle and the surrounding trend. A spinning top is a pause, not a direction.",
        "caution": "Extremely common. One spinning top inside an active trend rarely changes anything.",
    },
    {
        "id": "marubozu", "name": "Marubozu (bullish)", "category": "single", "signal": "bullish", "trend": "none",
        "candles": [[40, 60, 40, 60]],
        "look": "A long body with no wicks, or almost none. A bullish marubozu opens at the low and closes at the high. A bearish one is the reverse.",
        "meaning": "One side controlled the entire session from open to close. It shows strong momentum in that direction.",
        "confirm": "Follow-through: the next candle holds above (or below, for bearish) the marubozu's midpoint.",
        "caution": "A very large candle can mean the move has already happened. Chasing it late gives a poor stop-loss distance.",
    },
    {
        "id": "bullish_engulfing", "name": "Bullish Engulfing", "category": "two", "signal": "bullish", "trend": "down",
        "candles": [[52, 53, 44, 45], [43, 56, 42, 55]],
        "look": "A small red candle followed by a larger green candle whose body completely covers the red body. Appears after a decline.",
        "meaning": "Sellers were in control, then buyers overwhelmed them in a single session. The shift in momentum can mark the end of a pullback.",
        "confirm": "The next candle holds above the engulfing candle's midpoint or closes higher.",
        "caution": "The bigger the engulfing body compared to the first candle, the more meaningful it is. A small engulfing candle in a choppy range is weak.",
    },
    {
        "id": "bearish_engulfing", "name": "Bearish Engulfing", "category": "two", "signal": "bearish", "trend": "up",
        "candles": [[45, 53, 44, 52], [54, 55, 41, 42]],
        "look": "A small green candle followed by a larger red candle whose body completely covers the green body. Appears after a rise.",
        "meaning": "Buyers were in control, then sellers overwhelmed them in a single session. It can mark the end of an advance.",
        "confirm": "The next candle closes below the engulfing candle's midpoint or lower.",
        "caution": "Works best at a clear resistance level. In a strong uptrend a single bearish engulfing is often just a pause.",
    },
    {
        "id": "piercing_line", "name": "Piercing Line", "category": "two", "signal": "bullish", "trend": "down",
        "candles": [[60, 61, 48, 49], [44, 58, 43, 56]],
        "look": "A long red candle, then a green candle that opens below the red candle's low and closes above its midpoint but below its open.",
        "meaning": "Sellers gapped price lower at the open, but buyers took back more than half of the previous drop. A weaker cousin of the bullish engulfing.",
        "confirm": "The next candle closes higher than the piercing candle's close.",
        "caution": "The closer the green close is to the midpoint, the weaker the signal.",
    },
    {
        "id": "dark_cloud_cover", "name": "Dark Cloud Cover", "category": "two", "signal": "bearish", "trend": "up",
        "candles": [[48, 61, 47, 60], [64, 65, 51, 52]],
        "look": "A long green candle, then a red candle that opens above the green candle's high and closes below its midpoint but above its open.",
        "meaning": "Buyers gapped price higher at the open, but sellers erased more than half of the previous gain. The mirror image of the piercing line.",
        "confirm": "The next candle closes lower than the dark cloud candle's close.",
        "caution": "Needs a clear prior advance. Stocks often do not gap cleanly, so many real examples are looser than the textbook picture.",
    },
    {
        "id": "bullish_harami", "name": "Bullish Harami", "category": "two", "signal": "bullish", "trend": "down",
        "candles": [[62, 63, 48, 49], [53, 58, 52, 57]],
        "look": "A large red candle followed by a small green candle whose body sits entirely inside the first candle's body. 'Harami' means pregnant.",
        "meaning": "The selling momentum from the big red candle suddenly shrinks. It signals hesitation, not a reversal yet.",
        "confirm": "The next candle closes above the first candle's open, or at least above the small green candle's high.",
        "caution": "One of the weaker patterns. Treat it as a reason to watch, not a reason to act.",
    },
    {
        "id": "bearish_harami", "name": "Bearish Harami", "category": "two", "signal": "bearish", "trend": "up",
        "candles": [[48, 63, 47, 62], [58, 59, 53, 54]],
        "look": "A large green candle followed by a small red candle whose body sits entirely inside the first candle's body.",
        "meaning": "The buying momentum from the big green candle suddenly shrinks. It signals hesitation at the top, not a confirmed reversal.",
        "confirm": "The next candle closes below the small red candle's low.",
        "caution": "Easy to over-trade. Many haramis end with price simply continuing in the original direction.",
    },
    {
        "id": "morning_star", "name": "Morning Star", "category": "three", "signal": "bullish", "trend": "down",
        "candles": [[62, 63, 48, 49], [45, 47, 42, 46], [47, 61, 46, 60]],
        "look": "A long red candle, a small-bodied candle that gaps below it, then a long green candle that closes above the midpoint of the first candle.",
        "meaning": "The decline slows (the small middle candle) and then buyers take over decisively. Like dawn after night, it marks a possible bottom.",
        "confirm": "The third candle is itself the confirmation. Higher follow-through the next day adds strength.",
        "caution": "Takes three candles to form, so part of the move has often already happened by the time you see it.",
    },
    {
        "id": "evening_star", "name": "Evening Star", "category": "three", "signal": "bearish", "trend": "up",
        "candles": [[48, 63, 47, 62], [65, 68, 64, 66], [64, 65, 50, 51]],
        "look": "A long green candle, a small-bodied candle that gaps above it, then a long red candle that closes below the midpoint of the first candle.",
        "meaning": "The advance slows (the small middle candle) and then sellers take over decisively. It marks a possible top.",
        "confirm": "The third candle is itself the confirmation. Lower follow-through the next day adds strength.",
        "caution": "Like the morning star, it is late by design. Check whether price is also at a known resistance area.",
    },
    {
        "id": "three_white_soldiers", "name": "Three White Soldiers", "category": "three", "signal": "bullish", "trend": "down",
        "candles": [[40, 52, 39, 50], [48, 62, 47, 60], [58, 72, 57, 70]],
        "look": "Three long green candles in a row, each opening inside the previous body and closing near its high.",
        "meaning": "Buyers pressed higher three sessions running with little pushback. It shows sustained buying and often marks the start of a new advance.",
        "confirm": "Price holds the gains rather than giving them back quickly.",
        "caution": "If the candles are very long and price is already stretched, the move may be exhausted. Watch for shrinking bodies and growing upper wicks.",
    },
    {
        "id": "three_black_crows", "name": "Three Black Crows", "category": "three", "signal": "bearish", "trend": "up",
        "candles": [[70, 71, 58, 60], [62, 63, 48, 50], [52, 53, 38, 40]],
        "look": "Three long red candles in a row, each opening inside the previous body and closing near its low.",
        "meaning": "Sellers pressed lower three sessions running with little pushback. It shows sustained selling and can mark the start of a new decline.",
        "confirm": "Price stays below the pattern rather than recovering immediately.",
        "caution": "After a very large drop it can mark exhaustion rather than the start of more selling.",
    },
]

MODULE_CATALOG.update(EXTRA_MODULES)


MIN_MODULES = 8


def build_personalized_modules(profile: dict) -> list[dict]:
    """Pick modules from the learner's experience, goals, beliefs and answers."""
    beliefs = " ".join(profile.get("beliefs", [])).lower()
    goals = " ".join(profile.get("goals", [])).lower()
    answers = profile.get("answers") or {}
    experience = profile.get("experience")
    beginner = experience == "beginner"
    challenge = answers.get("challenge")
    method = answers.get("method")
    streak = answers.get("streak")
    drawdown = answers.get("drawdown")
    horizon = answers.get("horizon")
    interests = answers.get("interests", "")
    risk = profile.get("risk_comfort") if answers else None
    wants_charts = "charts" in goals or challenge == "charts" or method == "chart"
    long_view = "long-term" in goals or horizon == "long" or "Index funds" in interests

    # Listed in learning order: the learner sees them in this sequence.
    rules = {
        "market_basics": beginner or challenge == "basics" or method == "never",
        "math_myth": beginner or "math" in beliefs or "win most" in beliefs
            or challenge == "sizing" or drawdown in ("buy_more", "hold"),
        "order_types": not beginner or "stop-loss" in beliefs or challenge == "timing" or horizon == "day",
        "position_sizing": "sizing" in goals or challenge == "sizing"
            or drawdown in ("buy_more", "hold") or risk == "curious",
        "exit_planning": "sizing" in goals or "stop-loss" in beliefs or challenge == "timing"
            or drawdown in ("buy_more", "hold", "panic"),
        "luck_vs_edge": "gambl" in beliefs or "luck" in beliefs or "hot tip" in beliefs
            or streak == "bigger" or method in ("tip", "gut"),
        "emotions": "emotions" in goals or challenge == "emotions"
            or streak in ("bigger", "quit") or drawdown == "panic",
        "trading_plan": not beginner or "plan" in goals or streak in ("same", "bigger"),
        "candlesticks": wants_charts,
        "chart_context": not beginner or wants_charts or "buy" in goals or "sell" in goals,
        "indicators": experience == "experienced" or (wants_charts and not beginner),
        "research": method in ("research", "tip", "gut") or "hot tip" in beliefs or "Stocks" in interests,
        "long_term": long_view,
        "diversification": long_view or risk == "cautious",
        "volatile_markets": "Crypto" in interests or "Gold" in interests,
        "leverage": experience == "experienced" or risk == "curious" or horizon == "day",
        "performance": not beginner or "win most" in beliefs,
        "scams": bool(profile.get("age_under_18")) or method == "tip" or "hot tip" in beliefs or "Crypto" in interests,
        "paper_psychology": True,
    }
    # Every path gets at least MIN_MODULES: top up with core topics, then restore learning order.
    core = [
        "market_basics" if beginner else "performance", "order_types", "position_sizing", "exit_planning",
        "emotions", "candlesticks", "trading_plan", "scams", "diversification", "chart_context",
    ]
    for module_id in core:
        if sum(map(bool, rules.values())) >= MIN_MODULES:
            break
        rules[module_id] = True
    selected_ids = [module_id for module_id, wanted in rules.items() if wanted]

    seen = set()
    ordered = []
    for mid in selected_ids:
        if mid not in seen and mid in MODULE_CATALOG:
            seen.add(mid)
            base = json.loads(json.dumps(MODULE_CATALOG[mid]))
            base["completed"] = False
            base["quiz_passed"] = False
            base["answered"] = []
            base["missed"] = []
            ordered.append(base)
    return ordered


def fresh_state() -> dict:
    return {
        "profile": None,
        "modules": [],
        "faqs": BEGINNER_FAQS,
        "paper_account": {
            "starting_balance": 100000.0,
            "cash": 100000.0,
            "positions": {},
            "orders": [],
        },
        "tutor_history": [
            {
                "id": "welcome-1",
                "sender": "ai",
                "text": (
                    "Educational only — not financial advice. Ask me any question about trading, "
                    "how profits and brokerages work, chart reading, or risk management. I'll explain "
                    "step-by-step and tell you when I'm not sure."
                ),
                "reasoning": [
                    "Set clear educational boundaries first (no buy/sell signals or price predictions).",
                    "Ready to explain trading concepts, settlement mechanics, risk math, and charts.",
                ],
                "confidence": "High",
                "rating": None,
                "reported_wrong": False,
            }
        ],
        "wrong_answer_reports": [],
    }


def sync_module_content(mod: dict) -> None:
    """Refresh a saved module with the current catalog text and questions."""
    if mod.get("id") not in MODULE_CATALOG:
        return
    mod.update(json.loads(json.dumps(MODULE_CATALOG[mod["id"]])))
    mod.pop("quiz", None)
    if "answered" not in mod:
        # Saved before the full test existed: passing one question doesn't count.
        mod["answered"] = []
        mod["missed"] = []
        mod["quiz_passed"] = False


def _db(method: str, params: dict | None = None, body: dict | None = None, extra: dict | None = None):
    """Talk to public.user_state as the logged-in user (row level security limits it to their row)."""
    url, key = _supabase()
    user = _current_user.get()
    headers = {"apikey": key, "Authorization": f"Bearer {user['token']}", "Content-Type": "application/json", **(extra or {})}
    try:
        resp = httpx.request(method, f"{url}/rest/v1/user_state", params=params, json=body, headers=headers, timeout=12.0)
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail="Could not reach the database. Try again in a moment.")
    if resp.status_code in (401, 403, 404):
        raise HTTPException(status_code=503, detail=DB_SETUP_HINT)
    if resp.status_code >= 400:
        raise HTTPException(status_code=503, detail="The database could not save your data. Try again in a moment.")
    return resp


def _read_saved_state():
    """The saved state for the current user, or None if there is none yet."""
    if _current_user.get():
        rows = _db("GET", params={"select": "state", "limit": "1"}).json()
        return rows[0]["state"] if rows else None
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return None


def load_state() -> dict:
    try:
        state = _read_saved_state()
        if state is not None:
            state["faqs"] = BEGINNER_FAQS
            for mod in state.get("modules", []):
                sync_module_content(mod)
            return state
    except HTTPException:
        raise
    except Exception:
        pass
    state = fresh_state()
    save_state(state)
    return state


def save_state(state: dict) -> None:
    user = _current_user.get()
    if user:
        _db(
            "POST",
            params={"on_conflict": "user_id"},
            body={"user_id": user["id"], "state": state, "updated_at": datetime.now(timezone.utc).isoformat()},
            extra={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )
    else:
        STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# AI Tutor Reasoning Engine (Groq API + Smart Trading Fallbacks)
# ---------------------------------------------------------------------------
def _scripted_reply(text: str, reason: str) -> dict:
    """A fixed tutor message, used when there is no real trading question to answer."""
    return {
        "id": str(uuid.uuid4())[:8],
        "sender": "ai",
        "text": text,
        "reasoning": [reason],
        "confidence": "High",
        "rating": None,
        "reported_wrong": False,
    }


OFF_TOPIC_TEXT = (
    "I can only help with trading and investing topics, so I can't answer that one. "
    "Try asking something like \"What is a stop-loss?\", \"How do I read a hammer candle?\" "
    "or \"How does paper trading work?\""
)
UNCLEAR_TEXT = (
    "I'm not sure what you mean. Could you type it as a question? "
    "For example: \"What is an ETF?\" or \"How much should I risk on one trade?\""
)


# --- Tutor market lookups ---------------------------------------------------
# The language model has no market data, so prices and instrument names are
# never left to it: they come from the same Yahoo Finance source as the dashboard.
COMPANY_TICKERS = {
    "apple": "AAPL", "microsoft": "MSFT", "google": "GOOGL", "alphabet": "GOOGL", "amazon": "AMZN",
    "tesla": "TSLA", "nvidia": "NVDA", "broadcom": "AVGO", "salesforce": "CRM", "jpmorgan": "JPM",
    "walmart": "WMT", "costco": "COST", "bitcoin": "BTC-USD", "ethereum": "ETH-USD",
}
NOT_TICKERS = set(
    "a an the of this that these those my your our its his her their it is are was be to in on for and or "
    "what how much many current live today now latest market stock stocks share shares price prices value "
    "worth quote one each any some good best high low fair book face buy sell buying selling trade trading "
    "option options bond bonds fund funds index coin crypto company future futures sl tp etf etfs ipo ceo "
    "usd ai pe eps rsi macd ema sma roi pnl rr faq atr vwap nyse sec usa uk".split()
)
PRICE_WORDS = re.compile(r"\b(price|value|worth|quote|trading at|how much (is|are|does))\b")
FUTURE_WORDS = re.compile(r"\b(future|tomorrow|next (week|month|year)|will\b.*\b(be|reach|hit|cost))\b")


def _mentioned_tickers(question: str) -> list:
    """Ticker symbols the question appears to be about (at most 3)."""
    q = question.lower()
    found = [t for name, t in COMPANY_TICKERS.items() if re.search(rf"\b{name}\b", q)]
    words = re.findall(r"\$([a-z]{1,5})\b", q)
    if question != question.upper():                      # ignore ALL-CAPS shouting
        words += re.findall(r"\b[A-Z]{2,5}\b", question)
    if PRICE_WORDS.search(q):                             # lowercase: "price of spcx", "spcx stock"
        words += re.findall(r"\b(?:price|value|worth|quote) (?:of|for) ([a-z]{2,5})\b", q)
        words += re.findall(r"\b([a-z]{2,5})(?:'s)? (?:stock|shares?|price)\b", q)
        words += re.findall(r"\bhow much (?:is|are|does) ([a-z]{2,5})\b", q)
    found += [w.upper() for w in words if w.lower() not in NOT_TICKERS and w.lower() not in COMPANY_TICKERS]
    return list(dict.fromkeys(found))[:3]


def _lookup_instrument(ticker: str):
    """Return the name and last price for a ticker, or None if it can't be verified."""
    try:
        resp = httpx.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
            params={"interval": "1d", "range": "1d"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=6.0,
        )
        resp.raise_for_status()
        meta = resp.json()["chart"]["result"][0]["meta"]
        when = datetime.fromtimestamp(meta["regularMarketTime"], timezone.utc)
        return {
            "ticker": ticker,
            "name": meta.get("longName") or meta.get("shortName") or ticker,
            "price": float(meta["regularMarketPrice"]),
            "currency": meta.get("currency", "USD"),
            "as_of": when.strftime("%d %b %Y, %H:%M UTC"),
        }
    except Exception:
        return None


def _quote_sentence(info: dict) -> str:
    return (f"{info['name']} ({info['ticker']}) last traded at {info['price']:,.2f} "
            f"{info['currency']} as of {info['as_of']}.")


def generate_tutor_reply(question: str, state: dict) -> dict:
    q_lower = question.strip().lower()

    # Numbers, symbols or a single letter are not a question: don't send them to the model.
    if sum(ch.isalpha() for ch in q_lower) < 2:
        return _scripted_reply(UNCLEAR_TEXT, "Your message didn't contain a question I could understand.")
    if q_lower.strip(" !.?") in {"hi", "hii", "hello", "hey", "yo", "good morning", "good evening"}:
        return _scripted_reply(
            "Hi! I'm your ClearTrade tutor. What would you like to learn about trading?",
            "Greeting received.",
        )

    profile = state.get("profile") or {}
    exp = profile.get("experience", "beginner")
    completed_count = sum(1 for m in state.get("modules", []) if m.get("completed"))

    signal_triggers = [
        "should i buy",
        "should i sell",
        "what to buy",
        "what to sell",
        "will it go up",
        "price prediction",
        "entry price",
        "exit now",
    ]
    asks_price = bool(PRICE_WORDS.search(q_lower))
    tickers = _mentioned_tickers(question)

    if any(t in q_lower for t in signal_triggers) or (asks_price and tickers and FUTURE_WORDS.search(q_lower)):
        return {
            "id": str(uuid.uuid4())[:8],
            "sender": "ai",
            "text": (
                "I can't tell you what to buy or sell, or predict future prices. "
                "I can, however, walk you through how traders evaluate trend context, "
                "key support/resistance levels, and position size risk before making their own plan."
            ),
            "reasoning": [
                "ClearTrade is strictly educational and does not provide financial advice or trade signals.",
                "Short-term market moves involve uncertainty, so explaining decision frameworks is safer than guessing direction.",
            ],
            "confidence": "High",
            "rating": None,
            "reported_wrong": False,
        }

    verified = [info for info in map(_lookup_instrument, tickers) if info]

    # Price questions are answered straight from the lookup, without the model.
    if asks_price and tickers:
        if verified:
            return _scripted_reply(
                " ".join(_quote_sentence(i) for i in verified)
                + " Prices can be delayed, so check your broker before relying on it.",
                "Looked up live on Yahoo Finance when you asked.",
            )
        return _scripted_reply(
            f"I couldn't find a live price for {', '.join(tickers)}, so I won't guess. "
            "Check the ticker symbol, or look it up on your dashboard chart or an exchange website.",
            "The live price lookup returned nothing.",
        )

    # Connect to Groq Cloud API (OpenAI-compatible endpoint)
    try:
        if not GROQ_API_KEY or GROQ_API_KEY == "gsk_YOUR_GROQ_API_KEY_HERE":
            raise ValueError("GROQ_API_KEY is not configured in app.py")

        system_prompt = (
            "You are ClearTrade's friendly, practical AI trading tutor. "
            "Answer ANY question related to trading, investing mechanics, where profits come from, "
            "brokerages, settlement, order types, psychology, or risk management in clear, beginner-friendly plain English. "
            "Interpret casual beginner questions charitably and answer directly. "
            "First judge the NEWEST message. If it is not about trading, investing or using ClearTrade "
            "(for example sports, cooking, homework, jokes), or it is gibberish, set 'relevant' to false "
            "and do not answer it or repeat an earlier answer. Short follow-ups to the previous topic "
            "such as 'why?' or 'give an example' are relevant. "
            "Only refuse direct buy/sell signals or price predictions. "
            "You have NO live market data: never state a current price and never claim you checked any data. "
            "Never guess which company or fund a ticker symbol stands for; if it is not in the verified data "
            "below and you are not certain, say you don't know and set confidence to 'Low'. "
            "Earlier messages in this chat may contain mistakes, so do not reuse their facts blindly. "
            + (f"Verified data: {' '.join(_quote_sentence(i) for i in verified)} " if verified else "")
            +
            f"Tailor depth to a {exp} learner who has completed {completed_count} modules. "
            "Respond ONLY as a valid JSON object with exact keys: "
            "'answer' (string, 2-4 clear sentences), "
            "'reasoning' (list of 2-3 short step-by-step strings), "
            "'confidence' ('High', 'Medium', or 'Low'), and 'relevant' (true or false)."
        )

        recent_messages = [{"role": "system", "content": system_prompt}]
        for item in state.get("tutor_history", [])[-4:]:
            role = "user" if item.get("sender") == "user" else "assistant"
            recent_messages.append({"role": role, "content": item.get("text", "")})
        recent_messages.append({"role": "user", "content": question})

        resp = httpx.post(
            f"{GROQ_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": GROQ_MODEL,
                "temperature": 0.3,
                "response_format": {"type": "json_object"},
                "messages": recent_messages,
            },
            timeout=20.0,
        )
        resp.raise_for_status()
        raw_content = resp.json()["choices"][0]["message"]["content"].strip()
        if raw_content.startswith("```"):
            raw_content = raw_content.strip("`").removeprefix("json").strip()
        parsed = json.loads(raw_content)

        if parsed.get("relevant") in (False, "false"):
            return _scripted_reply(OFF_TOPIC_TEXT, "This question is outside what the trading tutor covers.")

        return {
            "id": str(uuid.uuid4())[:8],
            "sender": "ai",
            "text": str(parsed.get("answer", "")).strip() or "Let me break that trading concept down for you.",
            "reasoning": [str(r) for r in parsed.get("reasoning", [])][:4]
            or ["Explained core trading mechanics step by step."],
            "confidence": parsed.get("confidence", "High")
            if parsed.get("confidence") in {"High", "Medium", "Low"}
            else "High",
            "rating": None,
            "reported_wrong": False,
        }
    except Exception as exc:
        print(f"[ClearTrade Groq API Error]: {exc}")

    # Built-in fallback if Groq API key is missing or unreachable
    if any(k in q_lower for k in ["money", "withdraw", "payout", "profit", "paid", "broker", "bank", "come from"]):
        return {
            "id": str(uuid.uuid4())[:8],
            "sender": "ai",
            "text": (
                "Trading profits come from other market participants—when you buy an asset and sell it later "
                "at a higher price to another buyer, the price difference is your profit. In a live brokerage "
                "account, that profit becomes settled cash (typically 1 business day for stocks, T+1) that you "
                "can transfer directly to your bank account."
            ),
            "reasoning": [
                "Explained that market prices are driven by buyers and sellers exchanging assets, not the broker paying out of pocket.",
                "Clarified how closed trades settle into withdrawable cash.",
            ],
            "confidence": "High",
            "rating": None,
            "reported_wrong": False,
        }

    if any(k in q_lower for k in ["stop loss", "stop-loss", "take profit", "take-profit", "tp", "sl", "risk reward", "risk-to-reward"]):
        return {
            "id": str(uuid.uuid4())[:8],
            "sender": "ai",
            "text": (
                "A Stop-Loss (SL) is your pre-defined exit if price proves your trade idea wrong, capping your loss. "
                "A Take-Profit (TP) locks in gains at a logical target level. Together they define your Risk-to-Reward "
                "ratio (for example, risking $100 to potentially make $200 is a 1:2 R:R)."
            ),
            "reasoning": [
                "SL protects capital against emotional hesitation during adverse moves.",
                "TP enforces discipline so winning trades are harvested systematically.",
            ],
            "confidence": "High",
            "rating": None,
            "reported_wrong": False,
        }

    if any(k in q_lower for k in ["math", "calculation", "formula", "calculus"]):
        return {
            "id": str(uuid.uuid4())[:8],
            "sender": "ai",
            "text": (
                "You don't need advanced math to understand trading. Most practical decisions use basic "
                "percentages—like working out how much dollar risk a stop-loss represents on a $100,000 account."
            ),
            "reasoning": [
                f"Tailored for a {exp} learner addressing the 'trading needs hard math' misconception.",
                "Position sizing = (Account Size × Risk %) ÷ Distance to Stop.",
            ],
            "confidence": "High",
            "rating": None,
            "reported_wrong": False,
        }

    if any(k in q_lower for k in ["gambl", "luck", "random", "short-term", "short term"]):
        return {
            "id": str(uuid.uuid4())[:8],
            "sender": "ai",
            "text": (
                "Short-term price action has noise and randomness, which is why single trades can feel like luck. "
                "Trading differs from gambling when you follow defined entry/exit rules, control downside risk, "
                "and evaluate performance across many trades rather than one outcome."
            ),
            "reasoning": [
                "Separated short-term variance (noise) from long-term process and risk management.",
                "Highlighted why rule-based sizing matters even when individual trades lose.",
            ],
            "confidence": "High",
            "rating": None,
            "reported_wrong": False,
        }

    if any(k in q_lower for k in ["support", "resistance", "chart", "trend", "volume", "candlestick"]):
        return {
            "id": str(uuid.uuid4())[:8],
            "sender": "ai",
            "text": (
                "Charts organize past price and volume data so you can see trend direction and areas where "
                "buyers or sellers previously reacted. Support and resistance are zones of interest, not rigid walls."
            ),
            "reasoning": [
                "Framed chart levels as probability zones rather than guaranteed turning points.",
                "Encouraged checking trend context and volume before interpreting a single candle.",
            ],
            "confidence": "Medium",
            "rating": None,
            "reported_wrong": False,
        }

    return {
        "id": str(uuid.uuid4())[:8],
        "sender": "ai",
        "text": (
            "I couldn't reach the Groq API right now—please verify that your `GROQ_API_KEY` is set in `app.py` "
            "and you have internet access. Check your terminal for `[ClearTrade Groq API Error]`."
        ),
        "reasoning": [
            f"Attempted to connect to Groq API using model `{GROQ_MODEL}`.",
            "Logged the exact API or key error to the backend console.",
        ],
        "confidence": "Low",
        "rating": None,
        "reported_wrong": False,
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
def themed_page(filename: str) -> HTMLResponse:
    """Serve a standalone page that reuses the theme variables defined in index.html."""
    page = FRONTEND_DIR / filename
    if not page.exists() or not HTML_PATH.exists():
        raise HTTPException(status_code=404, detail=f"{filename} not found")
    app_html = HTML_PATH.read_text(encoding="utf-8")
    start = app_html.index(":root, [data-theme] {")
    end = app_html.rfind("/*", 0, app_html.index("* BASE"))
    return HTMLResponse(page.read_text(encoding="utf-8").replace("/*__THEMES__*/", app_html[start:end]))


@app.get("/", response_class=HTMLResponse)
def serve_landing():
    return themed_page("landing.html")


@app.get("/login", response_class=HTMLResponse)
def serve_login():
    return themed_page("login.html")


@app.get("/auth.js")
def serve_auth_js():
    path = FRONTEND_DIR / "auth.js"
    if not path.exists():
        raise HTTPException(status_code=404, detail="auth.js not found")
    return Response(path.read_text(encoding="utf-8"), media_type="application/javascript")


@app.get("/currency.js")
def serve_currency_js():
    path = FRONTEND_DIR / "currency.js"
    if not path.exists():
        raise HTTPException(status_code=404, detail="currency.js not found")
    return Response(path.read_text(encoding="utf-8"), media_type="application/javascript")


@app.get("/favicon.svg")
@app.get("/favicon.ico")
def serve_favicon():
    """The "CT" icon shown on the browser tab."""
    return Response((FRONTEND_DIR / "favicon.svg").read_text(encoding="utf-8"), media_type="image/svg+xml")


@app.get("/module/{module_id}", response_class=HTMLResponse)
def serve_module_page(module_id: str):
    """The full-screen page for one module (explanation, visual, worked example and test)."""
    if module_id not in MODULE_CATALOG:
        raise HTTPException(status_code=404, detail="Module not found")
    return themed_page("moduledetails.html")


@app.get("/api/lessons/{module_id}")
def get_lesson(module_id: str):
    """The long-form lesson for a module. It is the same for everyone, so it is not stored per user."""
    module = MODULE_CATALOG.get(module_id)
    if not module or module_id not in LESSONS:
        raise HTTPException(status_code=404, detail="Lesson not found")
    return {**LESSONS[module_id], "id": module_id, "title": module["title"], "focus": module["focus"], "key_takeaway": module["key_takeaway"]}


@app.get("/healthz")
def health_check():
    """Cheap address for Render and uptime monitors to ping."""
    return {"ok": True}


@app.get("/api/config")
def public_config():
    """Public Supabase settings for the browser. The anon key is meant to be public;
    Row Level Security (see supabase_setup.sql) is what protects the data."""
    return {
        "url": os.getenv("SUPABASE_URL", "").strip(),
        "anon_key": os.getenv("SUPABASE_ANON_KEY", "").strip(),
    }


@app.get("/app", response_class=HTMLResponse)
def serve_index():
    if not HTML_PATH.exists():
        raise HTTPException(status_code=404, detail="index.html not found")
    return HTMLResponse(render_page())


def render_page() -> str:
    """Build the page by replacing each <!-- include: name.html --> with that file."""
    return re.sub(
        r"<!-- include: ([\w-]+\.html) -->",
        lambda m: (FRONTEND_DIR / m.group(1)).read_text(encoding="utf-8"),
        HTML_PATH.read_text(encoding="utf-8"),
    )


@app.get("/api/state")
def get_state():
    return load_state()


@app.get("/api/candles")
def get_candles():
    return CANDLE_PATTERNS


# --- Currencies --------------------------------------------------------------
# The paper account is kept in US dollars. The browser shows amounts in the
# learner's chosen currency, and non-dollar markets are converted to dollars here
# so stored prices, stop-losses and the automatic SL/TP check all agree.
FX_CODES = [
    "EUR", "GBP", "INR", "JPY", "CAD", "AUD", "NZD", "CHF", "CNY", "HKD", "SGD", "KRW", "TWD",
    "THB", "MYR", "IDR", "PHP", "AED", "SAR", "ILS", "TRY", "ZAR", "BRL", "MXN", "SEK", "NOK",
    "DKK", "PLN", "CZK", "HUF",
]
# Only used to fill the currency list when live rates can't be fetched at all.
_FX_FALLBACK = {
    "USD": 1.0, "EUR": 0.92, "GBP": 0.79, "INR": 83.5, "JPY": 150.0, "CAD": 1.36, "AUD": 1.52, "NZD": 1.65,
    "CHF": 0.88, "CNY": 7.2, "HKD": 7.8, "SGD": 1.34, "KRW": 1330.0, "TWD": 31.5, "THB": 35.5, "MYR": 4.7,
    "IDR": 15700.0, "PHP": 56.0, "AED": 3.67, "SAR": 3.75, "ILS": 3.7, "TRY": 32.0, "ZAR": 18.5, "BRL": 5.0,
    "MXN": 17.0, "SEK": 10.5, "NOK": 10.6, "DKK": 6.9, "PLN": 4.0, "CZK": 23.0, "HUF": 360.0,
}
_SUBUNITS = {"GBp": ("GBP", 100), "GBX": ("GBP", 100), "ZAc": ("ZAR", 100), "ZAC": ("ZAR", 100), "ILA": ("ILS", 100)}
FX_TTL_SECONDS = 3600
_fx_cache: dict = {"at": 0.0, "rates": dict(_FX_FALLBACK), "live": False, "as_of": None}
_fx_lock = threading.Lock()


def _fetch_fx(code: str):
    try:
        resp = httpx.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/USD{code}=X",
            params={"interval": "1d", "range": "1d"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=6.0,
        )
        resp.raise_for_status()
        rate = float(resp.json()["chart"]["result"][0]["meta"]["regularMarketPrice"])
        return code, rate if rate > 0 else None
    except Exception:
        return code, None


def get_fx_rates() -> dict:
    """Units of each currency per 1 US dollar, refreshed hourly. 'live' is False until a refresh has worked."""
    from concurrent.futures import ThreadPoolExecutor

    with _fx_lock:
        now = time.time()
        if now - _fx_cache["at"] < FX_TTL_SECONDS:
            return _fx_cache
        with ThreadPoolExecutor(max_workers=8) as pool:
            fresh = {c: r for c, r in pool.map(_fetch_fx, FX_CODES) if r}
        if len(fresh) >= len(FX_CODES) // 2:
            _fx_cache.update(rates={**_fx_cache["rates"], **fresh, "USD": 1.0}, live=True,
                             as_of=datetime.now(timezone.utc).isoformat(), at=now)
        else:
            _fx_cache["at"] = now - FX_TTL_SECONDS + 120   # try again in two minutes
        return _fx_cache


threading.Thread(target=get_fx_rates, daemon=True).start()   # warm the cache so the first request isn't slow


def _to_usd(price: float, currency: str):
    """Convert a market price to dollars; None if the currency is unknown or no live rate is available."""
    if currency == "USD":
        return price
    base, divisor = _SUBUNITS.get(currency, (currency, 1))
    if base == "USD":
        return price / divisor
    cache = get_fx_rates()
    rate = cache["rates"].get(base) if cache["live"] and base in FX_CODES else None
    return price / divisor / rate if rate else None


@app.get("/api/fx")
def fx_rates():
    cache = get_fx_rates()
    return {"base": "USD", "rates": cache["rates"], "live": cache["live"], "as_of": cache["as_of"]}


# --- Live quotes -----------------------------------------------------------
# The dashboard symbols are TradingView-style ("NASDAQ:AAPL"). Prices come from
# Yahoo Finance's public chart endpoint and are cached briefly so many page
# refreshes don't hammer it.
# Yahoo exchange code -> (TradingView prefix, Yahoo ticker suffix). Exchanges that
# TradingView shares between several Yahoo markets (e.g. Euronext) are left out
# unless the mapping back is unambiguous.
_EXCHANGES = {
    "NMS": ("NASDAQ", ""), "NGM": ("NASDAQ", ""), "NCM": ("NASDAQ", ""),
    "NYQ": ("NYSE", ""), "ASE": ("AMEX", ""), "PCX": ("AMEX", ""),
    "LSE": ("LSE", ".L"), "TOR": ("TSX", ".TO"), "VAN": ("TSXV", ".V"),
    "NSI": ("NSE", ".NS"), "BSE": ("BSE", ".BO"), "JPX": ("TSE", ".T"),
    "HKG": ("HKEX", ".HK"), "GER": ("XETR", ".DE"), "FRA": ("FWB", ".F"),
    "PAR": ("EURONEXT", ".PA"), "MIL": ("MIL", ".MI"), "MCE": ("BME", ".MC"),
    "EBS": ("SIX", ".SW"), "ASX": ("ASX", ".AX"), "SES": ("SGX", ".SI"),
    "KSC": ("KRX", ".KS"), "SHH": ("SSE", ".SS"), "SHZ": ("SZSE", ".SZ"),
    "SAO": ("BMFBOVESPA", ".SA"), "NZE": ("NZX", ".NZ"), "STO": ("OMXSTO", ".ST"),
    "CPH": ("OMXCOP", ".CO"), "HEL": ("OMXHEX", ".HE"), "OSL": ("OSL", ".OL"),
    "TLV": ("TASE", ".TA"), "JNB": ("JSE", ".JO"), "VIE": ("VIE", ".VI"),
}
_US_PREFIXES = {"NASDAQ", "NYSE", "AMEX", "ARCA", "NYSEARCA", "BATS", "CBOE"}
_FOREX_PREFIXES = {"FX", "FX_IDC", "OANDA", "FOREXCOM"}
_TV_SUFFIX = {tv: suffix for tv, suffix in _EXCHANGES.values() if suffix}
_SYMBOL_RE = re.compile(r"^[A-Za-z0-9.\-=^_:&]{1,24}$")


def _yahoo_ticker(symbol: str) -> str:
    """Turn a TradingView-style symbol ("NASDAQ:AAPL") into Yahoo's ticker ("AAPL").
    A symbol with no exchange prefix is passed to Yahoo unchanged."""
    if ":" not in symbol:
        return symbol.strip()
    prefix, ticker = symbol.split(":", 1)
    prefix = prefix.strip().upper()
    ticker = ticker.strip()
    if prefix in _FOREX_PREFIXES:
        return f"{ticker}=X"
    if prefix in _US_PREFIXES:
        return ticker.replace(".", "-")
    if prefix in _TV_SUFFIX:
        if prefix == "HKEX":
            ticker = ticker.zfill(4)
        return ticker.replace(".", "-") + _TV_SUFFIX[prefix]
    if ticker.endswith("USD") and len(ticker) > 3:
        return f"{ticker[:-3]}-USD"
    return ticker


def _tradingview_symbol(item: dict):
    """Map one Yahoo search hit to a TradingView-style symbol, or None if it can't be charted."""
    ysym, kind, exch = item.get("symbol", ""), item.get("quoteType"), item.get("exchange")
    if kind == "CRYPTOCURRENCY":
        return f"COINBASE:{ysym[:-4]}USD" if ysym.endswith("-USD") else None
    if kind == "CURRENCY":
        pair = ysym[:-2] if ysym.endswith("=X") else None
        if not pair:
            return None
        return f"FX:{'USD' + pair if len(pair) == 3 else pair}"
    if kind not in ("EQUITY", "ETF") or exch not in _EXCHANGES:
        return None
    prefix, suffix = _EXCHANGES[exch]
    ticker = ysym[: -len(suffix)] if suffix and ysym.endswith(suffix) else ysym
    ticker = ticker.replace("-", ".")
    if prefix == "HKEX":
        ticker = ticker.lstrip("0") or "0"
    return f"{prefix}:{ticker}"


def _fetch_quote(symbol: str):
    return _fetch_quote_info(symbol)[:2]


def _fetch_quote_info(symbol: str):
    """(symbol, price in US dollars, the currency the market quotes in).
    The price is None when the lookup fails or the currency can't be converted."""
    try:
        resp = httpx.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(_yahoo_ticker(symbol), safe='')}",
            params={"interval": "1m", "range": "1d"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=6.0,
        )
        resp.raise_for_status()
        meta = resp.json()["chart"]["result"][0]["meta"]
        native = meta.get("currency") or "USD"
        usd = _to_usd(float(meta["regularMarketPrice"]), native)
        return symbol, (round(usd, 4) if usd else None), native
    except Exception:
        return symbol, None, None


@app.get("/api/search")
def search_symbols(q: str = ""):
    """Look up any stock, ETF, crypto or forex pair by name or ticker."""
    q = q.strip()[:60]
    if len(q) < 1:
        return {"results": []}
    try:
        resp = httpx.get(
            "https://query2.finance.yahoo.com/v1/finance/search",
            params={"q": q, "quotesCount": 20, "newsCount": 0},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=6.0,
        )
        resp.raise_for_status()
        hits = resp.json().get("quotes", [])
    except Exception:
        raise HTTPException(status_code=502, detail="Search is unavailable right now. Try again in a moment.")
    results, seen = [], set()
    for item in hits:
        tv = _tradingview_symbol(item)
        if not tv or tv in seen:
            continue
        seen.add(tv)
        results.append({
            "symbol": tv,
            "name": item.get("longname") or item.get("shortname") or item.get("symbol"),
            "type": {"EQUITY": "Stock", "ETF": "ETF", "CRYPTOCURRENCY": "Crypto", "CURRENCY": "Forex"}[item["quoteType"]],
            "exchange": item.get("exchDisp") or item.get("exchange"),
        })
    return {"results": results[:10]}


@app.get("/api/quote")
def get_quote(symbols: str = ""):
    """Latest prices for up to 12 comma-separated symbols (any market)."""
    wanted = [s.strip() for s in symbols.split(",") if s.strip()][:12]
    if not wanted or not all(_SYMBOL_RE.match(s) for s in wanted):
        raise HTTPException(status_code=400, detail="Give up to 12 valid symbols.")
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=6) as pool:
        found = list(pool.map(_fetch_quote_info, wanted))
    return {
        "prices": {sym: px for sym, px, _ in found if px},
        "currencies": {sym: cur for sym, px, cur in found if px and cur},
    }


@app.post("/api/onboarding")
def save_onboarding(payload: OnboardingPayload):
    if payload.age_under_18 and not payload.guardian_consent:
        raise HTTPException(
            status_code=400,
            detail="Parent or guardian consent is required for users under 18.",
        )

    state = load_state()
    old_modules = {m["id"]: m for m in state.get("modules", [])}
    new_modules = build_personalized_modules(payload.model_dump())

    for mod in new_modules:
        prev = old_modules.get(mod["id"])
        if prev:
            mod["completed"] = prev.get("completed", False)
            mod["quiz_passed"] = prev.get("quiz_passed", False)
            mod["answered"] = prev.get("answered", [])
            mod["missed"] = prev.get("missed", [])

    state["profile"] = {
        **payload.model_dump(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    state["modules"] = new_modules
    save_state(state)
    return state


@app.post("/api/modules/{module_id}/toggle")
def toggle_module(module_id: str):
    state = load_state()
    for mod in state.get("modules", []):
        if mod["id"] == module_id:
            mod["completed"] = not mod.get("completed", False)
            save_state(state)
            return state
    raise HTTPException(status_code=404, detail="Module not found")


@app.post("/api/modules/{module_id}/quiz")
def submit_quiz(module_id: str, sub: QuizSubmission):
    state = load_state()
    for mod in state.get("modules", []):
        if mod["id"] == module_id:
            questions = mod["questions"]
            if sub.question_index >= len(questions):
                raise HTTPException(status_code=404, detail="Question not found")
            question = questions[sub.question_index]
            correct = sub.selected_option_index == question["answer_index"]
            if correct:
                if sub.question_index not in mod["answered"]:
                    mod["answered"].append(sub.question_index)
                if len(mod["answered"]) == len(questions):
                    mod["quiz_passed"] = True
                    mod["completed"] = True
            elif sub.question_index not in mod["missed"]:
                mod["missed"].append(sub.question_index)
            save_state(state)
            return {
                "correct": correct,
                "hint": None if correct else question["hint"],
                "explanation": question["explanation"] if correct else None,
                "state": state,
            }
    raise HTTPException(status_code=404, detail="Module not found")


@app.post("/api/modules/{module_id}/quiz/reset")
def reset_quiz(module_id: str):
    state = load_state()
    for mod in state.get("modules", []):
        if mod["id"] == module_id:
            mod["answered"] = []
            mod["missed"] = []
            mod["quiz_passed"] = False
            save_state(state)
            return state
    raise HTTPException(status_code=404, detail="Module not found")


# Orders can come from the user and from the automatic SL/TP check at the same time.
_user_locks: dict = defaultdict(threading.RLock)


def _order_lock() -> threading.RLock:
    user = _current_user.get()
    return _user_locks[user["id"] if user else "local"]


@app.post("/api/orders")
def place_order(order: OrderPayload):
    with _order_lock():
        return _place_order(order)


def _place_order(order: OrderPayload) -> dict:
    state = load_state()
    acct = state["paper_account"]
    symbol = order.symbol.strip().upper()
    total_value = round(order.quantity * order.price, 2)
    positions = acct["positions"]

    if order.side == "BUY":
        if order.stop_loss is not None and order.stop_loss >= order.price:
            raise HTTPException(status_code=400, detail="For a BUY position, Stop-Loss must be below your entry price.")
        if order.take_profit is not None and order.take_profit <= order.price:
            raise HTTPException(status_code=400, detail="For a BUY position, Take-Profit must be above your entry price.")
        if total_value > acct["cash"] + 1e-6:
            raise HTTPException(status_code=400, detail="Insufficient virtual cash balance.")

        acct["cash"] = round(acct["cash"] - total_value, 2)
        pos = positions.get(symbol, {"shares": 0.0, "avg_cost": 0.0, "stop_loss": None, "take_profit": None})
        new_shares = round(pos["shares"] + order.quantity, 4)
        new_cost = (
            round(((pos["shares"] * pos["avg_cost"]) + total_value) / new_shares, 4)
            if new_shares > 0
            else 0.0
        )
        positions[symbol] = {
            "shares": new_shares,
            "avg_cost": new_cost,
            "stop_loss": round(order.stop_loss, 4) if order.stop_loss is not None else pos.get("stop_loss"),
            "take_profit": round(order.take_profit, 4) if order.take_profit is not None else pos.get("take_profit"),
        }
    else:
        pos = positions.get(symbol)
        if not pos or pos["shares"] + 1e-6 < order.quantity:
            raise HTTPException(status_code=400, detail=f"Not enough {symbol} shares in paper position to sell.")
        acct["cash"] = round(acct["cash"] + total_value, 2)
        remaining = round(pos["shares"] - order.quantity, 4)
        if remaining <= 0:
            positions.pop(symbol, None)
        else:
            pos["shares"] = remaining

    record = {
        "id": str(uuid.uuid4())[:8],
        "symbol": symbol,
        "side": order.side,
        "quantity": order.quantity,
        "price": round(order.price, 4),
        "total": total_value,
        "stop_loss": round(order.stop_loss, 4) if order.stop_loss is not None else None,
        "take_profit": round(order.take_profit, 4) if order.take_profit is not None else None,
        "trigger_reason": (order.trigger_reason or "").strip() or "Manual Order",
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    acct["orders"].insert(0, record)
    save_state(state)
    return state


@app.post("/api/positions/check")
def check_positions():
    """Sell any paper position whose live price has reached its stop-loss or take-profit.
    Prices are fetched here, never taken from the browser."""
    held = [
        symbol
        for symbol, pos in load_state()["paper_account"]["positions"].items()
        if _SYMBOL_RE.match(symbol) and (pos.get("stop_loss") or pos.get("take_profit"))
    ][:25]
    # A symbol whose quote fails is skipped: never sell on an old price.
    live = {symbol: price for symbol, price in map(_fetch_quote, held) if price}

    triggered = []
    with _order_lock():
        state = load_state()
        for symbol, price in live.items():
            pos = state["paper_account"]["positions"].get(symbol)
            if not pos:
                continue
            if pos.get("stop_loss") and price <= pos["stop_loss"]:
                reason = "Stop-Loss Triggered"
            elif pos.get("take_profit") and price >= pos["take_profit"]:
                reason = "Take-Profit Triggered"
            else:
                continue
            shares = pos["shares"]
            pnl = round((price - pos["avg_cost"]) * shares, 2)
            state = _place_order(OrderPayload.model_construct(
                symbol=symbol, side="SELL", quantity=shares, price=price,
                stop_loss=None, take_profit=None, trigger_reason=reason,
            ))
            triggered.append({"symbol": symbol, "reason": reason, "price": price, "pnl": pnl})
    return {"triggered": triggered, "state": state}


@app.post("/api/tutor/ask")
def ask_tutor(payload: TutorMessagePayload):
    state = load_state()
    user_msg = {
        "id": str(uuid.uuid4())[:8],
        "sender": "user",
        "text": payload.question.strip(),
    }
    ai_msg = generate_tutor_reply(payload.question, state)
    # The reply can take a while: reload so a sale made meanwhile isn't overwritten.
    state = load_state()
    state["tutor_history"].extend([user_msg, ai_msg])
    save_state(state)
    return {"user_message": user_msg, "ai_message": ai_msg, "state": state}


@app.post("/api/tutor/feedback")
def tutor_feedback(payload: TutorFeedbackPayload):
    state = load_state()
    target = None
    for msg in state.get("tutor_history", []):
        if msg.get("id") == payload.message_id:
            target = msg
            break
    if not target:
        raise HTTPException(status_code=404, detail="Tutor message not found")

    if payload.rating is not None:
        target["rating"] = payload.rating
    if payload.reported_wrong and not target.get("reported_wrong"):
        target["reported_wrong"] = True
        history = state["tutor_history"]
        question = next(
            (m.get("text", "") for m in reversed(history[: history.index(target)]) if m.get("sender") == "user"),
            "",
        )
        state["wrong_answer_reports"].insert(
            0,
            {
                "id": str(uuid.uuid4())[:8],
                "message_id": payload.message_id,
                "question": question,
                "answer": target.get("text", ""),
                "reasoning": target.get("reasoning", []),
                "confidence": target.get("confidence", ""),
                "answer_excerpt": target.get("text", "")[:180],
                "reason": (payload.reason or "").strip() or "Flagged by user for review",
                "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            },
        )
    save_state(state)
    return state


@app.delete("/api/data")
def delete_all_data():
    state = fresh_state()
    save_state(state)
    return state


if __name__ == "__main__":
    # Local development only. Render uses the start command in render.yaml.
    uvicorn.run("app:app", host="127.0.0.1", port=int(os.getenv("PORT", "8000")), reload=True)