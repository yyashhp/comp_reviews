import json
import math
from abc import abstractmethod
from collections import deque
from datamodel import Listing, Observation, Order, OrderDepth, ProsperityEncoder, Symbol, Trade, TradingState
from enum import IntEnum
from statistics import NormalDist, stdev, mean, mode
from typing import Any, TypeAlias

JSON: TypeAlias = dict[str, "JSON"] | list["JSON"] | str | int | float | bool | None

class Logger:
    def __init__(self) -> None:
        self.logs = ""
        self.max_log_length = 3750

    def print(self, *objects: Any, sep: str = " ", end: str = "\n") -> None:
        self.logs += sep.join(map(str, objects)) + end

    def flush(self, state: TradingState, orders: dict[Symbol, list[Order]], conversions: int, trader_data: str) -> None:
        base_length = len(self.to_json([
            self.compress_state(state, ""),
            self.compress_orders(orders),
            conversions,
            "",
            "",
        ]))

        # We truncate state.traderData, trader_data, and self.logs to the same max. length to fit the log limit
        max_item_length = (self.max_log_length - base_length) // 3

        print(self.to_json([
            self.compress_state(state, self.truncate(state.traderData, max_item_length)),
            self.compress_orders(orders),
            conversions,
            self.truncate(trader_data, max_item_length),
            self.truncate(self.logs, max_item_length),
        ]))

        self.logs = ""

    def compress_state(self, state: TradingState, trader_data: str) -> list[Any]:
        return [
            state.timestamp,
            trader_data,
            self.compress_listings(state.listings),
            self.compress_order_depths(state.order_depths),
            self.compress_trades(state.own_trades),
            self.compress_trades(state.market_trades),
            state.position,
            self.compress_observations(state.observations),
        ]

    def compress_listings(self, listings: dict[Symbol, Listing]) -> list[list[Any]]:
        compressed = []
        for listing in listings.values():
            compressed.append([listing.symbol, listing.product, listing.denomination])

        return compressed

    def compress_order_depths(self, order_depths: dict[Symbol, OrderDepth]) -> dict[Symbol, list[Any]]:
        compressed = {}
        for symbol, order_depth in order_depths.items():
            compressed[symbol] = [order_depth.buy_orders, order_depth.sell_orders]

        return compressed

    def compress_trades(self, trades: dict[Symbol, list[Trade]]) -> list[list[Any]]:
        compressed = []
        for arr in trades.values():
            for trade in arr:
                compressed.append([
                    trade.symbol,
                    trade.price,
                    trade.quantity,
                    trade.buyer,
                    trade.seller,
                    trade.timestamp,
                ])

        return compressed

    def compress_observations(self, observations: Observation) -> list[Any]:
        conversion_observations = {}
        for product, observation in observations.conversionObservations.items():
            conversion_observations[product] = [
                observation.bidPrice,
                observation.askPrice,
                observation.transportFees,
                observation.exportTariff,
                observation.importTariff,
                observation.sunlight,
                observation.humidity,
            ]

        return [observations.plainValueObservations, conversion_observations]

    def compress_orders(self, orders: dict[Symbol, list[Order]]) -> list[list[Any]]:
        compressed = []
        for arr in orders.values():
            for order in arr:
                compressed.append([order.symbol, order.price, order.quantity])

        return compressed

    def to_json(self, value: Any) -> str:
        return json.dumps(value, cls=ProsperityEncoder, separators=(",", ":"))

    def truncate(self, value: str, max_length: int) -> str:
        if len(value) <= max_length:
            return value

        return value[:max_length - 3] + "..."

logger = Logger()

class Strategy:
    def __init__(self, symbol: str, limit: int) -> None:
        self.symbol = symbol
        self.limit = limit

    @abstractmethod
    def act(self, state: TradingState) -> None:
        raise NotImplementedError()

    def run(self, state: TradingState) -> tuple[list[Order], int]:
        self.orders = []
        self.conversions = 0

        self.act(state)

        return self.orders, self.conversions

    def buy(self, price: int, quantity: int) -> None:
        self.orders.append(Order(self.symbol, price, quantity))

    def sell(self, price: int, quantity: int) -> None:
        self.orders.append(Order(self.symbol, price, -quantity))

    def convert(self, amount: int) -> None:
        self.conversions += amount

    def get_mid_price(self, state: TradingState, symbol: str) -> float:
        order_depth = state.order_depths[symbol]
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())

        popular_buy_price = max(buy_orders, key=lambda tup: tup[1])[0]
        popular_sell_price = min(sell_orders, key=lambda tup: tup[1])[0]

        return (popular_buy_price + popular_sell_price) / 2

    def save(self) -> JSON:
        return None

    def load(self, data: JSON) -> None:
        pass

class Signal(IntEnum):
    NEUTRAL = 0
    SHORT = 1
    LONG = 2

class MarketMakingStrategy(Strategy):
    def __init__(self, symbol: Symbol, limit: int) -> None:
        super().__init__(symbol, limit)

        self.window = deque()
        self.window_size = 10

    @abstractmethod
    def get_true_value(self, state: TradingState) -> int:
        raise NotImplementedError()

    def act(self, state: TradingState) -> None:
        true_value = self.get_true_value(state)

        order_depth = state.order_depths[self.symbol]
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        self.window.append(abs(position) == self.limit)
        if len(self.window) > self.window_size:
            self.window.popleft()

        soft_liquidate = len(self.window) == self.window_size and sum(self.window) >= self.window_size / 2 and self.window[-1]
        hard_liquidate = len(self.window) == self.window_size and all(self.window)

        max_buy_price = true_value - 1 if position > self.limit * 0.5 else true_value
        min_sell_price = true_value + 1 if position < self.limit * -0.5 else true_value

        for price, volume in sell_orders:
            if to_buy > 0 and price <= max_buy_price:
                quantity = min(to_buy, -volume)
                self.buy(price, quantity)
                to_buy -= quantity

        if to_buy > 0 and hard_liquidate:
            quantity = to_buy // 2
            self.buy(true_value, quantity)
            to_buy -= quantity

        if to_buy > 0 and soft_liquidate:
            quantity = to_buy // 2
            self.buy(true_value - 2, quantity)
            to_buy -= quantity

        if to_buy > 0:
            popular_buy_price = max(buy_orders, key=lambda tup: tup[1])[0]
            price = min(max_buy_price, popular_buy_price + 1)
            self.buy(price, to_buy)

        for price, volume in buy_orders:
            if to_sell > 0 and price >= min_sell_price:
                quantity = min(to_sell, volume)
                self.sell(price, quantity)
                to_sell -= quantity

        if to_sell > 0 and hard_liquidate:
            quantity = to_sell // 2
            self.sell(true_value, quantity)
            to_sell -= quantity

        if to_sell > 0 and soft_liquidate:
            quantity = to_sell // 2
            self.sell(true_value + 2, quantity)
            to_sell -= quantity

        if to_sell > 0:
            popular_sell_price = min(sell_orders, key=lambda tup: tup[1])[0]
            price = max(min_sell_price, popular_sell_price - 1)
            self.sell(price, to_sell)

    def save(self) -> JSON:
        return list(self.window)

    def load(self, data: JSON) -> None:
        self.window = deque(data)

class ReinforestResinStrategy(MarketMakingStrategy):
    def get_true_value(self, state: TradingState) -> int:
        return 10_000

class KelpStrategy(MarketMakingStrategy):
    def get_true_value(self, state: TradingState) -> int:
        return round(self.get_mid_price(state, self.symbol))

class SquidStrategy(Strategy):
    def __init__(self, symbol: Symbol, limit: int) -> None:
        super().__init__(symbol, limit)
        # Maintain histories for prices and volumes (up to 100 entries)
        self.price_history = deque(maxlen=100)
        self.volume_history = deque(maxlen=100)
        self.last_history_push_timestamp = 0
        self.time_window = 500  # Update histories every 500 time units

        # Coefficient for order sizing.
        self.stock_size_coef = 0.01
        # Reversed thresholds: buy when quality score <= -0.1, sell when >= 0.1.
        self.buy_threshold = -0.1
        self.sell_threshold = 0.1

        # Volatility limit; if exceeded, orders are scaled down.
        self.vol_limit = 0.02

        # Additional warmup period parameters to dampen trades early in the session.
        self.warmup_period = 1500   # time units during which trades are further scaled down.
        self.warmup_multiplier = 0.5  # reduce order sizes by 50% during the warmup.

    def calculate_ema(self, prices: list[float], period: int) -> float:
        """Calculate the exponential moving average for a list of prices."""
        multiplier = 2 / (period + 1)
        ema = prices[0]
        for price in prices[1:]:
            ema = (price - ema) * multiplier + ema
        return ema

    def calculate_rsi(self, returns: list[float], period: int = 14) -> float:
        """Calculate the Relative Strength Index (RSI)."""
        if len(returns) < period:
            period = len(returns)
        gains = []
        losses = []
        for r in returns[-period:]:
            if r > 0:
                gains.append(r)
                losses.append(0)
            else:
                gains.append(0)
                losses.append(-r)
        avg_gain = sum(gains) / period if period > 0 else 0
        avg_loss = sum(losses) / period if period > 0 else 0
        if avg_loss == 0:
            return 100
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        return rsi

    def act(self, state: TradingState) -> None:
        # Retrieve order depth for our symbol.
        order_depth = state.order_depths.get(self.symbol)
        if order_depth is None or not order_depth.buy_orders or not order_depth.sell_orders:
            return

        # Sort orders so the best bid/ask come first.
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())
        best_bid = buy_orders[0][0]
        best_ask = sell_orders[0][0]
        best_bid_volume = buy_orders[0][1]
        best_ask_volume = sell_orders[0][1]

        # Current mid-price and average volume.
        current_mid_price = (best_bid + best_ask) / 2
        current_volume = (best_bid_volume + best_ask_volume) / 2

        # Update price and volume histories every time_window units.
        if state.timestamp - self.last_history_push_timestamp > self.time_window:
            self.price_history.append(current_mid_price)
            self.volume_history.append(current_volume)
            self.last_history_push_timestamp = state.timestamp

        # Require at least 15 historical points to compute technical indicators.
        if len(self.price_history) < 15:
            return

        prices = list(self.price_history)
        # Compute simple returns from price history.
        returns = [(prices[i] - prices[i - 1]) / prices[i - 1] for i in range(1, len(prices))]
        daily_return = returns[-1]
        # Volatility as the standard deviation of returns.
        vol = stdev(returns)
        # Compute RSI over a 14-period window.
        rsi = self.calculate_rsi(returns, period=14)

        # VWAP: Volume Weighted Average Price.
        total_vol = sum(self.volume_history)
        if total_vol != 0:
            vwap = sum(p * v for p, v in zip(self.price_history, self.volume_history)) / total_vol
        else:
            vwap = current_mid_price

        # MACD: Difference between 12-period EMA and 26-period EMA.
        ema12 = self.calculate_ema(prices, 12)
        ema26 = self.calculate_ema(prices, 26)
        macd = ema12 - ema26

        # Lagged return: the return prior to the most recent one.
        lagged_return = returns[-2] if len(returns) >= 2 else 0

         # --- Incorporate Normalized z-Score ---
        avg_price = mean(prices)
        std_price = stdev(prices)
        if std_price == 0:
            return  # avoid division by zero in a flat market
        zscore = (current_mid_price - avg_price) / std_price
        # Normalize the z-score with tanh so it's within -1 and 1.
        norm_zscore = math.tanh(zscore)

        # ------------------------
        # Normalize each indicator roughly to [-1, 1]
        norm_daily_return = math.tanh(daily_return * 100)
        norm_lagged_return = math.tanh(lagged_return * 100)
        norm_vol = 1 - math.tanh(vol * 100)  # Lower volatility yields a higher signal.
        norm_rsi = (50 - rsi) / 50            # RSI: values below 50 (oversold) yield positive.
        norm_vwap = -math.tanh(((current_mid_price - vwap) / vwap) * 10)
        norm_macd = math.tanh(macd * 10)

        # Combine all normalized indicators equally into a quality score.
        quality_score = (
            0.15*norm_daily_return +
            0.25*norm_vol +
            0*norm_rsi +
            0*norm_vwap +
            0.15*norm_macd +
            0.2*norm_lagged_return +
            0.25*norm_zscore
        )
        logger.print(f"norm_daily_return: {norm_daily_return}")
        logger.print(f"norm_vol: {norm_vol}")
        logger.print(f"norm_rsi: {norm_rsi}")
        logger.print(f"norm_vwap: {norm_vwap}")
        logger.print(f"norm_macd: {norm_macd}")
        logger.print(f"norm_lagged_return: {norm_lagged_return}")
        logger.print(f"norm_zscore: {norm_zscore}")
        logger.print(f"quality_score: {quality_score}")

        # ------------------------
        # Dynamic risk filter: if volatility exceeds vol_limit, scale order size.
        risk_multiplier = 1.0
        if norm_vol > self.vol_limit:
            risk_multiplier = self.vol_limit / vol

        # Apply an extra conservative scale during the warmup period.
        if state.timestamp < self.warmup_period:
            risk_multiplier *= self.warmup_multiplier
        logger.print(f"risk_multiplier: {risk_multiplier}")
        # Determine current position and available capacity.
        position = state.position.get(self.symbol, 0)
        buy_max = self.limit - position
        sell_max = self.limit + position

        # Reversed decision logic:
        # - If quality_score is <= buy_threshold (-0.1), asset is undervalued => BUY.
        # - If quality_score is >= sell_threshold (0.1), asset is overvalued => SELL.
        if quality_score <= self.buy_threshold and buy_max > 0:
            raw_qty = buy_max * self.stock_size_coef * abs(quality_score) * risk_multiplier
            quantity = max(1, int(raw_qty))
            self.buy(best_ask, quantity)
        elif quality_score >= self.sell_threshold and sell_max > 0:
            raw_qty = sell_max * self.stock_size_coef * quality_score * risk_multiplier
            quantity = max(1, int(raw_qty))
            self.sell(best_bid, quantity)

    def save(self) -> JSON:
        return {
            "price_history": list(self.price_history),
            "volume_history": list(self.volume_history),
            "last_history_push_timestamp": self.last_history_push_timestamp,
        }

    def load(self, data: JSON) -> None:
        if data:
            self.price_history = deque(data.get("price_history", []), maxlen=100)
            self.volume_history = deque(data.get("volume_history", []), maxlen=100)
            self.last_history_push_timestamp = data.get("last_history_push_timestamp", 0)
        else:
            self.price_history = deque(maxlen=100)
            self.volume_history = deque(maxlen=100)
            self.last_history_push_timestamp = 0

class Trader:
    def __init__(self) -> None:
        limits = {
            "RAINFOREST_RESIN": 50,
            "KELP": 50,
            "SQUID_INK": 50
        }

        self.strategies: dict[Symbol, Strategy] = {symbol: clazz(symbol, limits[symbol]) for symbol, clazz in {
            "RAINFOREST_RESIN": ReinforestResinStrategy,
            "KELP": KelpStrategy,
            "SQUID_INK": SquidStrategy
        }.items()}

    def run(self, state: TradingState) -> tuple[dict[Symbol, list[Order]], int, str]:
        orders = {}
        conversions = 0

        old_trader_data = json.loads(state.traderData) if state.traderData != "" else {}
        new_trader_data = {}

        for symbol, strategy in self.strategies.items():
            if symbol in old_trader_data:
                strategy.load(old_trader_data[symbol])

            if symbol in state.order_depths and len(state.order_depths[symbol].buy_orders) > 0 and len(state.order_depths[symbol].sell_orders) > 0:
                strategy_orders, strategy_conversions = strategy.run(state)
                orders[symbol] = strategy_orders
                conversions += strategy_conversions

            new_trader_data[symbol] = strategy.save()

        trader_data = json.dumps(new_trader_data, separators=(",", ":"))

        logger.flush(state, orders, conversions, trader_data)
        return orders, conversions, trader_data
