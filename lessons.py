"""Full lesson pages for every module: the explanation, a worked example and which visual to show.

Served by /api/lessons/{module_id}. The visuals themselves are drawn by frontend/moduledetails.html;
"visual.type" picks one of them. Keep every module id in extra_modules.py / app.py listed here.
"""


def _lesson(intro, sections, example, visual, watch_out):
    return {
        "intro": intro,
        "sections": [{"title": t, "body": b, "points": p} for t, b, p in sections],
        "example": {"title": example[0], "steps": example[1]},
        "visual": {"type": visual[0], "title": visual[1], "caption": visual[2]},
        "watch_out": watch_out,
    }


LESSONS = {
    "market_basics": _lesson(
        "Before any strategy, you need the vocabulary. This module explains what you are actually buying and "
        "what trading costs, even when there is no commission.",
        [
            ("Shares and funds",
             ["A share is a small piece of ownership in a company. If the company grows and earns more, the "
              "share can become more valuable. If it struggles, it can fall, and you can lose money.",
              "An ETF (exchange-traded fund) holds many assets at once, such as hundreds of companies, and trades "
              "on an exchange like a single share. That makes it an easy way to spread your money around."],
             ["Share: part-ownership of one company", "ETF: a basket of many assets in one purchase",
              "Dividend: a payment some companies make to their shareholders. It is never guaranteed"]),
            ("Bid, ask and spread",
             ["Every market has two prices. The bid is the highest price a buyer will pay right now. The ask is "
              "the lowest price a seller will accept. You usually buy at the ask and sell at the bid.",
              "The gap between them is the spread. It is a real cost: if you buy and immediately sell, you lose "
              "the spread, even though the 'price' did not move."],
             ["Buy at the ask, sell at the bid", "Busy, popular assets usually have small spreads",
              "Rarely traded assets have wide spreads, so they cost more to trade"]),
        ],
        ("Round trip on 100 shares",
         ["The bid is $99.90 and the ask is $100.00.",
          "You buy 100 shares at the ask: you pay $10,000.00.",
          "You change your mind and sell at once at the bid: you receive $9,990.00.",
          "You lost $10.00 (the $0.10 spread × 100 shares) without the market moving at all."]),
        ("spread", "How the spread costs you money",
         "Move the sliders. The wider the spread and the more shares you trade, the more a quick buy-and-sell costs."),
        "Thinking 'zero commission' means 'free'. The spread is still a cost on every trade.",
    ),
    "math_myth": _lesson(
        "You do not need calculus to trade. You need percentages, subtraction, division and the discipline to "
        "apply them before every trade.",
        [
            ("The four sums that matter",
             ["Almost every trading calculation is one of four things: take a percentage of your account, "
              "subtract your stop from your entry, divide one number by another, or compare a reward with a risk.",
              "Doing these before you place an order turns a guess into a plan."],
             ["Money at risk = account × risk %", "Risk per share = entry − stop",
              "Shares = money at risk ÷ risk per share", "Reward-to-risk = reward ÷ risk"]),
            ("Why small risks survive losing streaks",
             ["Losses compound, just like gains do. If you risk a small slice of your account each time, a string "
              "of losses barely dents it. If you risk a large slice, the same string can end your account.",
              "This is simple arithmetic, and it is the most important maths in trading."],
             ["Risking 1%: ten losses in a row leaves about 90% of your account",
              "Risking 10%: ten losses in a row leaves about 35%"]),
        ],
        ("Sizing a trade",
         ["Account $25,000. You decide to risk 2%: $25,000 × 0.02 = $500.",
          "You plan to buy at $50 with a stop at $48, so you risk $2 per share.",
          "Shares = $500 ÷ $2 = 250 shares.",
          "If the stop is hit you lose about $500, which is the 2% you chose."]),
        ("streak", "What a losing streak does to your account",
         "Pick how much you risk per trade and how many losses in a row. The grey line shows a 1% risk for comparison."),
        "Believing you need a formula to predict prices. You are managing risk, not predicting.",
    ),
    "order_types": _lesson(
        "The order you choose decides what you control: the price, or whether the trade happens at all.",
        [
            ("Market, limit and stop",
             ["A market order buys or sells immediately at the best price available. It almost always fills, but "
              "you do not control the exact price.",
              "A limit order sets the worst price you will accept: a buy limit will not pay more than your price, "
              "and a sell limit will not accept less. It may never fill if the market does not reach your price.",
              "A stop order sleeps until the price reaches your trigger, then it becomes a market order. A "
              "stop-loss is a stop order placed to limit a loss."],
             ["Market: certain to trade, price not certain", "Limit: price controlled, trade not certain",
              "Stop: triggers at your price, then sells at the next available price"]),
            ("Gaps",
             ["Prices do not move smoothly. News overnight can make a stock open far from where it closed. If "
              "your stop was inside that gap, it triggers at the new, worse price.",
              "That is why a stop-loss limits risk but cannot promise a loss of exactly the amount you planned."],
             None),
        ],
        ("A gap through a stop",
         ["You bought at $100 and set a stop-loss at $98.",
          "Bad news arrives overnight and the stock opens at $94.",
          "Your stop triggers and sells at about $94, not $98.",
          "You lost about $6 per share, three times the $2 you planned."]),
        ("ladder", "Where each order sits on the price ladder",
         "Choose an order type, then try a gap down to see what price each one actually gets."),
        "Assuming a stop-loss sells at exactly the stop price.",
    ),
    "position_sizing": _lesson(
        "How much you buy matters as much as what you buy. Size each trade from the money you are willing to "
        "lose, not from how confident you feel.",
        [
            ("Work backwards from the loss",
             ["First decide the most you will lose if you are wrong, usually a small percentage of your account. "
              "Then measure how far your stop is from your entry. Dividing the first by the second gives the "
              "number of shares.",
              "A wider stop means each share risks more, so you must buy fewer shares to keep the same total risk."],
             ["Shares = money at risk ÷ (entry − stop)", "Wider stop → fewer shares",
              "Tighter stop → more shares, but a higher chance of being stopped out by normal noise"]),
            ("Concentration and recovery",
             ["Putting everything in one trade means one surprise can cause a huge loss. And large losses are hard "
              "to repair: after losing 50% you need a 100% gain just to get back to even.",
              "Small, planned losses keep you in the game long enough for your skill to show."],
             None),
        ],
        ("Position size",
         ["Account $20,000, risk 1% = $200.",
          "Entry $40, stop $36: risk per share is $4.",
          "Shares = $200 ÷ $4 = 50 shares, costing $2,000.",
          "If you move the stop to $32 (risk $8 per share) the size drops to 25 shares."]),
        ("sizer", "Size a trade from your risk",
         "Change the account, risk and stop distance. The number of shares updates so the money at risk stays the same."),
        "Choosing the number of shares first and placing the stop wherever keeps the loss 'acceptable'.",
    ),
    "exit_planning": _lesson(
        "Beginners plan the entry. Experienced traders plan the exit first, because the exit decides how much "
        "you can lose and how much you can make.",
        [
            ("Know where you are wrong",
             ["Before buying, decide the price at which your reason for the trade is no longer true. That is your "
              "stop. Decide where you will take profit, too. Writing both down removes the pressure to improvise "
              "when the price is moving."],
             ["Set the stop before the trade, not after it goes wrong",
              "Never move a stop further away to avoid a loss: that increases your risk",
              "Averaging down adds money to an idea that is currently failing"]),
            ("Reward-to-risk and the win rate you need",
             ["If you risk $1 to try to make $3, you only need to be right more than 1 time in 4 to break even "
              "(before costs). If you risk $1 to make $1, you need to be right more than half the time.",
              "So a good reward-to-risk ratio gives you room to be wrong often."],
             ["Break-even win rate = risk ÷ (risk + reward)", "3:1 → 25%", "2:1 → about 33%", "1:1 → 50%"]),
        ],
        ("A planned trade",
         ["Buy at $100. Stop at $98 (risk $2). Target at $106 (reward $6).",
          "Reward-to-risk = 6 ÷ 2 = 3 to 1.",
          "Break-even win rate = 2 ÷ (2 + 6) = 25%.",
          "You can lose three trades out of four and still break even, so one loss is no disaster."]),
        ("rrbar", "Risk and reward on one picture",
         "Drag the stop and target distances. The ratio and the win rate you need to break even update at once."),
        "Hoping a losing trade 'comes back' and moving the stop lower each time it is threatened.",
    ),
    "luck_vs_edge": _lesson(
        "In the short run, luck is loud. An edge is a repeatable method whose average result is positive over "
        "many trades, and you cannot see it in a handful of them.",
        [
            ("Randomness is normal",
             ["Price moves over minutes and days contain a lot of chance. A rule-breaking trade can win, and a "
              "perfectly executed trade can lose. Judging yourself by one result teaches the wrong lessons.",
              "Judge the decision by whether it followed your rules and your risk limits, not by the outcome."],
             None),
            ("Expectancy: what an edge looks like",
             ["Expectancy is the average amount you expect to make per trade. Multiply the chance of winning by the "
              "average win, then subtract the chance of losing times the average loss.",
              "A positive expectancy needs many trades to show up. The simulation below uses the same edge five "
              "times and still produces very different paths."],
             ["Expectancy = win% × average win − loss% × average loss", "Positive: the method pays on average",
              "Even then, long losing streaks are normal"]),
        ],
        ("Expectancy",
         ["You win 45% of trades, averaging +$200, and lose 55%, averaging −$100.",
          "0.45 × 200 = +90 and 0.55 × 100 = −55.",
          "Expectancy = 90 − 55 = +$35 per trade.",
          "After 100 trades you would expect about +$3,500, but the path there can be rough."]),
        ("coin", "Same edge, five different lives",
         "Each line is 'you', trading the same method. Change the win rate or reward and press different luck sets."),
        "Treating a few wins as proof of skill, or a few losses as proof the method is broken.",
    ),
    "emotions": _lesson(
        "Markets do not beat most people with maths. They beat them with fear, greed and the urge to get a loss "
        "back. Learning to notice those feelings is a trading skill.",
        [
            ("Fear, greed and FOMO",
             ["Fear makes you sell good positions early. Greed makes you hold too long or buy too much. FOMO (fear "
              "of missing out) makes you chase a price after it has already moved.",
              "Missing a trade costs nothing. Chasing one can cost a lot."],
             ["Feeling urgent is a warning sign, not a signal", "A planned entry and exit takes emotion out of the moment",
              "Stepping away for ten minutes costs you very little"]),
            ("Revenge trading and loss aversion",
             ["After a loss, many people trade bigger and faster to win it back. That usually turns one small loss "
              "into several large ones. The same feeling, called loss aversion, makes people hold losers (to avoid "
              "admitting a mistake) and sell winners too soon.",
              "The fix is a rule, made when you are calm: after a set number of losses, stop and review."],
             None),
        ],
        ("A daily loss limit",
         ["Rule: if I lose 2% of my account in a day, I stop trading until tomorrow.",
          "You lose 1% on trade one and 1% on trade two. The rule says stop.",
          "You feel the urge to 'just win it back'. You close the screen and write in your journal instead.",
          "A bad day stays a 2% day."]),
        ("cycle", "The revenge trading loop",
         "This is how one loss becomes many. The way out is a pause with a written review."),
        "Believing you are immune to emotion. Everyone feels it. The difference is having rules that act first.",
    ),
    "trading_plan": _lesson(
        "A plan is a short list of rules written before the market opens. A journal records what you really did, "
        "so you can see where you drift from the plan.",
        [
            ("What goes in a plan",
             ["Keep it short enough to check in seconds: what you trade, what must be true to enter, where your "
              "stop and target go, how much you risk, and when you stop for the day."],
             ["Markets and times you will trade", "Entry rule: the exact conditions", "Exit rule: stop and target",
              "Risk rule: the maximum percentage per trade and per day"]),
            ("What goes in a journal",
             ["After each trade, write the reason you entered, whether you followed the plan, the result, and how "
              "you felt. The result alone teaches little. The reasons and feelings show your patterns.",
              "Change your rules only after reviewing many trades calmly, never in the middle of a losing one."],
             None),
        ],
        ("One journal line",
         ["Date: 12 March. Symbol: ABC. Entry $40, stop $38, target $46.",
          "Reason: price bounced from support on rising volume.",
          "Followed the plan? Moved my stop lower once. No.",
          "Result: −$80. Feeling: I did not want to take the loss. Lesson: set the stop and leave it."]),
        ("plan", "A one-page plan and a journal entry",
         "A sample you can copy. Notice how few lines it needs."),
        "Writing a plan and never opening it again. A plan only works if you check it before every trade.",
    ),
    "candlesticks": _lesson(
        "A candlestick packs four prices into one small shape. Once you can read it, a chart stops being a "
        "blur of lines.",
        [
            ("Open, high, low, close",
             ["Each candle covers one period, such as an hour or a day. The body runs between the open and the "
              "close. The thin lines, called wicks or shadows, reach the highest and lowest prices of the period.",
              "If the close is above the open, buyers won the period, and the candle is usually drawn in the "
              "'up' colour. If the close is below the open, sellers won."],
             ["Body = open to close", "Wicks = high and low", "Long lower wick: price fell, then recovered",
              "Long upper wick: price rose, then was pushed back"]),
            ("Patterns are clues, not promises",
             ["Names like 'hammer' or 'doji' describe shapes. They matter more where price is already at an "
              "important level or after a long move. On their own, they are weak evidence."],
             None),
        ],
        ("Reading one candle",
         ["Open 40, high 75, low 20, close 65.",
          "The close is above the open: a rising candle.",
          "The upper wick (65 to 75) shows buyers were pushed back a little.",
          "The lower wick (20 to 40) shows sellers tried to push price down and failed."]),
        ("candle", "Build a candle",
         "Move the four sliders and watch the shape change. The candle changes colour when the close crosses the open."),
        "Trading a single candle pattern in isolation without looking at the trend and the levels around it.",
    ),
    "chart_context": _lesson(
        "A price chart tells a story only when you read more than the latest candle: the direction, the levels "
        "where price turned before, and how many people took part.",
        [
            ("Trend",
             ["An uptrend is a series of higher highs and higher lows. A downtrend is lower highs and lower lows. "
              "When a higher low fails and price makes a lower low, the trend is in question."],
             ["Higher highs and higher lows: uptrend", "Lower highs and lower lows: downtrend",
              "Sideways: price bounces between two levels"]),
            ("Support, resistance and volume",
             ["Support is a price area where buyers have stepped in before. Resistance is where sellers have. "
              "They are zones, not exact lines, and they can fail.",
              "Volume shows how much traded. A move on heavy volume has more people behind it than a move on thin "
              "volume, so it is usually more convincing."],
             None),
        ],
        ("Context changes the meaning",
         ["Price has bounced off $100 three times, so $100 is support.",
          "A fourth visit breaks below $100 on very high volume.",
          "The old support has failed. Buyers who relied on it may now sell, which can speed the fall.",
          "The same candle at $100 would have meant something different before the break."]),
        ("trend", "Trend, higher lows and volume",
         "The dashed line joins the higher lows. When price closes below the last low, the pattern is broken."),
        "Trading every pattern you see. Wait for a level, a trend and some volume to agree.",
    ),
    "indicators": _lesson(
        "Indicators turn past prices into a few simple numbers or lines. They can organise your thinking, but "
        "they are built from the past and so they cannot see the future.",
        [
            ("Moving averages",
             ["A moving average takes the last N closing prices and averages them, then moves forward one period "
              "at a time. It smooths out noise so the direction is easier to see.",
              "The longer the period, the smoother the line, and the later it reacts. Every moving average lags."],
             ["Short period: reacts fast, more false alarms", "Long period: smoother, slower to turn"]),
            ("Volume and RSI",
             ["Volume bars show how much traded in each period. A breakout on low volume is easier to reverse.",
              "RSI (relative strength index) measures recent momentum on a scale from 0 to 100. Above 70 is often "
              "called 'overbought' and below 30 'oversold', but strong trends can stay in those zones for a long time."],
             ["RSI above 70 is not an automatic sell", "Use indicators to confirm a plan, not to replace one"]),
        ],
        ("Why the average is late",
         ["A 20-day average uses the last 20 closes.",
          "If price turns down today, the 19 older, higher prices still hold the average up.",
          "The average only turns once enough new, lower prices have replaced the old ones.",
          "That delay is the cost of a smoother line."]),
        ("ma", "Price, its moving average and volume",
         "Slide the period. Notice how the average gets smoother but turns later as the period grows."),
        "Stacking many indicators and treating agreement as certainty. They all come from the same price data.",
    ),
    "research": _lesson(
        "Before you own a company, you should be able to say how it makes money and what you are paying for. "
        "A tip is not research.",
        [
            ("Price is not value",
             ["A $5 share is not 'cheaper' than a $500 share. What matters is what you get for the price. The "
              "price-to-earnings ratio (P/E) divides the share price by the company's yearly profit per share, so "
              "it shows how many dollars you pay for each dollar of profit.",
              "A low P/E can mean good value, or a company in trouble. A high P/E can mean fast growth, or a price "
              "that has run too far. It is a question to ask, not an answer."],
             ["P/E = share price ÷ earnings per share", "Compare P/E with similar companies in the same industry"]),
            ("Where to look",
             ["Use official sources: the company's own financial reports and announcements. Check whether it makes "
              "a profit, how much debt it has and what it says about its risks.",
              "Treat tips from friends and social media with suspicion. Nobody giving a tip is accountable if you lose."],
             None),
        ],
        ("Two share prices",
         ["Company A: share price $5, profit per share $0.10. P/E = 5 ÷ 0.10 = 50.",
          "Company B: share price $500, profit per share $25. P/E = 500 ÷ 25 = 20.",
          "A looks cheap because of its small price tag, but you pay $50 for each $1 of its profit.",
          "B costs $20 for each $1 of its profit. Price alone told you nothing."]),
        ("pe", "Compare two companies fairly",
         "Change each company's price and profit per share. The bars show how much you pay for each $1 of profit."),
        "Buying because a share 'looks cheap' at a low price, or because someone said it would double.",
    ),
    "long_term": _lesson(
        "Investing for years works differently from trading for days. Time and regular saving do much of the "
        "work, as long as you accept that markets move up and down.",
        [
            ("Compounding",
             ["When your investment earns a return, that return can earn returns of its own. $1,000 growing 10% a "
              "year becomes $1,100, then $1,210, then $1,331. The growth each year is larger because it is "
              "applied to a bigger amount.",
              "The longer money stays invested, the more of the final value comes from growth instead of your own deposits."],
             ["Rule of 72: years to double ≈ 72 ÷ yearly return %", "At 8% a year, money doubles in about 9 years"]),
            ("SIPs: investing regularly",
             ["A systematic investment plan (SIP) invests a fixed amount every month. When prices are low, the "
              "same money buys more units, and when prices are high it buys fewer. This spreads your purchase "
              "prices and removes the pressure of timing the market.",
              "A SIP is a method, not a guarantee. If the underlying investment falls, your SIP loses value too."],
             None),
        ],
        ("A monthly plan",
         ["Invest $500 a month for 10 years at an assumed 8% a year.",
          "You deposit $500 × 120 = $60,000.",
          "The estimated value is about $92,000, so about $32,000 is growth.",
          "A different return changes the result a lot, which is why we show a range, not a promise."]),
        ("compound", "Deposits and growth over time",
         "Change the monthly amount, years and assumed return. The lighter part of each bar is what you put in."),
        "Treating an assumed return as a promise. Real returns vary every year, and some years are negative.",
    ),
    "diversification": _lesson(
        "Do not let one company, or one kind of company, decide your results. Spreading your money out reduces "
        "the damage any single surprise can do.",
        [
            ("Spread across things that behave differently",
             ["Owning five chip makers is not diversified, because they tend to rise and fall together. Owning "
              "companies from different industries gives you holdings that do not all fall for the same reason.",
              "An index fund or ETF is a quick way to own many companies at once, often with low yearly fees."],
             ["Different industries, not just different names", "Index funds hold many companies in one purchase",
              "Fees are charged every year, so small differences add up over decades"]),
            ("What it cannot do",
             ["Diversification reduces the risk of any one holding, but it does not remove the risk of the whole "
              "market falling. In a broad crash, most assets drop together."],
             None),
        ],
        ("Two baskets of four",
         ["Basket 1: four companies from the same industry. One bad piece of news hits all four.",
          "Basket 2: four companies from four industries. The same news hurts only one.",
          "Basket 2 usually has smaller falls from its peak and a smoother ride.",
          "Neither basket is safe from a market-wide crash."]),
        ("diversify", "Four stocks and their average",
         "Switch between stocks that move together and stocks that do not. The thick line is the average of all four."),
        "Thinking that owning many similar things is the same as being diversified.",
    ),
    "volatile_markets": _lesson(
        "Crypto, gold and oil can swing much more than a typical large company, and their prices respond to "
        "different forces. Bigger swings call for smaller positions.",
        [
            ("Volatility",
             ["Volatility is how much a price moves. A more volatile asset needs a wider stop to avoid being "
              "knocked out by normal swings. With the same money at risk, a wider stop means a smaller position.",
              "Crypto also trades every hour of every day, so large moves can happen while you sleep."],
             ["More volatile → smaller position", "Crypto markets never close",
              "Gold and oil respond to interest rates, supply, demand and world events"]),
            ("Falls are harder to undo than they look",
             ["A loss needs a bigger gain to repair. A 20% fall needs a 25% rise, a 50% fall needs a 100% rise, "
              "and an 80% fall needs a 400% rise. Volatile assets make large falls more likely."],
             ["Gain needed = loss ÷ (1 − loss)"]),
        ],
        ("An 80% fall",
         ["A coin worth $100 falls 80% to $20.",
          "To get back to $100 it must gain $80 on a base of $20.",
          "$80 ÷ $20 = 400%.",
          "That is why the first priority with volatile assets is not losing a lot."]),
        ("recovery", "The gain you need to get back to even",
         "Slide the loss. The curve climbs steeply: small losses are easy to repair, large ones are not."),
        "Using the same position size for a volatile coin as for a steady, large company.",
    ),
    "leverage": _lesson(
        "Leverage means trading with borrowed money so a small amount controls a large position. It enlarges "
        "gains, but it enlarges losses by exactly the same amount.",
        [
            ("How leverage multiplies results",
             ["With 5x leverage, a 1% move in the asset is a 5% move in your own money. A 20% fall in the asset "
              "wipes out all of it. The broker may close your position before it gets there, to protect its loan.",
              "Leverage does not make you more likely to be right. It only changes how big the result is."],
             ["Your result ≈ leverage × the asset's move", "A margin call is a demand to add money or be closed out",
              "Borrowing has costs, too"]),
            ("Short selling",
             ["Short selling bets on a fall by selling borrowed shares and buying them back later. A share can "
              "only fall to zero, but it can rise without limit, so a short sale can lose more than you started with."],
             None),
        ],
        ("5x leverage",
         ["You put in $1,000 and control $5,000 of an asset.",
          "The asset falls 20%: your $5,000 becomes $4,000, a $1,000 loss.",
          "That is 100% of your own money, from a 20% move.",
          "ClearTrade's paper account does not offer leverage. Learn it here before you meet it elsewhere."]),
        ("leverage", "What leverage does to your money",
         "Choose a leverage and how far the asset moves. The bottom bar is what happens to your own money."),
        "Thinking leverage improves your odds. It only scales the outcome, in both directions.",
    ),
    "performance": _lesson(
        "To know whether a method works, you need to measure it over many trades. Win rate alone can mislead "
        "you; expectancy and drawdown tell you more.",
        [
            ("Expectancy and break-even win rate",
             ["Expectancy is your average result per trade: win rate times average win, minus loss rate times "
              "average loss. A method can win only 40% of the time and still make money if the wins are bigger "
              "than the losses.",
              "The reverse is also true: winning 90% of the time with tiny wins and rare big losses can lose "
              "money."],
             ["Break-even win rate = average loss ÷ (average win + average loss)",
              "Costs and fees reduce expectancy"]),
            ("Drawdown and sample size",
             ["Drawdown is the fall from your account's highest point to its lowest point afterwards. It shows what "
              "a bad patch feels like. If your account rises from $10,000 to $12,000 and then falls to $9,000, your "
              "drawdown is $3,000 ÷ $12,000 = 25%.",
              "A few trades say very little. Judge a method over dozens or hundreds."],
             None),
        ],
        ("Why win rate misleads",
         ["Trader X wins 90% of trades for +$10 and loses 10% for −$200.",
          "Expectancy = 0.9 × 10 − 0.1 × 200 = 9 − 20 = −$11 per trade.",
          "Trader Y wins 40% for +$300 and loses 60% for −$100.",
          "Expectancy = 0.4 × 300 − 0.6 × 100 = 120 − 60 = +$60 per trade."]),
        ("expectancy", "What each trade is worth on average",
         "Change the win rate and the average win and loss. The green and red bars add up to your expectancy."),
        "Chasing a high win rate while ignoring how big the losses are.",
    ),
    "scams": _lesson(
        "Money attracts fraud, and trading and investing are full of it. A few warning signs catch most scams "
        "before they cost you anything.",
        [
            ("The warning signs",
             ["Real investments can lose money, so anyone promising a guaranteed return, especially a high one, "
              "is not telling the truth. Fraud also relies on urgency, secrecy and getting you to pay a person "
              "instead of a regulated company."],
             ["'Guaranteed' or 'risk-free' returns", "Pressure to act now before the chance disappears",
              "A secret tip or private group only you were chosen for",
              "Asking you to send money to a person's account or in crypto"]),
            ("Protecting yourself",
             ["Check that a broker or adviser is registered with your country's financial regulator. Never share "
              "one-time passwords or login details with anyone who offers to trade for you.",
              "In a pump and dump, organisers hype a small asset, push the price up, then sell to the people who "
              "bought because of the hype."],
             None),
        ],
        ("A message that should worry you",
         ["'Join our group. Our members earn 5% every week, guaranteed. Only 10 places left today.'",
          "5% a week compounds to far more than 1,000% a year. No honest market offers that.",
          "'Guaranteed', 'only 10 places' and 'today' are three warning signs in one message.",
          "The right response is to do nothing and, if you can, report it."]),
        ("flags", "Too smooth to be true",
         "Real results move up and down. A perfectly smooth line of profits is a sign the numbers are not real."),
        "Believing screenshots of profits. They are easy to fake.",
    ),
    "paper_psychology": _lesson(
        "Paper trading is excellent practice for process. It is a poor guide to how you will feel, or how much "
        "you will really make, with real money.",
        [
            ("What paper trading leaves out",
             ["Real trading has costs the simulator ignores: commissions, spreads and slippage, which is when your "
              "order fills at a slightly worse price than you saw. Small amounts per trade add up over many trades.",
              "It also has no fear. With $100,000 of pretend money, risks feel small and mistakes cost nothing, so "
              "results can flatter you."],
             ["Costs: fees, spread and slippage", "Emotion: real money changes your decisions",
              "Size: a huge virtual balance encourages careless sizing"]),
            ("How to practise well",
             ["Treat the virtual account as if it were your real, smaller one. Use the same position sizes and "
              "stops you would use for real, follow a written plan and keep a journal.",
              "Success on paper shows that your process works. It does not prove that real trading will be the same."],
             None),
        ],
        ("Costs add up",
         ["You make 20 trades a month, and your paper profit averages $30 per trade: $600.",
          "Commission is $1 per order, in and out: 20 × 2 × $1 = $40.",
          "Slippage of 0.05% on $2,000 positions, in and out: 20 × 2 × $1 = $40.",
          "Your real profit before emotions is about $520. It looked like $600."]),
        ("slippage", "From paper profit to real profit",
         "Change the number of trades and the costs. The gap between the bars is what the simulator did not charge."),
        "Treating a big virtual balance as 'free money' and taking risks you would never take with your own.",
    ),
}
