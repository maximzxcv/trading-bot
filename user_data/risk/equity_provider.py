
from datetime import datetime

from freqtrade.persistence import Trade

# Calculates current Equity (capital)
class EquityProvider:
    def __init__(self, wallets, data_provider, timeframe: str):
        self.wallets = wallets
        self.data_provider = data_provider
        self.timeframe = timeframe

    def get_current_equity(
        self,
        stake_currency: str,
        current_time: datetime,
    ) -> float:
        # Free funds in the stake currency
        equity = self.wallets.get_free(stake_currency)

        # Add liquidation value of open positions
        for trade in Trade.get_open_trades():
            dataframe, _ = self.data_provider.get_analyzed_dataframe(
                trade.pair,
                self.timeframe,
            )

            if dataframe.empty:
                raise RuntimeError(
                    f"No market data available for {trade.pair}"
                )

            # Do not use candles from the future
            available_candles = dataframe[
                dataframe["date"] <= current_time
            ]

            if available_candles.empty:
                raise RuntimeError(
                    f"No candle available for {trade.pair} "
                    f"at {current_time}"
                )

            current_rate = float(
                available_candles.iloc[-1]["close"]
            )

            equity += trade.calc_close_trade_value(
                rate=current_rate
            )

        return equity
