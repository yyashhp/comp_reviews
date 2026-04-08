import json
from abc import abstractmethod
from collections import deque
from datamodel import Listing, Observation, Order, OrderDepth, ProsperityEncoder, Symbol, Trade, TradingState
from typing import Any, TypeAlias
from enum import IntEnum
import numpy as np
import math
import jsonpickle
from statistics import mean, stdev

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
                observation.sunlightIndex,
                observation.sugarPrice,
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
        "CROISSANTS": 20,      
        "JAMS": 30,            
        "DJEMBES": 3,          
        "PICNIC_BASKET1": 2,   
    }
    BASKET1_COMPOSITION = {"CROISSANTS": 6, "JAMS": 3, "DJEMBES": 1}

    price_history = {product: [] for product in POSITION_LIMITS.keys()}
    basket_spread_history = []
    fair_values = {}
    last_midprices = {}
    trade_counter = {product: 0 for product in POSITION_LIMITS.keys()}
    
    fair_values_computed = False
    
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
        self.window_sq = deque()
        self.window_sq_size = 10

        self.window_mr = deque()
        self.window_mr_size = 10

        self.has_bought_a_lot = False
        self.has_sold_a_lot = False

    def long_trend_coef(self, long_term_window: deque[int]) -> int:
            if len(long_term_window) < 2:
                return 0

            first_price = long_term_window[0]
            last_price = long_term_window[-1]

            percent_change = (last_price / first_price - 1) * 100

            scale_factor = 3
            coef = percent_change * scale_factor

            if len(long_term_window) > 2:
                changes = [(long_term_window[i] / long_term_window[i-1] - 1) * 100
                        for i in range(1, len(long_term_window))]
                volatility = stdev(changes)
                coef *= (1 / (1 + volatility/10))

            return coef

    def short_trend_coef(self, short_term_window: deque[int]) -> int:
        if len(short_term_window) < 2:
            return 0

        price_changes = [short_term_window[i] - short_term_window[i-1]
                        for i in range(1, len(short_term_window))]

        total_weight = 0
        weighted_sum = 0
        for i, change in enumerate(price_changes):
            weight = i + 1  
            weighted_sum += change * weight
            total_weight += weight

        trend = weighted_sum / total_weight if total_weight > 0 else 0

        coef = trend * 20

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

            
            if not order_depth.buy_orders or not order_depth.sell_orders:
                
                if len(self.window) > 0 and isinstance(self.window[-1], (int, float)):
                    return self.window[-1]
                
                return 2000  

            
            buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
            sell_orders = sorted(order_depth.sell_orders.items())

            popular_buy_price = max(buy_orders, key=lambda tup: tup[1])[0]
            popular_sell_price = min(sell_orders, key=lambda tup: tup[1])[0]

            return round((popular_buy_price + popular_sell_price) / 2)
        except Exception as e:
            if len(self.window) > 0 and isinstance(self.window[-1], (int, float)):
                return self.window[-1]
            return 2000

    def liquidate_position(self, state: TradingState) -> None:
        position = state.position.get(self.symbol, 0)

        if position == 0:
            return

        order_depth = state.order_depths[self.symbol]

        if position > 0:
            sell_orders = sorted(order_depth.buy_orders.items(), reverse=True)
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
            buy_orders = sorted(order_depth.sell_orders.items())
            remaining = -position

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
        buy_orders = sorted(order_depth.sell_orders.items())  
        position = state.position.get(self.symbol, 0)

        max_to_buy = self.limit - position
        to_buy = int(max_to_buy * buy_coef)

        if to_buy <= 0:
            return

        mid_price = self.get_mid_price(state, self.symbol)

        
        remaining = to_buy
        for price, volume in buy_orders:
            if remaining <= 0:
                break

            
            if price <= mid_price:
                quantity = min(remaining, abs(volume))
                self.buy(price, quantity)
                remaining -= quantity

        
        
        if remaining > 0 and buy_orders:
            best_ask = buy_orders[0][0]
            
            self.buy(best_ask + 1, remaining)

    def sell_bias(self, state: TradingState, sell_coef: float) -> None:
        order_depth = state.order_depths[self.symbol]
        sell_orders = sorted(order_depth.buy_orders.items(), reverse=True)  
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
            self.sell(true_value + 1, quantity)  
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
        true_value = self.get_true_value(state)

        order_depth = state.order_depths[self.symbol]
        position = state.position.get(self.symbol, 0)

        if len(self.window_sq) == 10:
            self.window_sq.popleft()
        self.window_sq.append(true_value)

        if len(self.window_sq) < 10:
            return

        avg = mean(self.window_sq)

        if self.window_sq[-1] - avg > 3 and self.has_bought_a_lot:  
            self.liquidate_position(state)   
            self.has_bought_a_lot = False
            return

        if self.window_sq[-1] - avg < -3 and self.has_sold_a_lot:  
            self.liquidate_position(state)   
            self.has_sold_a_lot = False
            return

        if self.window_sq[-1] - avg > 30:
            self.has_sold_a_lot = True
            self.sell_bias(state, 1)  
            return

        if self.window_sq[-1] - avg < -30:  
            self.buy_bias(state, 1)   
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
        self.price_history = deque(maxlen=100)
        self.volume_history = deque(maxlen=100)
        self.last_history_push_timestamp = 0
        self.time_window = 500

        self.stock_size_coef = 0.01
        self.buy_threshold = -0.1
        self.sell_threshold = 0.1

        self.vol_limit = 0.02

        self.warmup_period = 1500
        self.warmup_multiplier = 0.5

    def calculate_ema(self, prices: list[float], period: int) -> float:
        multiplier = 2 / (period + 1)
        ema = prices[0]
        for price in prices[1:]:
            ema = (price - ema) * multiplier + ema
        return ema

    def calculate_rsi(self, returns: list[float], period: int = 14) -> float:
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
        order_depth = state.order_depths.get(self.symbol)
        if order_depth is None or not order_depth.buy_orders or not order_depth.sell_orders:
            return

        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())
        best_bid = buy_orders[0][0]
        best_ask = sell_orders[0][0]
        best_bid_volume = buy_orders[0][1]
        best_ask_volume = sell_orders[0][1]

        current_mid_price = (best_bid + best_ask) / 2
        current_volume = (best_bid_volume + best_ask_volume) / 2

        if state.timestamp - self.last_history_push_timestamp > self.time_window:
            self.price_history.append(current_mid_price)
            self.volume_history.append(current_volume)
            self.last_history_push_timestamp = state.timestamp

        if len(self.price_history) < 15:
            return

        prices = list(self.price_history)
        returns = [(prices[i] - prices[i - 1]) / prices[i - 1] for i in range(1, len(prices))]
        daily_return = returns[-1]
        vol = stdev(returns)
        rsi = self.calculate_rsi(returns, period=14)

        total_vol = sum(self.volume_history)
        if total_vol != 0:
            vwap = sum(p * v for p, v in zip(self.price_history, self.volume_history)) / total_vol
        else:
            vwap = current_mid_price

        ema12 = self.calculate_ema(prices, 12)
        ema26 = self.calculate_ema(prices, 26)
        macd = ema12 - ema26

        lagged_return = returns[-2] if len(returns) >= 2 else 0

         
        avg_price = mean(prices)
        std_price = stdev(prices)
        if std_price == 0:
            return  
        zscore = (current_mid_price - avg_price) / std_price
        norm_zscore = math.tanh(zscore)

        norm_daily_return = math.tanh(daily_return * 100)
        norm_lagged_return = math.tanh(lagged_return * 100)
        norm_vol = 1 - math.tanh(vol * 100)  
        norm_rsi = (50 - rsi) / 50            

        norm_vwap = 0
        if vwap != 0:
            norm_vwap = -math.tanh(((current_mid_price - vwap) / vwap) * 10)
        norm_macd = math.tanh(macd * 10)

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

        risk_multiplier = 1.0
        if norm_vol > self.vol_limit:
            risk_multiplier = self.vol_limit / vol

        if state.timestamp < self.warmup_period:
            risk_multiplier *= self.warmup_multiplier
        logger.print(f"risk_multiplier: {risk_multiplier}")
        position = state.position.get(self.symbol, 0)
        buy_max = self.limit - position
        sell_max = self.limit + position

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
                break  
            quantity = min(max_buy_available, self.buy_amount)
            self.buy(price, quantity)
            max_buy_available -= quantity  

        logger.print(f"Remaining buy capacity: {max_buy_available}")

    def active_sell(self, buy_orders: list[tuple[int, int]], position: int) -> None:
        max_sell_available = self.limit + position

        if max_sell_available <= 0:
            return

        for price, volume in buy_orders:
            if max_sell_available <= 0:
                break  
            order_volume = abs(volume)
            quantity = min(max_sell_available, self.sell_amount)
            self.sell(price, quantity)
            max_sell_available -= quantity  

        logger.print(f"Remaining sell capacity: {max_sell_available}")
    
    def act(self, state: TradingState) -> None:
        self.update_long_window(state)
        self.update_short_window(state)

        if len(self.long_metrics["window"]) < 2:
            return

        order_depth = state.order_depths[self.symbol]
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)  
        sell_orders = sorted(order_depth.sell_orders.items())  

        position = state.position.get(self.symbol, 0)
        available_to_buy = self.limit - position
        available_to_sell = self.limit + position

        best_buy_price, best_buy_volume = buy_orders[0]
        best_sell_price, best_sell_volume = sell_orders[0]

        self.execute_arbitrage(state, buy_orders, sell_orders)

    def execute_arbitrage(self, state: TradingState, buy_orders: list[tuple[int, int]], sell_orders: list[tuple[int, int]]) -> None:
        
        position = state.position.get(self.symbol, 0)
        available_to_buy = self.limit - position          
        available_to_sell = self.limit + position         
        
        
        best_bid, best_ask = buy_orders[0][0], sell_orders[0][0]
        best_bid_volume, best_ask_volume = abs(buy_orders[0][1]), abs(sell_orders[0][1])
        
        
        threshold = 2

        
        if best_bid > self.long_metrics["mean"] + threshold and available_to_sell > 0:
            sell_quantity = min(available_to_sell, best_bid_volume)
            if sell_quantity > 0:
                self.sell(best_bid, sell_quantity)
        
        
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
        
        
        if self.short_mode == "RAPID_UP":
            
            return Signal.LONG
        elif self.short_mode == "RAPID_DOWN":
            
            return Signal.SHORT
        elif self.short_mode == "STEADY_UP":
            
            if len(self.short_metrics["window"]) >= 3 and all(self.short_metrics["window"][i] < self.short_metrics["window"][i+1] for i in range(len(self.short_metrics["window"])-1)):
                return Signal.LONG
        elif self.short_mode == "STEADY_DOWN":
            
            if len(self.short_metrics["window"]) >= 3 and all(self.short_metrics["window"][i] > self.short_metrics["window"][i+1] for i in range(len(self.short_metrics["window"])-1)):
                return Signal.SHORT
        
        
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
        Strategy.__init__(self, symbol, limit)  
        SharedContextForBasket1.__init__(self)  
        
        
        self.BASKET1_BUY_THRESHOLD = -0.01   
        self.BASKET1_SELL_THRESHOLD = 0.008  

        self.trade_counter = 0
    
    def update_price_history(self, state):
        
        for product, depth in state.order_depths.items():
            
            if product not in self.price_history:
                self.price_history[product] = []
                
            best_prices = self.get_best_prices(depth)
            if None not in best_prices:
                best_bid, best_ask = best_prices
                mid_price = (best_bid + best_ask) / 2
                
                
                self.price_history[product].append(mid_price)
                if len(self.price_history[product]) > 100:
                    self.price_history[product].pop(0)
                
                
                self.last_midprices[product] = mid_price
                
                
                if len(self.price_history[product]) > 15:
                    recent_avg = np.mean(self.price_history[product][-5:])
                    older_avg = np.mean(self.price_history[product][-15:-5])
                    self.price_trends[product] = recent_avg - older_avg
        
        
        if "PICNIC_BASKET1" in self.last_midprices and "PICNIC_BASKET2" in self.last_midprices:
            spread = self.last_midprices["PICNIC_BASKET1"] - self.last_midprices["PICNIC_BASKET2"]
            self.basket_spread_history.append(spread)
            if len(self.basket_spread_history) > 50:
                self.basket_spread_history.pop(0)
    
    def calculate_fair_values(self, state):
        components = {}
        fair_values = {}
        
        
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
        
        
        for product in ["CROISSANTS", "JAMS", "DJEMBES"]:
            if product not in components and product in self.price_history and len(self.price_history[product]) > 0:
                price_history = np.array(self.price_history[product])
                
                if len(price_history) > 30:
                    
                    if abs(self.price_trends[product]) > 0.1:
                        
                        weights = np.exp(np.linspace(0,1,30))
                        weights = weights / sum(weights)
                        recent_history = price_history[-30:]
                        components[product] = np.sum(recent_history * weights)
                    else:
                        
                        components[product] = np.median(self.price_history[product][-20:])
                else:
                    
                    components[product] = np.median(self.price_history[product])
        
        
        if all(product in components for product in ["CROISSANTS", "JAMS", "DJEMBES"]):
            
            fair_values["PICNIC_BASKET1"] = (
                6 * components["CROISSANTS"] + 
                3 * components["JAMS"] + 
                1 * components["DJEMBES"]
            )
            
            
            fair_values["PICNIC_BASKET2"] = (
                4 * components["CROISSANTS"] + 
                2 * components["JAMS"]
            )
            
            
            fair_values.update(components)
            
            self.fair_values = fair_values
            self.fair_values_computed = True
        else:
            self.fair_values_computed = False
        
        return fair_values

    def get_best_prices(self, order_depth):
        
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return None, None
            
        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        return best_bid, best_ask

    def get_swmid(self, order_depth) -> float:
        
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return None
            
        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        best_bid_vol = abs(order_depth.buy_orders[best_bid])
        best_ask_vol = abs(order_depth.sell_orders[best_ask])
        
        
        return (best_bid * best_ask_vol + best_ask * best_bid_vol) / (
            best_bid_vol + best_ask_vol
        )

    def get_synthetic_basket1_order_depth(self, state) -> OrderDepth:
        
        
        CROISSANT_PER_BASKET1 = 6
        JAM_PER_BASKET1 = 3
        DJEMBE_PER_BASKET1 = 1
        
        
        synthetic_order_depth = OrderDepth()
        
        
        order_depths = state.order_depths
        
        
        if not all(product in order_depths for product in ["CROISSANTS", "JAMS", "DJEMBES"]):
            return synthetic_order_depth
        
        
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
        
        
        if spread < 2:
            return []
        
        
        long_capacity = self.POSITION_LIMITS["PICNIC_BASKET1"] - position
        short_capacity = self.POSITION_LIMITS["PICNIC_BASKET1"] + position
        
        
        if long_capacity <= 0 and short_capacity <= 0:
            return []
        
        
        fair_value = self.fair_values.get("PICNIC_BASKET1")
        if fair_value is None:
            return []
        
        
        mispricing = (mid_price / fair_value) - 1
        
        
        if mispricing < self.BASKET1_BUY_THRESHOLD and long_capacity > 0:
            
            intensity = min(3, max(1, abs(mispricing) * 100))
            size = min(self.MAX_ORDER_SIZES["PICNIC_BASKET1"] * intensity // 2, long_capacity)
            size = max(1, size)
            self.buy(best_ask, size)
            
            self.trade_counter += 1
            
        elif mispricing > self.BASKET1_SELL_THRESHOLD and short_capacity > 0:
            
            intensity = min(3, max(1, abs(mispricing) * 100))
            size = min(self.MAX_ORDER_SIZES["PICNIC_BASKET1"] * intensity // 2, short_capacity)
            size = max(1, size)
            self.sell(best_bid, abs(size))
            
            self.trade_counter += 1
        
        
        elif -0.005 <= mispricing <= 0.005 and spread >= 3:
            
            our_bid = best_bid + 1
            our_ask = best_ask - 1
            
            
            if our_bid >= our_ask:
                return []
            
            
            if position < 0:
                
                buy_size = min(self.MAX_ORDER_SIZES["PICNIC_BASKET1"], long_capacity)
                sell_size = max(1, self.MAX_ORDER_SIZES["PICNIC_BASKET1"] // 2)
            elif position > 0:
                
                buy_size = max(1, self.MAX_ORDER_SIZES["PICNIC_BASKET1"] // 2)
                sell_size = min(self.MAX_ORDER_SIZES["PICNIC_BASKET1"], short_capacity)
            else:
                
                buy_size = sell_size = self.MAX_ORDER_SIZES["PICNIC_BASKET1"]
            
            
            buy_size = min(buy_size, long_capacity)
            sell_size = min(sell_size, short_capacity)
            
            
            if buy_size > 0:
                self.buy(our_bid, buy_size)
                
                self.trade_counter += 1
            
            if sell_size > 0:
                self.sell(our_ask, sell_size)
                
                self.trade_counter += 1

    def basket1_pair_trading(self, state):
        if not hasattr(self, "basket1_spread_data"):
            self.basket1_spread_data = {
                "spread_history": [],
                "prev_zscore": 0,
                "default_spread_mean": 48.76243,  
                "zscore_threshold": 4.4,   
                "spread_std_window": 50,   
                "target_position": 48        
            }
        
        if "PICNIC_BASKET1" not in state.order_depths:
            return {}
        
        
        basket_position = state.position.get("PICNIC_BASKET1", 0)
        
        
        basket_order_depth = state.order_depths["PICNIC_BASKET1"]
        synthetic_order_depth = self.get_synthetic_basket1_order_depth(state)
        
        
        if not basket_order_depth.buy_orders or not basket_order_depth.sell_orders:
            return {}
        if not synthetic_order_depth.buy_orders or not synthetic_order_depth.sell_orders:
            return {}
        
        
        basket_swmid = self.get_swmid(basket_order_depth)
        synthetic_swmid = self.get_swmid(synthetic_order_depth)
        
        if basket_swmid is None or synthetic_swmid is None:
            return {}
        
        
        spread = basket_swmid - synthetic_swmid
        self.basket1_spread_data["spread_history"].append(spread)
        
        
        if len(self.basket1_spread_data["spread_history"]) < self.basket1_spread_data["spread_std_window"]:
            return {}
        elif len(self.basket1_spread_data["spread_history"]) > self.basket1_spread_data["spread_std_window"]:
            self.basket1_spread_data["spread_history"].pop(0)
        
        
        spread_std = np.std(self.basket1_spread_data["spread_history"])
        
        
        zscore = (spread - self.basket1_spread_data["default_spread_mean"]) / max(spread_std, 0.1)
        
        
        orders = {}
        
        
        if zscore >= self.basket1_spread_data["zscore_threshold"]:
            
            if basket_position != -self.basket1_spread_data["target_position"]:
                result = self.execute_basket1_spread_orders(
                    -self.basket1_spread_data["target_position"],
                    basket_position,
                    state
                )
                if result:
                    orders.update(result)
        
        elif zscore <= -self.basket1_spread_data["zscore_threshold"]:
            
            if basket_position != self.basket1_spread_data["target_position"]:
                result = self.execute_basket1_spread_orders(
                    self.basket1_spread_data["target_position"],
                    basket_position,
                    state
                )
                if result:
                    orders.update(result)
        
        
        self.basket1_spread_data["prev_zscore"] = zscore
        
        return orders

    def act(self, state):
        self.basket1_pair_trading(state)
        self.trade_basket1(state)
        
        
        self.update_price_history(state)
        self.calculate_fair_values(state)
        
        if any(symbol not in state.order_depths for symbol in ["CROISSANTS", "JAMS", "DJEMBES", "PICNIC_BASKET1"]):
            return

        
        croissants = self.get_mid_price(state, "CROISSANTS")
        jams = self.get_mid_price(state, "JAMS")
        djembes = self.get_mid_price(state, "DJEMBES")
        
        
        if "PICNIC_BASKET1" in self.fair_values and self.symbol == "PICNIC_BASKET1":
            fair_value = self.fair_values["PICNIC_BASKET1"]
            
            
            depth = state.order_depths["PICNIC_BASKET1"]
            if not depth.buy_orders or not depth.sell_orders:
                return
                
            best_bid = max(depth.buy_orders.keys())
            best_ask = min(depth.sell_orders.keys())
            mid_price = (best_bid + best_ask) / 2
            
            
            mispricing = (mid_price / fair_value) - 1
            
            
            if mispricing < self.BASKET1_BUY_THRESHOLD:
                
                return Signal.LONG
            elif mispricing > self.BASKET1_SELL_THRESHOLD:
                
                return Signal.SHORT
                
            
        
        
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
        
        self.window = deque(maxlen=10)
        
        
        self.price_history = deque(maxlen=30)
        
        
        self.imbalance_history = deque(maxlen=10)
        
        
        self.min_spread = 1
        self.default_spread = 3
        
        
        self.liquidation_patience = 2  
        self.max_position_counter = 0  
        
        
        self.inventory_target = 0  
        self.inventory_aversion = 0.6  
        
        
        self.profit_target = 1  
        self.last_trade_prices = {}  
        
        
        self.debug = True

    def get_true_value(self, state: TradingState) -> int:
        
        order_depth = state.order_depths[self.symbol]
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())
        
        if not buy_orders or not sell_orders:
            
            if self.price_history:
                return self.price_history[-1]
            else:
                return 4270  
        
        
        best_bid = buy_orders[0][0]
        best_ask = sell_orders[0][0]
        mid_price = round((best_bid + best_ask) / 2)
        
        
        bid_volume = sum(abs(volume) for _, volume in buy_orders)
        ask_volume = sum(abs(volume) for _, volume in sell_orders)
        total_volume = bid_volume + ask_volume
        
        if total_volume > 0:
            
            imbalance = (bid_volume - ask_volume) / total_volume
            self.imbalance_history.append(imbalance)
        else:
            imbalance = 0
        
        
        self.price_history.append(mid_price)
        
        
        price_volume = 0
        total_vol = 0
        
        for price, volume in buy_orders:
            price_volume += price * abs(volume)
            total_vol += abs(volume)
            
        for price, volume in sell_orders:
            price_volume += price * abs(volume)
            total_vol += abs(volume)
            
        vwap = round(price_volume / total_vol) if total_vol > 0 else mid_price
        
        
        if len(self.price_history) > 5:
            
            price_list = list(self.price_history)
            recent_avg = sum(price_list[-5:]) / 5
            
            price_diff = price_list[-1] - price_list[-5]
            trend_adjustment = price_diff // 3  
        else:
            recent_avg = mid_price
            trend_adjustment = 0
            
        
        avg_imbalance = 0
        if self.imbalance_history:
            avg_imbalance = sum(self.imbalance_history) / len(self.imbalance_history)
        
        
        imbalance_adjustment = round(avg_imbalance * 2)
        
        
        
        true_value = round(0.4 * mid_price + 0.3 * vwap + 0.2 * recent_avg + 0.1 * (mid_price + imbalance_adjustment + trend_adjustment))
            
        if self.debug:
            logger.print(f"CROISSANTS: mid={mid_price}, vwap={vwap}, imb={imbalance_adjustment}, trend={trend_adjustment}, tv={true_value}")
            
        return true_value

    def act(self, state: TradingState) -> None:
        
        true_value = self.get_true_value(state)
        
        
        volatility = 0
        if len(self.price_history) > 5:
            volatility = stdev(self.price_history) if len(set(self.price_history)) > 1 else 0
        
        
        spread = max(self.min_spread, min(5, round(volatility)))
        
        
        position = state.position.get(self.symbol, 0)
        order_depth = state.order_depths[self.symbol]
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())
        
        
        to_buy = self.limit - position
        to_sell = self.limit + position
        
        
        at_max_position = abs(position) >= (self.limit * 0.95)  
        
        
        if at_max_position:
            self.max_position_counter += 1
            if self.debug:
                logger.print(f"CROISSANTS: At max position for {self.max_position_counter} cycles")
        else:
            self.max_position_counter = 0
        
        
        liquidation_mode = self.max_position_counter >= self.liquidation_patience
        
        
        
        
        position_adjustment = round(position / self.limit * spread)
        adjusted_true_value = true_value - position_adjustment
        
        if self.debug:
            logger.print(f"CROISSANTS: tv={true_value}, adj_tv={adjusted_true_value}, pos={position}, vol={volatility}, spread={spread}")
        
        
        buy_price = adjusted_true_value - spread
        sell_price = adjusted_true_value + spread
        
        
        if liquidation_mode:
            if position > 0:
                
                sell_price = max(buy_orders[0][0] if buy_orders else true_value - 1, true_value - 1)
                if self.debug:
                    logger.print(f"CROISSANTS: LIQUIDATION MODE - Selling at {sell_price}")
            elif position < 0:
                
                buy_price = min(sell_orders[0][0] if sell_orders else true_value + 1, true_value + 1)
                if self.debug:
                    logger.print(f"CROISSANTS: LIQUIDATION MODE - Buying at {buy_price}")
        
        
        
        for price, volume in sell_orders:
            if to_buy <= 0:
                break
            if price <= buy_price:
                
                quantity = min(to_buy, -volume)
                self.buy(price, quantity)
                to_buy -= quantity
                if self.debug:
                    logger.print(f"CROISSANTS: BUY {quantity} @ {price}")
                
        for price, volume in buy_orders:
            if to_sell <= 0:
                break
            if price >= sell_price:
                
                quantity = min(to_sell, volume)
                self.sell(price, quantity)
                to_sell -= quantity
                if self.debug:
                    logger.print(f"CROISSANTS: SELL {quantity} @ {price}")
        
        
        
        if position > 0:
            
            sell_quantity = to_sell
            buy_quantity = max(1, round(to_buy * 0.5))  
        elif position < 0:
            
            buy_quantity = to_buy
            sell_quantity = max(1, round(to_sell * 0.5))  
        else:
            
            buy_quantity = to_buy
            sell_quantity = to_sell
            
        
        if liquidation_mode:
            if position > 0:
                buy_quantity = 0  
                sell_quantity = to_sell
            elif position < 0:
                sell_quantity = 0  
                buy_quantity = to_buy
        
        
        if buy_quantity > 0:
            self.buy(buy_price, buy_quantity)
            if self.debug:
                logger.print(f"CROISSANTS: LIMIT BUY {buy_quantity} @ {buy_price}")
                
        if sell_quantity > 0:
            self.sell(sell_price, sell_quantity)
            if self.debug:
                logger.print(f"CROISSANTS: LIMIT SELL {sell_quantity} @ {sell_price}")

    def save(self) -> JSON:
        
        return {
            "price_history": list(self.price_history),
            "imbalance_history": list(self.imbalance_history),
            "max_position_counter": self.max_position_counter,
            "window": list(self.window),
            "last_trade_prices": self.last_trade_prices
        }

    def load(self, data: JSON) -> None:
        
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

class VolcanicBase:
    def normal_cdf(self, x: float) -> float:
        return (1.0 + math.erf(x / math.sqrt(2.0))) / 2.0

    def calculate_historical_volatility(self, prices: list[float]) -> float:
        if len(prices) < 2:
            return 0.01  
        
        log_returns = [np.log(prices[i] / prices[i-1]) for i in range(1, len(prices))]
        
        volatility = np.std(log_returns) * np.sqrt(252)
        return max(0.01, volatility)  
    
    def calculate_moneyness(self, spot_price: float, strike_price: float, time_to_expiry: float) -> float:
        
        if time_to_expiry <= 0 or spot_price <= 0:
            return 0.0
        return np.log(strike_price / spot_price) / np.sqrt(time_to_expiry)
    
    def calculate_option_price(self, option_type: str, S: float, K: float, T: float, r: float, sigma: float) -> float:
        
        if T <= 0 or sigma <= 0:
            return 0.0
            
        d1 = self.black_scholes_d1(S, K, T, r, sigma)
        d2 = self.black_scholes_d2(d1, sigma, T)
        
        if option_type.lower() == 'call':
            return self.black_scholes_call(S, K, T, r, d1, d2)
        else:  
            return self.black_scholes_put(S, K, T, r, d1, d2)
    
    def calculate_implied_volatility(self, option_type: str, market_price: float, S: float, K: float, T: float, r: float) -> float:
        if market_price <= 0 or T <= 0:
            return 0.01  
                
        sigma_low = 0.001
        sigma_high = 2.0
        tolerance = 0.0001
        max_iterations = 100
        
        price_low = self.calculate_option_price(option_type, S, K, T, r, sigma_low)
        price_high = self.calculate_option_price(option_type, S, K, T, r, sigma_high)

        while market_price > price_high and sigma_high < 10.0:
            sigma_high *= 2
            price_high = self.calculate_option_price(option_type, S, K, T, r, sigma_high)
        
        while market_price < price_low and sigma_low > 0.0001:
            sigma_low /= 2
            price_low = self.calculate_option_price(option_type, S, K, T, r, sigma_low)
        
        if market_price <= price_low or market_price >= price_high:
            return 0.3 
        
        for _ in range(max_iterations):
            sigma_mid = (sigma_low + sigma_high) / 2
            price_mid = self.calculate_option_price(option_type, S, K, T, r, sigma_mid)
            
            if abs(price_mid - market_price) < tolerance:
                return sigma_mid
                
            if price_mid < market_price:
                sigma_low = sigma_mid
            else:
                sigma_high = sigma_mid
        
        return (sigma_low + sigma_high) / 2
    
    def fit_volatility_smile(self, moneyness_values: list[float], implied_vols: list[float]) -> tuple:
        if len(moneyness_values) < 3 or len(implied_vols) < 3:
            return (0.0, 0.0, 0.3)  
            
        try:
            
            
            avg_vol = np.mean(implied_vols)
            return (0.0, 0.0, avg_vol)
        except Exception as e:
            logger.print(f"Volatility smile fitting error: {e}")
            return (0.0, 0.0, 0.3)  
    
    def black_scholes_d1(self, S, K, T, r, sigma):
        return (np.log(S/K) + (r + 0.5 * sigma**2) * T) / (sigma * np.sqrt(T))
    
    def black_scholes_d2(self, d1, sigma, T):
        return d1 - sigma * np.sqrt(T)
    
    def black_scholes_call(self, S, K, T, r, d1, d2):
        return S * self.normal_cdf(d1) - K * np.exp(-r * T) * self.normal_cdf(d2)
    
    def black_scholes_put(self, S, K, T, r, d1, d2):
        return K * np.exp(-r * T) * self.normal_cdf(-d2) - S * self.normal_cdf(-d1)

class VolcanicStrategy(Strategy, VolcanicBase):
    mxlen = 90 

    def __init__(self, symbol: Symbol, limit: int) -> None:
        super().__init__(symbol, limit)
        self.price_history = deque(maxlen=self.mxlen)
        self.returns_history = deque(maxlen=self.mxlen)
        self.last_history_push_timestamp = 0
        self.time_window = 400
        
        self.time_to_maturity_days = 250
        self.risk_free_rate = 0.12

    def get_mid_price(self, state: TradingState) -> float:
        order_depth = state.order_depths[self.symbol]
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())

        popular_buy_price = max(buy_orders, key=lambda tup: tup[1])[0]
        popular_sell_price = min(sell_orders, key=lambda tup: tup[1])[0]

        return (popular_buy_price + popular_sell_price) / 2
    
    def calculate_fair_value(self, current_price, moving_avg_price, volatility):
        T = self.time_to_maturity_days / 365
        S = current_price
        K = moving_avg_price
        r = self.risk_free_rate
        sigma = volatility

        d1 = self.black_scholes_d1(S, K, T, r, sigma)
        d2 = self.black_scholes_d2(d1, sigma, T)

        call_price = self.black_scholes_call(S, K, T, r, d1, d2)
        put_price = self.black_scholes_put(S, K, T, r, d1, d2)

        deviation = (S - K) / K
        option_premium = ((call_price + put_price) / 2) / S
        
        signal = deviation * (1 + option_premium)

        
        
        
        

        return signal

    def act(self, state: TradingState) -> None:
        order_depth = state.order_depths.get(self.symbol)

        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())
        best_bid, best_ask = buy_orders[0][0], sell_orders[0][0]
        best_bid_qty, best_ask_qty = buy_orders[0][1], sell_orders[0][1]
        current_mid_price = (best_bid + best_ask) / 2

        if state.timestamp - self.last_history_push_timestamp > self.time_window:
            self.price_history.append(current_mid_price)
            
            if len(self.price_history) > 1:
                latest_return = (self.price_history[-1] - self.price_history[-2]) / self.price_history[-2]
                self.returns_history.append(latest_return)
                
            self.last_history_push_timestamp = state.timestamp

        if len(self.price_history) < 10:
            return

        prices = list(self.price_history)
        moving_avg_price = sum(prices) / len(prices)
        historical_volatility = self.calculate_historical_volatility(prices)
        self.volcanic_price = current_mid_price
        self.moving_avg_price = moving_avg_price

        
        
        
        signal = self.calculate_fair_value(current_mid_price, moving_avg_price, historical_volatility)
                    
        
        position = state.position.get(self.symbol, 0)
        buy_max = self.limit - position
        sell_max = self.limit + position

        
        
        
        
        
        
        
        

        if signal < 0 and buy_max > 0:
            diff = 2.5 if abs(signal) > 0.0053 else 1
            
            
            
            self.buy(best_ask, min(buy_max, abs(best_ask_qty), int(abs(signal) * 1000 * 1.35 * diff)))

        
        if signal > 0 and sell_max > 0:
            diff = 2.5 if abs(signal) > 0.0053 else 1
            
            
            
            self.sell(best_bid, min(sell_max, abs(best_bid_qty), int(abs(signal) * 10000 * 1.35 * diff)))

    def save(self) -> JSON:
        return {
            "price_history": list(self.price_history),
            "returns_history": list(self.returns_history),
            "last_history_push_timestamp": self.last_history_push_timestamp
        }

    def load(self, data: JSON) -> None:
        if data:
            self.price_history = deque(data.get("price_history", []), maxlen=self.mxlen)
            self.returns_history = deque(data.get("returns_history", []), maxlen=self.mxlen)
            self.last_history_push_timestamp = data.get("last_history_push_timestamp", 0)
        else:
            self.price_history = deque(maxlen=self.mxlen)
            self.returns_history = deque(maxlen=self.mxlen)
            self.last_history_push_timestamp = 0

class VolcanicVoucher10500Strategy(Strategy):
    def __init__(self, symbol: Symbol, limit: int) -> None:
        super().__init__(symbol, limit)
        
        self.price_history = deque(maxlen=100)
        self.volume_history = deque(maxlen=100)
        self.last_history_push_timestamp = 0
        self.time_window = 500  
        
        self.stock_size_coef = 0.01
        self.buy_threshold = -0.4
        self.sell_threshold = 0.0
        
        self.vol_limit = 0.02
        self.warmup_period = 1500   
        self.warmup_multiplier = 0.5  

    def calculate_ema(self, prices: list[float], period: int) -> float:
        
        multiplier = 2 / (period + 1)
        ema = prices[0]
        for price in prices[1:]:
            ema = (price - ema) * multiplier + ema
        return ema

    def calculate_rsi(self, returns: list[float], period: int = 14) -> float:
        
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
        
        order_depth = state.order_depths.get(self.symbol)
        if order_depth is None or not order_depth.buy_orders or not order_depth.sell_orders:
            return

        
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())
        best_bid = buy_orders[0][0]
        best_ask = sell_orders[0][0]
        best_bid_volume = buy_orders[0][1]
        best_ask_volume = sell_orders[0][1]

        
        current_mid_price = (best_bid + best_ask) / 2
        current_volume = (best_bid_volume + best_ask_volume) / 2

        
        if state.timestamp - self.last_history_push_timestamp > self.time_window:
            self.price_history.append(current_mid_price)
            self.volume_history.append(current_volume)
            self.last_history_push_timestamp = state.timestamp

        
        if len(self.price_history) < 15:
            return

        prices = list(self.price_history)
        
        returns = [(prices[i] - prices[i - 1]) / prices[i - 1] for i in range(1, len(prices))]
        daily_return = returns[-1]
        
        vol = stdev(returns)
        
        rsi = self.calculate_rsi(returns, period=14)

        
        total_vol = sum(self.volume_history)
        if total_vol != 0:
            vwap = sum(p * v for p, v in zip(self.price_history, self.volume_history)) / total_vol
        else:
            vwap = current_mid_price

        
        ema12 = self.calculate_ema(prices, 12)
        ema26 = self.calculate_ema(prices, 26)
        macd = ema12 - ema26

        
        lagged_return = returns[-2] if len(returns) >= 2 else 0

         
        avg_price = mean(prices)
        std_price = stdev(prices)
        if std_price == 0:
            return  
        zscore = (current_mid_price - avg_price) / std_price
        
        norm_zscore = math.tanh(zscore)

        
        
        norm_daily_return = math.tanh(daily_return * 100)
        norm_lagged_return = math.tanh(lagged_return * 100)
        norm_vol = 1 - math.tanh(vol * 100)  
        norm_rsi = (50 - rsi) / 50        

        norm_vwap = 0
        if vwap != 0:
            norm_vwap = -math.tanh(((current_mid_price - vwap) / vwap) * 10)
            
        norm_macd = math.tanh(macd * 10)

        
        quality_score = (
            0.2*norm_daily_return +
            0.4*norm_vol +
            0.1*norm_macd +
            0.0*norm_lagged_return +
            0.3*norm_zscore +
            0*norm_rsi +
            0*norm_vwap
        )
        
        
        
        
        
        
        
        

        
        
        risk_multiplier = 1.0
        if norm_vol > self.vol_limit:
            risk_multiplier = self.vol_limit / vol

        
        if state.timestamp < self.warmup_period:
            risk_multiplier *= self.warmup_multiplier
        
        
        position = state.position.get(self.symbol, 0)
        buy_max = self.limit - position
        sell_max = self.limit + position

        
        
        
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

class VolcanicCouponStrategy(Strategy, VolcanicBase):
    mxlen = 50

    def __init__(self, symbol: Symbol, limit: int) -> None:
        super().__init__(symbol, limit)
        self.price_history = deque(maxlen=self.mxlen)
        self.returns_history = deque(maxlen=self.mxlen)
        self.last_history_push_timestamp = 0
        self.time_window = 500
        
        self.round = 6
        self.risk_free_rate = 0.12
        
        self.strike_price = int(str(symbol).split('_')[-1])
        
        self.moneyness_values = []
        self.implied_vols = []    
        self.vol_smile_params = None

    def get_mid_price(self, state: TradingState) -> float:
        order_depth = state.order_depths[self.symbol]
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())

        popular_buy_price = max(buy_orders, key=lambda tup: tup[1])[0]
        popular_sell_price = min(sell_orders, key=lambda tup: tup[1])[0]

        return (popular_buy_price + popular_sell_price) / 2

    def act(self, state: TradingState) -> None:
        logger.print(f"Round: {self.round}")
        logger.print(f"state observations: {state.observations.plainValueObservations}")
        logger.print(f"state order depth: {state.order_depths}")
        order_depth = state.order_depths.get(self.symbol)

        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())
        best_bid, best_ask = buy_orders[0][0], sell_orders[0][0]
        best_bid_qty, best_ask_qty = buy_orders[0][1], sell_orders[0][1]
        current_mid_price = (best_bid + best_ask) / 2

        if state.timestamp - self.last_history_push_timestamp > self.time_window:
            self.price_history.append(current_mid_price)
            
            if len(self.price_history) > 1:
                latest_return = (self.price_history[-1] - self.price_history[-2]) / self.price_history[-2]
                self.returns_history.append(latest_return)
                
            self.last_history_push_timestamp = state.timestamp

        if len(self.price_history) < 10:
            return

        prices = list(self.price_history)
        moving_avg_price = sum(prices) / len(prices)
        historical_volatility = self.calculate_historical_volatility(prices)

        
        
        
        
        
        market_price = current_mid_price
        underlying_price = moving_avg_price
        
        moneyness = self.calculate_moneyness(underlying_price, self.strike_price, self.round / 7)
        
        option_type = 'call'
        implied_vol = self.calculate_implied_volatility(
            option_type, 
            market_price, 
            underlying_price, 
            self.strike_price, 
            self.round / 7, 
            self.risk_free_rate
        )
        
        self.moneyness_values.append(moneyness)
        self.implied_vols.append(implied_vol)
        
        if len(self.moneyness_values) > 50:
            self.moneyness_values = self.moneyness_values[-50:]
            self.implied_vols = self.implied_vols[-50:]
        
        if len(self.moneyness_values) >= 5:
            self.vol_smile_params = self.fit_volatility_smile(self.moneyness_values, self.implied_vols)
        
        if self.vol_smile_params is not None:
            a, b, c = self.vol_smile_params
            fitted_vol = a * moneyness**2 + b * moneyness + c
            
            theoretical_price = self.calculate_option_price(
                option_type,
                underlying_price,
                self.strike_price,
                self.round / 7,
                self.risk_free_rate,
                fitted_vol
            )
            logger.print(f"market_price: {market_price}")
            logger.print(f"theoretical_price: {theoretical_price}")
            
            
            
            signal = (theoretical_price - market_price) / market_price
        else:
            
            signal = historical_volatility - implied_vol
        
        logger.print(f"signal: {signal}")
                
        position = state.position.get(self.symbol, 0)
        buy_max = self.limit - position
        sell_max = self.limit + position
        
        if signal > 0 and buy_max > 0:
            self.buy(best_ask, min(buy_max, abs(best_ask_qty)))

        if signal < 0 and sell_max > 0:
            self.sell(best_bid, min(sell_max, abs(best_bid_qty)))

    def save(self) -> JSON:
        return {
            "price_history": list(self.price_history),
            "returns_history": list(self.returns_history),
            "last_history_push_timestamp": self.last_history_push_timestamp,
            "moneyness_values": self.moneyness_values,
            "implied_vols": self.implied_vols,
            "vol_smile_params": self.vol_smile_params
        }

    def load(self, data: JSON) -> None:
        if data:
            self.price_history = deque(data.get("price_history", []), maxlen=self.mxlen)
            self.returns_history = deque(data.get("returns_history", []), maxlen=self.mxlen)
            self.last_history_push_timestamp = data.get("last_history_push_timestamp", 0)
            self.moneyness_values = data.get("moneyness_values", [])
            self.implied_vols = data.get("implied_vols", [])
            self.vol_smile_params = data.get("vol_smile_params", None)
        else:
            self.price_history = deque(maxlen=self.mxlen)
            self.returns_history = deque(maxlen=self.mxlen)
            self.last_history_push_timestamp = 0
            self.moneyness_values = []
            self.implied_vols = []
            self.vol_smile_params = None

class MacaronsStrategyAI(Strategy):
    """
    Value‑based market‑maker with conversion arbitrage
    for MAGNIFICENT_MACARONS ‑ Round 4 (IMC Prosperity).
    """

    # ------------- 1.  CONSTANTS ------------------------------------------------
    # Fair‑value coefficients (refit offline if you wish)
    COEFFS = {
        "alpha": 100,
        "beta_sugar": 2.8,
        "beta_sun":  -0.9,
        "beta_fee": 12.0,
        "beta_tariff": 4.5
    }

    FAST_EMA_W   = 4        # ~400 ts on sample day
    SLOW_EMA_W   = 40       # ~4 000 ts
    STDEV_W      = 120      # window for risk filter
    EDGE_FACTOR  = 0.25     # tighter ⇒ more aggressive
    MAX_CLIP     = 6        # qty per lit quote
    CONV_SPREAD  = 3        # min edge vs spot before converting
    MM_MARGIN    = 1        # always at least 1‑tick away from touch
    MIN_CONV_PNL = 4        # extra profit check for conversions

    CSI            = 30        # *** Critical Sunlight Index  (tune offline) ***
    PANIC_BETA     = 1.8       # how much extra fair‑value per point below CSI
    SUN_EMA_W      = 6         # persistence check window
    PANIC_SIZE_FCT = 1.5       # scale order size in panic


    # ------------- 2.  INITIALISATION ------------------------------------------
    def __init__(self, symbol: Symbol, limit: int) -> None:
        super().__init__(symbol, limit)
        self.fair_hist      = deque(maxlen=self.SLOW_EMA_W)
        self.fast_ema       = None
        self.slow_ema       = None
        self.fair_stdev_win = deque(maxlen=self.STDEV_W)
        self.position_limit = limit
        self.sun_ema_fast  = None

    # ------------- 3.  HELPER FUNCTIONS ----------------------------------------
    @staticmethod
    def _ema(prev, value, length):
        if prev is None:
            return value
        k = 2 / (length + 1)
        return prev * (1 - k) + value * k

    @staticmethod
    def _clamp(x, lo, hi):
        return max(lo, min(hi, x))
        
    def get_true_value(self, state: TradingState) -> int:
        return round(self.get_mid_price(state, self.symbol))

    def _simple_market_making(self, best_bid, best_ask, spread, pos):
        """Simple but reliable market making strategy when no observations are available"""
        # Calculate position utilization percentage
        pos_util = abs(pos) / self.position_limit if self.position_limit != 0 else 0
        
        # Calculate order size - reduce as we approach position limits
        base_size = 10
        size_factor = max(0.2, 1 - pos_util)
        order_size = max(5, int(base_size * size_factor))
        
        # Calculate bid/ask prices - stay within the spread
        # Add position-based skew to favor mean reversion
        pos_skew = int(pos_util * 2) * (-1 if pos > 0 else 1)
        
        # Our bid price - one tick inside the best bid when we can
        our_bid = best_bid - 1 + pos_skew
        # Our ask price - one tick inside the best ask when we can
        our_ask = best_ask + 1 + pos_skew
        
        # Ensure our spread doesn't invert or collapse
        if our_bid >= our_ask:
            mid_price = (best_bid + best_ask) // 2
            our_bid = mid_price - 1
            our_ask = mid_price + 1
        
        # Place orders
        # Buy side
        if pos < self.position_limit * 0.9:  # If we're not too long
            buy_size = min(order_size, self.position_limit - pos)
            if buy_size > 0:
                self.buy(our_bid, buy_size)
                logger.print(f"MACARONS: SIMPLE BID: {buy_size} @ {our_bid}")
        
        # Sell side
        if pos > -self.position_limit * 0.9:  # If we're not too short
            sell_size = min(order_size, self.position_limit + pos)
            if sell_size > 0:
                self.sell(our_ask, sell_size)
                logger.print(f"MACARONS: SIMPLE ASK: {sell_size} @ {our_ask}")
        
        # If near position limits, place aggressive unwinding orders
        if pos > self.position_limit * 0.7:
            # Aggressive sell to reduce long position
            unwind_size = min(15, pos)
            unwind_price = best_bid  # At the current best bid
            self.sell(unwind_price, unwind_size)
            logger.print(f"MACARONS: UNWIND LONG: {unwind_size} @ {unwind_price}")
        
        elif pos < -self.position_limit * 0.7:
            # Aggressive buy to reduce short position
            unwind_size = min(15, abs(pos))
            unwind_price = best_ask  # At the current best ask
            self.buy(unwind_price, unwind_size)
            logger.print(f"MACARONS: UNWIND SHORT: {unwind_size} @ {unwind_price}")

    # ------------- 4.  CORE LOOP ----------------------------------------------
    def act(self, state: TradingState) -> None:
        # --- a. Market snapshot -------------------------------------------------
        od: OrderDepth = state.order_depths.get(self.symbol)
        if not od or not od.buy_orders or not od.sell_orders:
            return

        best_bid, bid_qty = max(od.buy_orders.items())
        best_ask, ask_qty = min(od.sell_orders.items())
        spread            = best_ask - best_bid
        mid                = 0.5 * (best_bid + best_ask)
        pos                = state.position.get(self.symbol, 0)

        # --- b. Compute live fair value ----------------------------------------
        # Check if we have observations for this symbol
        if not hasattr(state, 'observations') or not hasattr(state.observations, 'conversionObservations') or \
           self.symbol not in state.observations.conversionObservations:
            # No observations available, use simple market making strategy
            self._simple_market_making(best_bid, best_ask, spread, pos)
            return
            
        obs = state.observations.conversionObservations[self.symbol]

        net_tariff  = obs.exportTariff - obs.importTariff
        fair = ( self.COEFFS["alpha"]
               + self.COEFFS["beta_sugar"]  * obs.sugarPrice
               + self.COEFFS["beta_sun"]    * obs.sunlightIndex
               + self.COEFFS["beta_fee"]    * obs.transportFees
               + self.COEFFS["beta_tariff"] * net_tariff )
        
        # Update sunlight EMA and check for panic condition
        self.sun_ema_fast = self._ema(self.sun_ema_fast, obs.sunlightIndex, self.SUN_EMA_W)
        in_panic = (obs.sunlightIndex < self.CSI and (self.sun_ema_fast or obs.sunlightIndex) < self.CSI)
        
        # Apply panic premium if in panic mode
        if in_panic:
            panic_premium = self.PANIC_BETA * (self.CSI - obs.sunlightIndex)
            fair += panic_premium
            logger.print(f"MACARONS: In PANIC mode! Premium: {panic_premium}")

        logger.print(f"MACARONS: Fair value: {fair}")

        # Update EMAs / σ
        self.fast_ema = self._ema(self.fast_ema, fair, self.FAST_EMA_W)
        self.slow_ema = self._ema(self.slow_ema, fair, self.SLOW_EMA_W)
        trend         = (self.fast_ema or fair) - (self.slow_ema or fair)

        logger.print(f"MACARONS: Fast EMA: {self.fast_ema}")
        logger.print(f"MACARONS: Slow EMA: {self.slow_ema}")
        logger.print(f"MACARONS: Trend: {trend}")

        self.fair_hist.append(fair)
        self.fair_stdev_win.append(fair)
        st_dev = (stdev(self.fair_stdev_win)
                 if len(self.fair_stdev_win) >= 2 else 1)
        
        logger.print(f"MACARONS: Standard Deviation: {st_dev}")

        # --- c. Determine quoting edge -----------------------------------------
        edge = max(self.MM_MARGIN, self.EDGE_FACTOR * spread)
        # bias inventory toward re‑centering
        inv_bias = self._clamp(pos / self.position_limit, -0.5, 0.5)
        buy_px   = min(best_bid + 1, round(fair - edge - inv_bias))
        sell_px  = max(best_ask - 1, round(fair + edge - inv_bias))
        
        logger.print(f"MACARONS: Edge: {edge}")
        logger.print(f"MACARONS: Buy Price: {buy_px}")
        logger.print(f"MACARONS: Sell Price: {sell_px}")

        # Lean with the trend
        if trend > st_dev * 0.2:
            buy_px  += 1
        elif trend < -st_dev * 0.2:
            sell_px -= 1
        if buy_px >= sell_px:            # keep a valid spread
            sell_px = buy_px + 1

        # --- d. Submit lit quotes ----------------------------------------------
        quote_qty_base = min(self.MAX_CLIP, self.position_limit)
        quote_qty = int(quote_qty_base * (self.PANIC_SIZE_FCT if in_panic else 1))
        
        # Lean with trend + additional long bias in panic
        if in_panic:
            buy_px += 1        # Bid more aggressively
            # Keep sell price as is for tighter spread
            logger.print(f"MACARONS: PANIC adjustments - increased bid: {buy_px}")
        
        # long side
        if pos < self.position_limit:
            size = min(quote_qty, self.position_limit - pos)
            self.buy(buy_px, size)
        # short side
        if pos > -self.position_limit:
            size = min(quote_qty, self.position_limit + pos)
            self.sell(sell_px, size)

        # --- e. Conversion arbitrage -------------------------------------------
        # Include storage costs if available
        storage_costs = 0
        if hasattr(obs, 'storageCosts'):
            storage_costs = obs.storageCosts
            
        conv_buy_cost  = obs.askPrice + obs.importTariff + obs.transportFees + storage_costs
        conv_sell_gain = obs.bidPrice - obs.exportTariff - obs.transportFees - storage_costs

        # --- Enhanced conversion strategy with panic handling ---
        
        if not in_panic:
            # Normal conversion logic - If spot is rich vs conversion sell side, convert longs → cash
            if pos > 0 and (conv_sell_gain - mid) > self.CONV_SPREAD:
                pnl = conv_sell_gain - mid
                if pnl > self.MIN_CONV_PNL:
                    self.convert(min(10, pos))
                    logger.print(f"MACARONS: Converting LONG {min(10, pos)} (profit: {pnl:.2f})")
                    
            # If spot is cheap vs conversion buy side, convert shorts → cover
            if pos < 0 and (mid - conv_buy_cost) > self.CONV_SPREAD:
                pnl = mid - conv_buy_cost
                if pnl > self.MIN_CONV_PNL:
                    self.convert(-min(10, abs(pos)))
                    logger.print(f"MACARONS: Converting SHORT {min(10, abs(pos))} (profit: {pnl:.2f})")
        else:
            # Panic mode - cover shorts immediately to protect against squeeze
            if pos < 0:
                self.convert(-min(10, abs(pos)))
                logger.print(f"MACARONS: PANIC COVERING shorts {min(10, abs(pos))}")

    # ------------- 5.  SERIALISATION (optional) -------------------------------
    def save(self) -> JSON:
        """
        Persist EMA states & σ window so that the official
        platform (stateless lambdas) can restore them.
        """
        data = {
            "fast_ema": self.fast_ema,
            "slow_ema": self.slow_ema,
            "sun_ema": self.sun_ema_fast,
            "fair_hist": list(self.fair_hist),
            "fair_stdev": list(self.fair_stdev_win)
        }
        return jsonpickle.encode(data)

    def load(self, data: JSON) -> None:
        if not data:
            return
        obj = jsonpickle.decode(data)
        self.fast_ema       = obj.get("fast_ema")
        self.slow_ema       = obj.get("slow_ema")
        self.sun_ema_fast   = obj.get("sun_ema")
        self.fair_hist      = deque(obj.get("fair_hist", []),
                                    maxlen=self.SLOW_EMA_W)
        self.fair_stdev_win = deque(obj.get("fair_stdev", []),
                                    maxlen=self.STDEV_W)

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
            "VOLCANIC_ROCK": 400,
            "VOLCANIC_ROCK_VOUCHER_9500": 200,
            "VOLCANIC_ROCK_VOUCHER_9750": 200,
            "VOLCANIC_ROCK_VOUCHER_10000": 200,
            "VOLCANIC_ROCK_VOUCHER_10250": 200,
            "VOLCANIC_ROCK_VOUCHER_10500": 200,
            "MAGNIFICENT_MACARONS": 75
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
            "VOLCANIC_ROCK": VolcanicStrategy,
            "VOLCANIC_ROCK_VOUCHER_9500": VolcanicCouponStrategy,
            "VOLCANIC_ROCK_VOUCHER_9750": VolcanicCouponStrategy,
            "VOLCANIC_ROCK_VOUCHER_10000": VolcanicCouponStrategy,
            "VOLCANIC_ROCK_VOUCHER_10250": VolcanicCouponStrategy,
            "VOLCANIC_ROCK_VOUCHER_10500": VolcanicVoucher10500Strategy,
            "MAGNIFICENT_MACARONS": MacaronsStrategyAI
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
