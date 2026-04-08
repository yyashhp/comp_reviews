import json
import math
from abc import abstractmethod
from collections import deque
from datamodel import Listing, Observation, Order, OrderDepth, ProsperityEncoder, Symbol, Trade, TradingState
from enum import IntEnum
from statistics import NormalDist, mean, stdev
from typing import Any, TypeAlias
import numpy as np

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

class SharedContextForBasket1:
    POSITION_LIMITS = {
        "CROISSANTS": 250,
        "JAMS": 350,
        "DJEMBES": 60,
        "PICNIC_BASKET1": 60,
    }
    MAX_ORDER_SIZES = {
        "CROISSANTS": 20,      # Reduced from 15
        "JAMS": 30,            # Reduced from 15
        "DJEMBES": 3,          # Reduced from 5
        "PICNIC_BASKET1": 2,   # Increased from 3
    }
    BASKET1_COMPOSITION = {"CROISSANTS": 6, "JAMS": 3, "DJEMBES": 1}

    price_history = {product: [] for product in POSITION_LIMITS.keys()}
    basket_spread_history = []
    fair_values = {}
    last_midprices = {}
    trade_counter = {product: 0 for product in POSITION_LIMITS.keys()}
    
    # Tracks if basket fair values have been computed this round
    fair_values_computed = False
    
    # NEW: Track price trends
    price_trends = {product: 0 for product in POSITION_LIMITS.keys()}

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

class SignalStrategy(Strategy):
    def __init__(self, symbol: Symbol, limit: int) -> None:
        super().__init__(symbol, limit)

        self.signal = Signal.NEUTRAL

    @abstractmethod
    def get_signal(self, state: TradingState) -> Signal | None:
        raise NotImplementedError()

    def act(self, state: TradingState) -> None:
        """
        Given a new signal, this method adjusts the position accordingly.
        If the signal is NEUTRAL, it will liquidate any existing position.
        If the signal is SHORT, it will sell shares until the position is -limit.
        If the signal is LONG, it will buy shares until the position is limit.
        """
        new_signal = self.get_signal(state)
        if new_signal is not None:
            self.signal = new_signal

        position = state.position.get(self.symbol, 0)
        order_depth = state.order_depths[self.symbol]

        if self.signal == Signal.NEUTRAL:
            if position < 0:
                self.buy(self.get_buy_price(order_depth), -position)
            elif position > 0:
                self.sell(self.get_sell_price(order_depth), position)
        elif self.signal == Signal.SHORT:
            self.sell(self.get_sell_price(order_depth), self.limit + position)
        elif self.signal == Signal.LONG:
            self.buy(self.get_buy_price(order_depth), self.limit - position)

    def get_buy_price(self, order_depth: OrderDepth) -> int:
        return min(order_depth.sell_orders.keys())

    def get_sell_price(self, order_depth: OrderDepth) -> int:
        return max(order_depth.buy_orders.keys())

    def save(self) -> JSON:
        return self.signal.value

    def load(self, data: JSON) -> None:
        self.signal = Signal(data)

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
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True) # most expensive prices are the most affordable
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
        self.window_sq = deque()
        self.window_sq_size = 10

        self.window_mr = deque()
        self.window_mr_size = 10

        self.has_bought_a_lot = False
        self.has_sold_a_lot = False

    def long_trend_coef(self, long_term_window: deque[int]) -> int:
            # Coefficient should be between -100 to 100,
            # -100 to -50 depicting solid downward trend -> sell
            # 100 to 50 depicting solid upward trend -> buy

            if len(long_term_window) < 2:
                return 0

            # Simple but effective approach: calculate percentage change from first to last
            first_price = long_term_window[0]
            last_price = long_term_window[-1]

            # Basic trend percentage
            percent_change = (last_price / first_price - 1) * 100

            # Dampen the effect to avoid hitting max values so easily
            # Scale factor of 3 means a 33% price change will hit max
            scale_factor = 3
            coef = percent_change * scale_factor

            # Add a small volatility adjustment for more sensitivity
            if len(long_term_window) > 2:
                # Get price changes
                changes = [(long_term_window[i] / long_term_window[i-1] - 1) * 100
                        for i in range(1, len(long_term_window))]
                # Reduce coefficient when volatility is high
                volatility = stdev(changes)
                coef *= (1 / (1 + volatility/10))

            # Clamp the coefficient between -100 and 100
            return coef

    def short_trend_coef(self, short_term_window: deque[int]) -> int:
        """
        Calculates a coefficient indicating short-term market trend direction and strength.
        Returns a value between -100 (strong downward trend) and 100 (strong upward trend).

        Simplified version that focuses on recent price movements and their direction.
        """
        if len(short_term_window) < 2:
            return 0

        # Calculate simple price changes
        price_changes = [short_term_window[i] - short_term_window[i-1]
                        for i in range(1, len(short_term_window))]

        # Focus on recent changes with simple weighting
        # More recent changes get higher weights
        total_weight = 0
        weighted_sum = 0
        for i, change in enumerate(price_changes):
            weight = i + 1  # Linear weight increase
            weighted_sum += change * weight
            total_weight += weight

        # Calculate basic trend direction and strength
        trend = weighted_sum / total_weight if total_weight > 0 else 0

        # Scale to get a value between -100 and 100
        # Multiply by 20 to amplify small changes
        coef = trend * 20

        # Limit to range [-100, 100]
        return coef

    def update_long_window(self, state: TradingState) -> None:
        if state.timestamp - self.lg_time > self.lg_size:
            self.lg_time = state.timestamp
            self.lg_window.append(self.get_true_value(state))

    def update_short_window(self, state: TradingState) -> None:
        if state.timestamp - self.sh_time > self.sh_size:
            self.sh_time = state.timestamp
            self.sh_window.append(self.get_true_value(state))

    def get_true_value(self, state: TradingState) -> int:
        try:
            order_depth = state.order_depths[self.symbol]

            # Check if we have both buy and sell orders
            if not order_depth.buy_orders or not order_depth.sell_orders:
                # Fall back to last valid price if available
                if len(self.window) > 0 and isinstance(self.window[-1], (int, float)):
                    return self.window[-1]
                # Otherwise use a default price
                return 2000  # Default price based on your window values

            # Get the mid price safely
            buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
            sell_orders = sorted(order_depth.sell_orders.items())

            popular_buy_price = max(buy_orders, key=lambda tup: tup[1])[0]
            popular_sell_price = min(sell_orders, key=lambda tup: tup[1])[0]

            return round((popular_buy_price + popular_sell_price) / 2)
        except Exception as e:
            # Log the error
            logger.print(f"Error in get_true_value: {e}")

            # Return last valid price or default
            if len(self.window) > 0 and isinstance(self.window[-1], (int, float)):
                return self.window[-1]
            return 2000  # Default price

    def liquidate_position(self, state: TradingState) -> None:
        """
        Liquidates all existing positions to bring the position to zero.
        Uses market orders to ensure immediate execution.
        """
        position = state.position.get(self.symbol, 0)

        if position == 0:
            return

        order_depth = state.order_depths[self.symbol]

        if position > 0:
            sell_orders = sorted(order_depth.buy_orders.items(), reverse=True)  # Best prices first
            remaining = position

            for price, volume in sell_orders:
                if remaining <= 0:
                    break

                quantity = min(remaining, volume)
                self.sell(price, quantity)
                remaining -= quantity

            if remaining > 0 and sell_orders:
                self.sell(sell_orders[-1][0] - 1, remaining)

        elif position < 0:
            buy_orders = sorted(order_depth.sell_orders.items())  # Best prices first
            remaining = -position  # Convert to positive quantity

            for price, volume in buy_orders:
                if remaining <= 0:
                    break

                quantity = min(remaining, abs(volume))
                self.buy(price, quantity)
                remaining -= quantity

            if remaining > 0 and buy_orders:
                self.buy(buy_orders[-1][0] + 1, remaining)

    def buy_bias(self, state: TradingState, buy_coef: float) -> None:
        order_depth = state.order_depths[self.symbol]
        buy_orders = sorted(order_depth.sell_orders.items())  # Best prices first
        position = state.position.get(self.symbol, 0)

        max_to_buy = self.limit - position
        to_buy = int(max_to_buy * buy_coef)

        if to_buy <= 0:
            return

        mid_price = self.get_mid_price(state, self.symbol)

        # Buy from the order book first at favorable prices
        remaining = to_buy
        for price, volume in buy_orders:
            if remaining <= 0:
                break

            # # Only buy if the price is reasonable (at or below mid price)
            if price <= mid_price:
                quantity = min(remaining, abs(volume))
                self.buy(price, quantity)
                remaining -= quantity

        # If we still have remaining quantity to buy and there are sell orders,
        # place a limit order slightly above the best ask
        if remaining > 0 and buy_orders:
            best_ask = buy_orders[0][0]
            # Place order slightly above best ask to increase chance of execution
            self.buy(best_ask + 1, remaining)

    def sell_bias(self, state: TradingState, sell_coef: float) -> None:
        order_depth = state.order_depths[self.symbol]
        sell_orders = sorted(order_depth.buy_orders.items(), reverse=True)  # Best prices first
        position = state.position.get(self.symbol, 0)

        max_to_sell = self.limit + position
        to_sell = int(max_to_sell * sell_coef)

        if to_sell <= 0:
            return

        mid_price = self.get_mid_price(state, self.symbol)

        remaining = to_sell
        for price, volume in sell_orders:
            if remaining <= 0:
                break

            if price >= mid_price:
                quantity = min(remaining, abs(volume))
                self.sell(price, quantity)
                remaining -= quantity

        if remaining > 0 and sell_orders:
            best_bid = sell_orders[0][0]
            self.sell(best_bid - 1, remaining)

    def market_making(self, state: TradingState) -> None:
        order_depth = state.order_depths[self.symbol]
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        self.window_mr.append(abs(position) == self.limit)
        if len(self.window_mr) > self.window_mr_size:
            self.window_mr.popleft()

        soft_liquidate = len(self.window_mr) == self.window_mr_size and sum(self.window_mr) >= self.window_mr_size / 2 and self.window_mr[-1]
        hard_liquidate = len(self.window_mr) == self.window_mr_size and all(self.window_mr)

        true_value = self.get_true_value(state)
        max_buy_price = true_value - 2 if position > self.limit * 0.5 else true_value - 1
        min_sell_price = true_value if position < self.limit * -0.5 else true_value + 1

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
            self.sell(true_value + 1, quantity)  # Reduced premium to ensure execution
            to_sell -= quantity

        if to_sell > 0:
            popular_sell_price = min(sell_orders, key=lambda tup: tup[1])[0]
            price = max(min_sell_price, popular_sell_price - 1)
            self.sell(price, to_sell)

        for price, volume in sell_orders:
            if to_buy > 0 and price <= max_buy_price:
                quantity = min(to_buy, -volume)
                self.buy(price, quantity)
                to_buy -= quantity

        if to_buy > 0 and hard_liquidate:
            quantity = to_buy // 3
            self.buy(true_value - 1, quantity)
            to_buy -= quantity

        if to_buy > 0 and soft_liquidate:
            quantity = to_buy // 3
            self.buy(true_value - 3, quantity)
            to_buy -= quantity

        if to_buy > 0:
            popular_buy_price = max(buy_orders, key=lambda tup: tup[1])[0]
            price = min(max_buy_price, popular_buy_price)
            self.buy(price, to_buy)

    def act(self, state: TradingState) -> None:
        # self.update_long_window(state)
        # self.update_short_window(state)

        true_value = self.get_true_value(state)

        order_depth = state.order_depths[self.symbol]
        # buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        # sell_orders = sorted(order_depth.sell_orders.items())

        position = state.position.get(self.symbol, 0)
        # to_buy = self.limit - position
        # to_sell = self.limit + position

        if len(self.window_sq) == 10:
            self.window_sq.popleft()
        self.window_sq.append(true_value)

        if len(self.window_sq) < 10:
            return

        avg = mean(self.window_sq)
        # logger.print(f"avg: {avg}")
        # logger.print(f"window: {self.window_sq}")

        # Very strong fluctuations
        if self.window_sq[-1] - avg > 3 and self.has_bought_a_lot:  # Fixed: should be < -10 to detect downtrend
            self.liquidate_position(state)   # Buy with maximum bias when price is falling
            self.has_bought_a_lot = False
            return

        if self.window_sq[-1] - avg < -3 and self.has_sold_a_lot:  # Fixed: should be < -10 to detect downtrend
            self.liquidate_position(state)   # Buy with maximum bias when price is falling
            self.has_sold_a_lot = False
            return

        if self.window_sq[-1] - avg > 30:
            self.has_sold_a_lot = True
            self.sell_bias(state, 1)  # Sell with maximum bias when price is rising
            return

        if self.window_sq[-1] - avg < -30:  # Fixed: should be < -10 to detect downtrend
            self.buy_bias(state, 1)   # Buy with maximum bias when price is falling
            return

        if self.window_sq[-1] - avg <= 3 and self.window_sq[-1] - avg >= -3:
            self.market_making(state)

    def save(self) -> JSON:
        return {
            "window_sq": list(self.window_sq),
            "window_mr": list(self.window_mr),
            "has_bought_a_lot": self.has_bought_a_lot,
            "has_sold_a_lot": self.has_sold_a_lot
        }

    def load(self, data: JSON) -> None:
        if data:
            if "window_sq" in data:
                self.window_sq = deque(data["window_sq"], maxlen=self.window_sq_size)
            if "window_mr" in data:
                self.window_mr = deque(data["window_mr"], maxlen=self.window_mr_size)
            if "has_bought_a_lot" in data:
                self.has_bought_a_lot = data["has_bought_a_lot"]
            if "has_sold_a_lot" in data:
                self.has_sold_a_lot = data["has_sold_a_lot"]

class SquidStrategySM(Strategy):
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

class JamsStrategy(Strategy):
    '''
        Important notes: 
        - Spread is always low, varies between 1 and 2  
        - Sell and buy volumes equal all the time
        - Save the previous intended behaviour. For example, if you wanted to liquidate, but liquidated small portion on this particular timestamp, save it into a state, so that it would liquidated after a while
    '''

    def __init__(self, symbol: Symbol, limit: int) -> None:
        super().__init__(symbol, limit)
        self.jams = { "max_price": 6683, "min_price": 6498, "R": 185 }
        self.short_metrics = { "window": deque(maxlen=5), "time": 100, "last_timestamp": 0, "size": 10, "abs_trend_coef": 0, "stdev": 0, "mean": 0 }
        self.long_metrics = { "window": deque(maxlen=20), "time": 500, "last_timestamp": 0, "size": 10, "abs_trend_coef": 0, "stdev": 0, "mean": 0 }

        self.sell_amount = 1
        self.short_mode = "ARBITRAGE"

    def get_mid_price(self, state: TradingState) -> int:
        order_depth = state.order_depths[self.symbol]
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())

        popular_buy_price = max(buy_orders, key=lambda tup: tup[1])[0]
        popular_sell_price = min(sell_orders, key=lambda tup: tup[1])[0]

        return round((popular_buy_price + popular_sell_price) / 2)

    def update_long_window(self, state: TradingState) -> None:
        if state.timestamp - self.long_metrics["last_timestamp"] > self.long_metrics["time"]:
            self.long_metrics["last_timestamp"] = state.timestamp
            self.long_metrics["window"].append(self.get_mid_price(state))
        
    def update_short_window(self, state: TradingState) -> None:
        if state.timestamp - self.short_metrics["last_timestamp"] > self.short_metrics["time"]:
            self.short_metrics["last_timestamp"] = state.timestamp
            self.short_metrics["window"].append(self.get_mid_price(state))

    def active_buy(self, sell_orders: list[tuple[int, int]], position: int) -> None:
        max_buy_available = self.limit - position

        if max_buy_available <= 0:
            return

        for price, volume in sell_orders:
            if max_buy_available <= 0:
                break  # Exit loop if no further capacity exists.
            quantity = min(max_buy_available, self.buy_amount)
            self.buy(price, quantity)
            max_buy_available -= quantity  # Decrement remaining capacity.

        logger.print(f"Remaining buy capacity: {max_buy_available}")

    def active_sell(self, buy_orders: list[tuple[int, int]], position: int) -> None:
        max_sell_available = self.limit + position

        if max_sell_available <= 0:
            return

        for price, volume in buy_orders:
            if max_sell_available <= 0:
                break  # Exit loop if no further capacity exists.
            order_volume = abs(volume)
            quantity = min(max_sell_available, self.sell_amount)
            self.sell(price, quantity)
            max_sell_available -= quantity  # Decrement remaining capacity.

        logger.print(f"Remaining sell capacity: {max_sell_available}")
    
    def act(self, state: TradingState) -> None:
        self.update_long_window(state)
        self.update_short_window(state)

        if len(self.long_metrics["window"]) < 2:
            return

        order_depth = state.order_depths[self.symbol]
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)  # Highest bids first
        sell_orders = sorted(order_depth.sell_orders.items())  # Lowest asks first

        position = state.position.get(self.symbol, 0)
        available_to_buy = self.limit - position
        available_to_sell = self.limit + position

        best_buy_price, best_buy_volume = buy_orders[0]
        best_sell_price, best_sell_volume = sell_orders[0]

        self.execute_arbitrage(state, buy_orders, sell_orders)

    def execute_arbitrage(self, state: TradingState, buy_orders: list[tuple[int, int]], sell_orders: list[tuple[int, int]]) -> None:
        # Determine current position and available quantities for trading.
        position = state.position.get(self.symbol, 0)
        available_to_buy = self.limit - position          # How many more can be bought without exceeding the limit?
        available_to_sell = self.limit + position         # How many more can be sold (possibly going short) without breaching the limit?
        
        # Extract best available prices and volumes
        best_bid, best_ask = buy_orders[0][0], sell_orders[0][0]
        best_bid_volume, best_ask_volume = abs(buy_orders[0][1]), abs(sell_orders[0][1])
        
        # Define a threshold to determine significant deviation from the mean.
        threshold = 2

        # Sell when the best bid price is significantly above the mean.
        if best_bid > self.long_metrics["mean"] + threshold and available_to_sell > 0:
            sell_quantity = min(available_to_sell, best_bid_volume)
            if sell_quantity > 0:
                self.sell(best_bid, sell_quantity)
        
        # Buy when the best ask price is significantly below the mean.
        elif best_ask < self.long_metrics["mean"] - threshold and available_to_buy > 0:
            buy_quantity = min(available_to_buy, best_ask_volume)
            if buy_quantity > 0:
                self.buy(best_ask, buy_quantity)

    def get_signal(self, state: TradingState) -> Signal | None:
        self.update_long_window(state)
        self.update_short_window(state)

        if len(self.long_metrics["window"]) < 2:
            return

        cur_short_metrics = {
            "mean": mean(self.short_metrics["window"]),
            "stdev": stdev(self.short_metrics["window"]),
            "abs_trend_coef": (self.short_metrics["window"][-1] - self.short_metrics["window"][0]) / self.jams["R"]
        }

        cur_long_metrics = {
            "mean": mean(self.long_metrics["window"]),
            "stdev": stdev(self.long_metrics["window"]),
            "abs_trend_coef": (self.long_metrics["window"][-1] - self.long_metrics["window"][0]) / self.jams["R"]
        }

        # logger.print(f"short window: {self.short_metrics['window']}")
        # logger.print(f"short trend prevalent: {self.short_trend_prevalent}")
        # logger.print(f"prev mode: {self.prev_mode}")
        # logger.print(f"prev trend prevalent: {self.prev_trend_prevalent}")

        # Post processing, rewriting a state
        self.short_metrics["abs_trend_coef"] = cur_short_metrics["abs_trend_coef"]
        self.short_metrics["stdev"] = cur_short_metrics["stdev"]
        self.short_metrics["mean"] = cur_short_metrics["mean"]

        self.long_metrics["abs_trend_coef"] = cur_long_metrics["abs_trend_coef"]
        self.long_metrics["stdev"] = cur_long_metrics["stdev"]
        self.long_metrics["mean"] = cur_long_metrics["mean"]
        
        if self.short_metrics["abs_trend_coef"] > 0.06:
            self.short_mode = "RAPID_UP"
        elif self.short_metrics["abs_trend_coef"] < -0.06:
            self.short_mode = "RAPID_DOWN"
        elif self.short_metrics["abs_trend_coef"] > 0.02:
            self.short_mode = "STEADY_UP"
        elif self.short_metrics["abs_trend_coef"] < -0.02:
            self.short_mode = "STEADY_DOWN"
        else:
            self.short_mode = "ARBITRAGE"
        
        # Convert short_mode to Signal
        if self.short_mode == "RAPID_UP":
            # Fast upward trend - go long
            return Signal.LONG
        elif self.short_mode == "RAPID_DOWN":
            # Fast downward trend - go short
            return Signal.SHORT
        elif self.short_mode == "STEADY_UP":
            # Check if we have multiple STEADY_UP patterns in the short window
            if len(self.short_metrics["window"]) >= 3 and all(self.short_metrics["window"][i] < self.short_metrics["window"][i+1] for i in range(len(self.short_metrics["window"])-1)):
                return Signal.LONG
        elif self.short_mode == "STEADY_DOWN":
            # Check if we have multiple STEADY_DOWN patterns in the short window
            if len(self.short_metrics["window"]) >= 3 and all(self.short_metrics["window"][i] > self.short_metrics["window"][i+1] for i in range(len(self.short_metrics["window"])-1)):
                return Signal.SHORT
        
        # Default to NEUTRAL if no strong signals detected
        return Signal.NEUTRAL
        
class DjembesStrategy(SignalStrategy):
    def get_signal(self, state: TradingState) -> Signal | None:
        trades = state.market_trades.get(self.symbol, [])
        trades = [t for t in trades if t.timestamp == state.timestamp - 100]

        if any(t.buyer in RIHIANNAS and t.seller == "Vinnie" for t in trades):
            return Signal.LONG

        if any(t.buyer == "Vinnie" and t.seller in RIHIANNAS for t in trades):
            return Signal.SHORT

class PicnicBasket_1_Strategy(Strategy, SharedContextForBasket1):
    def __init__(self, symbol: Symbol, limit: int) -> None:
        Strategy.__init__(self, symbol, limit)  # Initialize Strategy class
        SharedContextForBasket1.__init__(self)  # Initialize SharedContextForBasket1 class
        
        # Thresholds for trading - imported from r2x8.py
        self.BASKET1_BUY_THRESHOLD = -0.01   # More aggressive buying for Basket1
        self.BASKET1_SELL_THRESHOLD = 0.008  # More aggressive selling for Basket1

        self.trade_counter = 0
    
    def update_price_history(self, state):
        """Update price history for all products"""
        for product, depth in state.order_depths.items():
            # Make sure the product exists in our price history dictionary
            if product not in self.price_history:
                self.price_history[product] = []
                
            best_prices = self.get_best_prices(depth)
            if None not in best_prices:
                best_bid, best_ask = best_prices
                mid_price = (best_bid + best_ask) / 2
                
                # Add to product history
                self.price_history[product].append(mid_price)
                if len(self.price_history[product]) > 100:
                    self.price_history[product].pop(0)
                
                # Store last mid price
                self.last_midprices[product] = mid_price
                
                # Update price trend (NEW)
                if len(self.price_history[product]) > 15:
                    recent_avg = np.mean(self.price_history[product][-5:])
                    older_avg = np.mean(self.price_history[product][-15:-5])
                    self.price_trends[product] = recent_avg - older_avg
        
        # Update basket spread history if both baskets have prices
        if "PICNIC_BASKET1" in self.last_midprices and "PICNIC_BASKET2" in self.last_midprices:
            spread = self.last_midprices["PICNIC_BASKET1"] - self.last_midprices["PICNIC_BASKET2"]
            self.basket_spread_history.append(spread)
            if len(self.basket_spread_history) > 50:
                self.basket_spread_history.pop(0)
    
    def calculate_fair_values(self, state):
        components = {}
        fair_values = {}
        
        # Get component prices directly from market when available
        for product in ["CROISSANTS", "JAMS", "DJEMBES"]:
            if product in state.order_depths:
                best_prices = self.get_best_prices(state.order_depths[product])
                if None not in best_prices:
                    best_bid, best_ask = best_prices

                    best_bid_vol = abs(state.order_depths[product].buy_orders[best_bid])
                    best_ask_vol = abs(state.order_depths[product].sell_orders[best_ask])
                    total_volume = best_bid_vol + best_ask_vol
                
                if total_volume > 0:
                    vwap_mid = (best_bid * best_ask_vol + best_ask * best_bid_vol) / total_volume
                    components[product] = vwap_mid
                else:
                        components[product] = (best_bid + best_ask) / 2
        
        # Fall back to history if any component is missing
        for product in ["CROISSANTS", "JAMS", "DJEMBES"]:
            if product not in components and product in self.price_history and len(self.price_history[product]) > 0:
                price_history = np.array(self.price_history[product])
                # Use weighted recent prices for improved fair value calculation (NEW)
                if len(price_history) > 30:
                    # Give more weight to recent prices if in a trend
                    if abs(self.price_trends[product]) > 0.1:
                        # Trending - use more recent prices
                        weights = np.exp(np.linspace(0,1,30))
                        weights = weights / sum(weights)
                        recent_history = price_history[-30:]
                        components[product] = np.sum(recent_history * weights)
                    else:
                        # Not trending - use median for stability
                        components[product] = np.median(self.price_history[product][-20:])
                else:
                    # Not enough history - use median
                    components[product] = np.median(self.price_history[product])
        
        # Calculate basket fair values only if we have all component prices
        if all(product in components for product in ["CROISSANTS", "JAMS", "DJEMBES"]):
            # Calculate Basket1 value (6 CROISSANTS + 3 JAMS + 1 DJEMBES)
            fair_values["PICNIC_BASKET1"] = (
                6 * components["CROISSANTS"] + 
                3 * components["JAMS"] + 
                1 * components["DJEMBES"]
            )
            
            # Calculate Basket2 value (4 CROISSANTS + 2 JAMS)
            fair_values["PICNIC_BASKET2"] = (
                4 * components["CROISSANTS"] + 
                2 * components["JAMS"]
            )
            
            # Also store component fair values
            fair_values.update(components)
            
            self.fair_values = fair_values
            self.fair_values_computed = True
        else:
            self.fair_values_computed = False
        
        return fair_values

    def get_best_prices(self, order_depth):
        """Helper to extract best bid and ask from order depth"""
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return None, None
            
        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        return best_bid, best_ask

    def get_swmid(self, order_depth) -> float:
        """Calculate the volume-weighted mid price"""
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return None
            
        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        best_bid_vol = abs(order_depth.buy_orders[best_bid])
        best_ask_vol = abs(order_depth.sell_orders[best_ask])
        
        # Return the volume-weighted mid price
        return (best_bid * best_ask_vol + best_ask * best_bid_vol) / (
            best_bid_vol + best_ask_vol
        )

    def get_synthetic_basket1_order_depth(self, state) -> OrderDepth:
        """Create synthetic order depth for basket1 from its components"""
        # Constants for basket composition
        CROISSANT_PER_BASKET1 = 6
        JAM_PER_BASKET1 = 3
        DJEMBE_PER_BASKET1 = 1
        
        # Initialize the synthetic basket order depth
        synthetic_order_depth = OrderDepth()
        
        # Get order depths for each component
        order_depths = state.order_depths
        
        # Check if all components are available
        if not all(product in order_depths for product in ["CROISSANTS", "JAMS", "DJEMBES"]):
            return synthetic_order_depth
        
        # Calculate the best bid and ask for each component
        CROISSANT_best_bid = (
            max(order_depths["CROISSANTS"].buy_orders.keys())
            if order_depths["CROISSANTS"].buy_orders
            else 0
        )
        CROISSANT_best_ask = (
            min(order_depths["CROISSANTS"].sell_orders.keys())
            if order_depths["CROISSANTS"].sell_orders
            else float("inf")
        )
        JAM_best_bid = (
            max(order_depths["JAMS"].buy_orders.keys())
            if order_depths["JAMS"].buy_orders
            else 0
        )
        JAM_best_ask = (
            min(order_depths["JAMS"].sell_orders.keys())
            if order_depths["JAMS"].sell_orders
            else float("inf")
        )
        DJEMBE_best_bid = (
            max(order_depths["DJEMBES"].buy_orders.keys())
            if order_depths["DJEMBES"].buy_orders
            else 0
        )
        DJEMBE_best_ask = (
            min(order_depths["DJEMBES"].sell_orders.keys())
            if order_depths["DJEMBES"].sell_orders
            else float("inf")
        )
        
        # Calculate the implied bid and ask for the synthetic basket
        implied_bid = (
            CROISSANT_best_bid * CROISSANT_PER_BASKET1
            + JAM_best_bid * JAM_PER_BASKET1
            + DJEMBE_best_bid * DJEMBE_PER_BASKET1
        )
        implied_ask = (
            CROISSANT_best_ask * CROISSANT_PER_BASKET1
            + JAM_best_ask * JAM_PER_BASKET1
            + DJEMBE_best_ask * DJEMBE_PER_BASKET1
        )
        
        # Calculate the maximum number of synthetic baskets available at the implied bid and ask
        if implied_bid > 0 and CROISSANT_best_bid > 0 and JAM_best_bid > 0 and DJEMBE_best_bid > 0:
            CROISSANT_bid_volume = abs(order_depths["CROISSANTS"].buy_orders[CROISSANT_best_bid]) // CROISSANT_PER_BASKET1
            JAM_bid_volume = abs(order_depths["JAMS"].buy_orders[JAM_best_bid]) // JAM_PER_BASKET1
            DJEMBE_bid_volume = abs(order_depths["DJEMBES"].buy_orders[DJEMBE_best_bid]) // DJEMBE_PER_BASKET1
            implied_bid_volume = min(CROISSANT_bid_volume, JAM_bid_volume, DJEMBE_bid_volume)
            
            if implied_bid_volume > 0:
                synthetic_order_depth.buy_orders[implied_bid] = implied_bid_volume
        
        if implied_ask < float("inf") and CROISSANT_best_ask < float("inf") and JAM_best_ask < float("inf") and DJEMBE_best_ask < float("inf"):
            CROISSANT_ask_volume = abs(order_depths["CROISSANTS"].sell_orders[CROISSANT_best_ask]) // CROISSANT_PER_BASKET1
            JAM_ask_volume = abs(order_depths["JAMS"].sell_orders[JAM_best_ask]) // JAM_PER_BASKET1
            DJEMBE_ask_volume = abs(order_depths["DJEMBES"].sell_orders[DJEMBE_best_ask]) // DJEMBE_PER_BASKET1
            implied_ask_volume = min(CROISSANT_ask_volume, JAM_ask_volume, DJEMBE_ask_volume)
            
            if implied_ask_volume > 0:
                synthetic_order_depth.sell_orders[implied_ask] = -implied_ask_volume
        
        return synthetic_order_depth

    def execute_basket1_spread_orders(self, target_position, basket_position, state):
        """Execute spread orders between basket1 and synthetic basket1"""
        if target_position == basket_position:
            return None
        
        target_quantity = abs(target_position - basket_position)
        order_depths = state.order_depths
        basket_order_depth = order_depths["PICNIC_BASKET1"]
        synthetic_order_depth = self.get_synthetic_basket1_order_depth(state)
        
        if target_position > basket_position:
            basket_ask_price = min(basket_order_depth.sell_orders.keys())
            basket_ask_volume = abs(basket_order_depth.sell_orders[basket_ask_price])
            
            synthetic_bid_price = max(synthetic_order_depth.buy_orders.keys())
            synthetic_bid_volume = abs(synthetic_order_depth.buy_orders[synthetic_bid_price])
            
            orderbook_volume = min(basket_ask_volume, synthetic_bid_volume)
            execute_volume = min(orderbook_volume, target_quantity)
            
            self.buy(basket_ask_price, execute_volume)
        
        else:
            basket_bid_price = max(basket_order_depth.buy_orders.keys())
            basket_bid_volume = abs(basket_order_depth.buy_orders[basket_bid_price])
            
            synthetic_ask_price = min(synthetic_order_depth.sell_orders.keys())
            synthetic_ask_volume = abs(synthetic_order_depth.sell_orders[synthetic_ask_price])
            
            orderbook_volume = min(basket_bid_volume, synthetic_ask_volume)
            execute_volume = min(orderbook_volume, target_quantity)
            
            self.sell(basket_bid_price, execute_volume)

    def trade_basket1(self, state): 
        depth = state.order_depths["PICNIC_BASKET1"]
        position = state.position.get("PICNIC_BASKET1", 0)
        
        best_prices = self.get_best_prices(depth)
        if None in best_prices:
            return []
        
        best_bid, best_ask = best_prices
        mid_price = (best_bid + best_ask) / 2
        spread = best_ask - best_bid
        
        # Skip if spread is too tight
        if spread < 2:
            return []
        
        # Get available capacity
        long_capacity = self.POSITION_LIMITS["PICNIC_BASKET1"] - position
        short_capacity = self.POSITION_LIMITS["PICNIC_BASKET1"] + position
        
        # Skip if we're at position limits
        if long_capacity <= 0 and short_capacity <= 0:
            return []
        
        # Get fair value
        fair_value = self.fair_values.get("PICNIC_BASKET1")
        if fair_value is None:
            return []
        
        # Calculate mispricing percentage
        mispricing = (mid_price / fair_value) - 1
        
        # STRATEGY 1: Enhanced value-based trading for BASKET1
        if mispricing < self.BASKET1_BUY_THRESHOLD and long_capacity > 0:
            # Basket1 undervalued - BUY more aggressively
            intensity = min(3, max(1, abs(mispricing) * 100))
            size = min(self.MAX_ORDER_SIZES["PICNIC_BASKET1"] * intensity // 2, long_capacity)
            size = max(1, size)
            self.buy(best_ask, size)
            # orders.append(Order("PICNIC_BASKET1", best_ask, size))
            self.trade_counter += 1
            
        elif mispricing > self.BASKET1_SELL_THRESHOLD and short_capacity > 0:
            # Basket1 overvalued - SELL
            intensity = min(3, max(1, abs(mispricing) * 100))
            size = min(self.MAX_ORDER_SIZES["PICNIC_BASKET1"] * intensity // 2, short_capacity)
            size = max(1, size)
            self.sell(best_bid, abs(size))
            # orders.append(Order("PICNIC_BASKET1", best_bid, -size))
            self.trade_counter += 1
        
        # STRATEGY 2: Market Making for BASKET1 (keep this since BASKET1 is profitable)
        elif -0.005 <= mispricing <= 0.005 and spread >= 3:
            # Calculate our order prices
            our_bid = best_bid + 1
            our_ask = best_ask - 1
            
            # Ensure no crossed market
            if our_bid >= our_ask:
                return []
            
            # Position-aware sizing for market making
            if position < 0:
                # Short bias - buy more aggressively
                buy_size = min(self.MAX_ORDER_SIZES["PICNIC_BASKET1"], long_capacity)
                sell_size = max(1, self.MAX_ORDER_SIZES["PICNIC_BASKET1"] // 2)
            elif position > 0:
                # Long bias - sell more aggressively
                buy_size = max(1, self.MAX_ORDER_SIZES["PICNIC_BASKET1"] // 2)
                sell_size = min(self.MAX_ORDER_SIZES["PICNIC_BASKET1"], short_capacity)
            else:
                # Neutral - equal sizing
                buy_size = sell_size = self.MAX_ORDER_SIZES["PICNIC_BASKET1"]
            
            # Ensure we have capacity
            buy_size = min(buy_size, long_capacity)
            sell_size = min(sell_size, short_capacity)
            
            # Add orders if we have capacity
            if buy_size > 0:
                self.buy(our_bid, buy_size)
                # orders.append(Order("PICNIC_BASKET1", our_bid, buy_size))
                self.trade_counter += 1
            
            if sell_size > 0:
                self.sell(our_ask, sell_size)
                # orders.append(Order("PICNIC_BASKET1", our_ask, -sell_size))
                self.trade_counter += 1

    def basket1_pair_trading(self, state):
        """Pair trading between basket1 and synthetic basket1"""
        # Add required parameters if not exists
        if not hasattr(self, "basket1_spread_data"):
            self.basket1_spread_data = {
                "spread_history": [],
                "prev_zscore": 0,
                "default_spread_mean": 48.76243,  # Adjust based on historical data
                "zscore_threshold": 4.4,   # Z-score threshold for trading
                "spread_std_window": 50,   # Window for standard deviation calculation
                "target_position": 48        # Target position when trading
            }
        
        if "PICNIC_BASKET1" not in state.order_depths:
            return {}
        
        # Get current positions
        basket_position = state.position.get("PICNIC_BASKET1", 0)
        
        # Calculate spreads
        basket_order_depth = state.order_depths["PICNIC_BASKET1"]
        synthetic_order_depth = self.get_synthetic_basket1_order_depth(state)
        
        # Check if valid order depths are available
        if not basket_order_depth.buy_orders or not basket_order_depth.sell_orders:
            return {}
        if not synthetic_order_depth.buy_orders or not synthetic_order_depth.sell_orders:
            return {}
        
        # Calculate volume-weighted mid prices
        basket_swmid = self.get_swmid(basket_order_depth)
        synthetic_swmid = self.get_swmid(synthetic_order_depth)
        
        if basket_swmid is None or synthetic_swmid is None:
            return {}
        
        # Calculate the spread and update history
        spread = basket_swmid - synthetic_swmid
        self.basket1_spread_data["spread_history"].append(spread)
        
        # Wait until we have enough data
        if len(self.basket1_spread_data["spread_history"]) < self.basket1_spread_data["spread_std_window"]:
            return {}
        elif len(self.basket1_spread_data["spread_history"]) > self.basket1_spread_data["spread_std_window"]:
            self.basket1_spread_data["spread_history"].pop(0)
        
        # Calculate spread statistics
        spread_std = np.std(self.basket1_spread_data["spread_history"])
        
        # Calculate z-score
        zscore = (spread - self.basket1_spread_data["default_spread_mean"]) / max(spread_std, 0.1)
        
        # Initialize orders dictionary
        orders = {}
        
        # Trading logic based on z-score
        if zscore >= self.basket1_spread_data["zscore_threshold"]:
            # Spread is too wide: short basket1, buy components
            if basket_position != -self.basket1_spread_data["target_position"]:
                result = self.execute_basket1_spread_orders(
                    -self.basket1_spread_data["target_position"],
                    basket_position,
                    state
                )
                if result:
                    orders.update(result)
        
        elif zscore <= -self.basket1_spread_data["zscore_threshold"]:
            # Spread is too narrow: buy basket1, short components
            if basket_position != self.basket1_spread_data["target_position"]:
                result = self.execute_basket1_spread_orders(
                    self.basket1_spread_data["target_position"],
                    basket_position,
                    state
                )
                if result:
                    orders.update(result)
        
        # Update previous z-score
        self.basket1_spread_data["prev_zscore"] = zscore
        
        return orders

    def act(self, state):
        # basket1_pair_orders = self.basket1_pair_trading(state)
        # if basket1_pair_orders:
        #     all_orders.update(basket1_pair_orders)
        
        self.basket1_pair_trading(state)
        self.trade_basket1(state)
        # basket1_orders = self.trade_basket1(state)
        # if basket1_orders:
        #     all_orders["PICNIC_BASKET1"] = basket1_orders
        

    # def get_signal(self, state: TradingState) -> Signal | None:
        # Update price history and calculate fair values
        self.update_price_history(state)
        self.calculate_fair_values(state)
        
        if any(symbol not in state.order_depths for symbol in ["CROISSANTS", "JAMS", "DJEMBES", "PICNIC_BASKET1"]):
            return

        # Get traditional values
        croissants = self.get_mid_price(state, "CROISSANTS")
        jams = self.get_mid_price(state, "JAMS")
        djembes = self.get_mid_price(state, "DJEMBES")
        
        # Check if we have fair values calculated
        if "PICNIC_BASKET1" in self.fair_values and self.symbol == "PICNIC_BASKET1":
            fair_value = self.fair_values["PICNIC_BASKET1"]
            
            # Get the current market price for PICNIC_BASKET1
            depth = state.order_depths["PICNIC_BASKET1"]
            if not depth.buy_orders or not depth.sell_orders:
                return
                
            best_bid = max(depth.buy_orders.keys())
            best_ask = min(depth.sell_orders.keys())
            mid_price = (best_bid + best_ask) / 2
            
            # Calculate mispricing percentage
            mispricing = (mid_price / fair_value) - 1
            
            # Strategy 1: Value-based trading for BASKET1
            if mispricing < self.BASKET1_BUY_THRESHOLD:
                # Basket1 undervalued - BUY
                return Signal.LONG
            elif mispricing > self.BASKET1_SELL_THRESHOLD:
                # Basket1 overvalued - SELL
                return Signal.SHORT
                
            # If mispricing is within thresholds, fall back to traditional signals
        
        # Traditional approach using thresholds
        diff = 6 * croissants + 3 * jams + djembes

        long_threshold, short_threshold = {
            "CROISSANTS": (230, 355),
            "JAMS": (195, 485),
            "DJEMBES": (325, 370),
            "PICNIC_BASKET1": (290, 355),
        }[self.symbol]

        if diff < long_threshold:
            return Signal.LONG
        elif diff > short_threshold:
            return Signal.SHORT
            
        return Signal.NEUTRAL
        
    def save(self) -> JSON:
        return {
            "price_history": {k: list(v) for k, v in self.price_history.items()},
            "price_trends": self.price_trends,
            "fair_values": self.fair_values,
        }

    def load(self, data: JSON) -> None:
        if not data:
            return
            
        if "price_history" in data:
            self.price_history = {k: list(v) for k, v in data["price_history"].items()}
        if "price_trends" in data:
            self.price_trends = data["price_trends"]
        if "fair_values" in data:
            self.fair_values = data["fair_values"]
        if "signal" in data:
            self.signal = Signal(data["signal"])

class CroissantStrategy(Strategy):
    def __init__(self, symbol: Symbol, limit: int) -> None:
        super().__init__(symbol, limit)
        # Using a small window size to be more responsive to recent market changes
        self.window = deque(maxlen=10)
        
        # Track recent prices for simple statistics (extended for better trend analysis)
        self.price_history = deque(maxlen=30)
        
        # Track order book imbalances
        self.imbalance_history = deque(maxlen=10)
        
        # Spread control parameters
        self.min_spread = 1
        self.default_spread = 3
        
        # Position management
        self.liquidation_patience = 2  # Number of cycles to hold a max position before liquidating
        self.max_position_counter = 0  # Counter for how long we've been at max position
        
        # Inventory control
        self.inventory_target = 0  # Neutral target
        self.inventory_aversion = 0.6  # How strongly to avoid large positions (0-1)
        
        # Profit-taking parameters
        self.profit_target = 1  # Minimum points for profit taking
        self.last_trade_prices = {}  # Track prices we traded at
        
        # Debug flag
        self.debug = True

    def get_true_value(self, state: TradingState) -> int:
        """Calculate the fair price using a more sophisticated approach"""
        order_depth = state.order_depths[self.symbol]
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())
        
        if not buy_orders or not sell_orders:
            # If we don't have both sides of the order book, use history
            if self.price_history:
                return self.price_history[-1]
            else:
                return 4270  # Fallback value if no history
        
        # Calculate the mid price (most basic fair value)
        best_bid = buy_orders[0][0]
        best_ask = sell_orders[0][0]
        mid_price = round((best_bid + best_ask) / 2)
        
        # Calculate order book imbalance
        bid_volume = sum(abs(volume) for _, volume in buy_orders)
        ask_volume = sum(abs(volume) for _, volume in sell_orders)
        total_volume = bid_volume + ask_volume
        
        if total_volume > 0:
            # Normalize to -1 to 1 range (-1 = sell pressure, 1 = buy pressure)
            imbalance = (bid_volume - ask_volume) / total_volume
            self.imbalance_history.append(imbalance)
        else:
            imbalance = 0
        
        # Track price history
        self.price_history.append(mid_price)
        
        # Use VWAP (Volume-Weighted Average Price) for more accurate pricing
        price_volume = 0
        total_vol = 0
        
        for price, volume in buy_orders:
            price_volume += price * abs(volume)
            total_vol += abs(volume)
            
        for price, volume in sell_orders:
            price_volume += price * abs(volume)
            total_vol += abs(volume)
            
        vwap = round(price_volume / total_vol) if total_vol > 0 else mid_price
        
        # Calculate recent price trend
        if len(self.price_history) > 5:
            # Convert deque to list before slicing
            price_list = list(self.price_history)
            recent_avg = sum(price_list[-5:]) / 5
            # Detect short-term trend
            price_diff = price_list[-1] - price_list[-5]
            trend_adjustment = price_diff // 3  # Dampen the trend effect
        else:
            recent_avg = mid_price
            trend_adjustment = 0
            
        # Calculate average order book imbalance
        avg_imbalance = 0
        if self.imbalance_history:
            avg_imbalance = sum(self.imbalance_history) / len(self.imbalance_history)
        
        # Imbalance adjustment (if more buyers than sellers, price likely to go up)
        imbalance_adjustment = round(avg_imbalance * 2)
        
        # Combine all factors with appropriate weights
        # 40% mid price, 30% VWAP, 20% recent average, 10% imbalance and trend
        true_value = round(0.4 * mid_price + 0.3 * vwap + 0.2 * recent_avg + 0.1 * (mid_price + imbalance_adjustment + trend_adjustment))
            
        if self.debug:
            logger.print(f"CROISSANTS: mid={mid_price}, vwap={vwap}, imb={imbalance_adjustment}, trend={trend_adjustment}, tv={true_value}")
            
        return true_value

    def act(self, state: TradingState) -> None:
        """Execute simple market-making strategy"""
        true_value = self.get_true_value(state)
        
        # Calculate basic volatility
        volatility = 0
        if len(self.price_history) > 5:
            volatility = stdev(self.price_history) if len(set(self.price_history)) > 1 else 0
        
        # Adjust spread based on volatility
        spread = max(self.min_spread, min(5, round(volatility)))
        
        # Get current position and book
        position = state.position.get(self.symbol, 0)
        order_depth = state.order_depths[self.symbol]
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())
        
        # Calculate quantities to trade
        to_buy = self.limit - position
        to_sell = self.limit + position
        
        # Position tracking for liquidation logic
        at_max_position = abs(position) >= (self.limit * 0.95)  # Consider 90% of limit as "max position"
        
        # Update max position counter
        if at_max_position:
            self.max_position_counter += 1
            if self.debug:
                logger.print(f"CROISSANTS: At max position for {self.max_position_counter} cycles")
        else:
            self.max_position_counter = 0
        
        # Liquidation mode if we've been at max position too long
        liquidation_mode = self.max_position_counter >= self.liquidation_patience
        
        # Adjust true value based on position to encourage mean reversion
        # If we're long, slightly lower our fair value to encourage selling
        # If we're short, slightly raise our fair value to encourage buying
        position_adjustment = round(position / self.limit * spread)
        adjusted_true_value = true_value - position_adjustment
        
        if self.debug:
            logger.print(f"CROISSANTS: tv={true_value}, adj_tv={adjusted_true_value}, pos={position}, vol={volatility}, spread={spread}")
        
        # Set our buy and sell prices with the adjusted true value
        buy_price = adjusted_true_value - spread
        sell_price = adjusted_true_value + spread
        
        # In liquidation mode, use more aggressive pricing
        if liquidation_mode:
            if position > 0:
                # We're long and need to sell - use more aggressive sell price
                sell_price = max(buy_orders[0][0] if buy_orders else true_value - 1, true_value - 1)
                if self.debug:
                    logger.print(f"CROISSANTS: LIQUIDATION MODE - Selling at {sell_price}")
            elif position < 0:
                # We're short and need to buy - use more aggressive buy price
                buy_price = min(sell_orders[0][0] if sell_orders else true_value + 1, true_value + 1)
                if self.debug:
                    logger.print(f"CROISSANTS: LIQUIDATION MODE - Buying at {buy_price}")
        
        # Execute market making
        # First, trade against the order book when profitable
        for price, volume in sell_orders:
            if to_buy <= 0:
                break
            if price <= buy_price:
                # Good price to buy
                quantity = min(to_buy, -volume)
                self.buy(price, quantity)
                to_buy -= quantity
                if self.debug:
                    logger.print(f"CROISSANTS: BUY {quantity} @ {price}")
                
        for price, volume in buy_orders:
            if to_sell <= 0:
                break
            if price >= sell_price:
                # Good price to sell
                quantity = min(to_sell, volume)
                self.sell(price, quantity)
                to_sell -= quantity
                if self.debug:
                    logger.print(f"CROISSANTS: SELL {quantity} @ {price}")
        
        # Then place limit orders for remaining quantities
        # Adjust quantities based on position
        if position > 0:
            # Long - focus more on selling than buying
            sell_quantity = to_sell
            buy_quantity = max(1, round(to_buy * 0.5))  # Reduce buy quantity
        elif position < 0:
            # Short - focus more on buying than selling
            buy_quantity = to_buy
            sell_quantity = max(1, round(to_sell * 0.5))  # Reduce sell quantity
        else:
            # Neutral - equal buying and selling
            buy_quantity = to_buy
            sell_quantity = to_sell
            
        # In liquidation mode, focus entirely on reducing position
        if liquidation_mode:
            if position > 0:
                buy_quantity = 0  # Don't buy more
                sell_quantity = to_sell
            elif position < 0:
                sell_quantity = 0  # Don't sell more
                buy_quantity = to_buy
        
        # Place limit orders
        if buy_quantity > 0:
            self.buy(buy_price, buy_quantity)
            if self.debug:
                logger.print(f"CROISSANTS: LIMIT BUY {buy_quantity} @ {buy_price}")
                
        if sell_quantity > 0:
            self.sell(sell_price, sell_quantity)
            if self.debug:
                logger.print(f"CROISSANTS: LIMIT SELL {sell_quantity} @ {sell_price}")

    def save(self) -> JSON:
        """Save strategy state"""
        return {
            "price_history": list(self.price_history),
            "imbalance_history": list(self.imbalance_history),
            "max_position_counter": self.max_position_counter,
            "window": list(self.window),
            "last_trade_prices": self.last_trade_prices
        }

    def load(self, data: JSON) -> None:
        """Load strategy state"""
        if data:
            self.price_history = deque(data.get("price_history", []), maxlen=30)
            self.imbalance_history = deque(data.get("imbalance_history", []), maxlen=10)
            self.max_position_counter = data.get("max_position_counter", 0)
            self.window = deque(data.get("window", []), maxlen=10)
            self.last_trade_prices = data.get("last_trade_prices", {})

class PicnicBasket_2_Strategy(SignalStrategy):
    def __init__(self, symbol: Symbol, limit: int) -> None:
        super().__init__(symbol, limit)
        self.djembes = { "max_price": 13515, "min_price": 13352, "R": 163 }
        self.jams = { "max_price": 6683, "min_price": 6498, "R": 185 }
        self.pb1 = { "max_price": 59777, "min_price": 58397, "R": 1480 }

    def get_signal(self, state: TradingState) -> Signal | None:
        if any(symbol not in state.order_depths for symbol in ["CROISSANTS", "JAMS", "PICNIC_BASKET2"]):
            return

        croissants = self.get_mid_price(state, "CROISSANTS")
        jams = self.get_mid_price(state, "JAMS")

        diff = 4 * croissants + 2 * jams

        long_threshold, short_threshold = {
            "CROISSANTS": (230, 355),
            "JAMS": (195, 485),
            "PICNIC_BASKET2": (290, 355),
        }[self.symbol]

        if diff < long_threshold:
            return Signal.LONG
        elif diff > short_threshold:
            return Signal.SHORT

class Trader:
    def __init__(self) -> None:
        limits = {
            "RAINFOREST_RESIN": 50,
            "KELP": 50,
            "SQUID_INK": 50,
            "CROISSANTS": 250,
            "JAMS": 350,
            "DJEMBES": 60,
            "PICNIC_BASKET1": 60,
            "PICNIC_BASKET2": 100,
        }

        self.strategies: dict[Symbol, Strategy] = {symbol: clazz(symbol, limits[symbol]) for symbol, clazz in {
            "RAINFOREST_RESIN": ReinforestResinStrategy,
            "KELP": KelpStrategy,
            "SQUID_INK": SquidStrategySM,
            "CROISSANTS": CroissantStrategy,
            "JAMS": JamsStrategy,
            "DJEMBES": SquidStrategy,
            "PICNIC_BASKET1": PicnicBasket_1_Strategy,
            "PICNIC_BASKET2": PicnicBasket_2_Strategy,
        }.items()}

    def run(self, state: TradingState) -> tuple[dict[Symbol, list[Order]], int, str]:
        orders = {}
        conversions = 0

        old_trader_data = json.loads(state.traderData) if state.traderData != "" else {}
        new_trader_data = {}

        self.strategies["PICNIC_BASKET1"].update_price_history(state)
        
        self.strategies["PICNIC_BASKET1"].calculate_fair_values(state)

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

