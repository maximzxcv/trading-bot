
import json
import logging
import math
from datetime import timezone
from pathlib import Path

logger = logging.getLogger(__name__)


class RiskManager:
    DAILY_LOSS_LIMIT = 0.02

    def __init__(self, state_file="user_data/risk/daily_state.json"):
        self.state_file = Path(state_file)
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self._last_status_log_time = None

    def get_current_day(self, current_time):
        if current_time.tzinfo is None:
            raise ValueError("current_time must be timezone-aware")

        return current_time.astimezone(timezone.utc).date().isoformat()

    def load_state(self):
        if not self.state_file.exists():
            return None

        with self.state_file.open("r") as file:
            state = json.load(file)

        if not isinstance(state, dict):
            raise ValueError("Risk state must be a JSON object")

        required = {"date", "start_balance", "limit_reached"}
        if not required.issubset(state):
            raise ValueError("Risk state is missing required fields")

        if not isinstance(state["date"], str):
            raise ValueError("Risk state date must be a string")

        try:
            start_balance = float(state["start_balance"])
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "Risk state start_balance must be numeric"
            ) from exc

        if not math.isfinite(start_balance) or start_balance <= 0:
            raise ValueError(
                "Risk state start_balance must be positive and finite"
            )

        if not isinstance(state["limit_reached"], bool):
            raise ValueError(
                "Risk state limit_reached must be a boolean"
            )

        return {
            "date": state["date"],
            "start_balance": start_balance,
            "limit_reached": state["limit_reached"],
        }

    def save_state(self, state):
        temp_file = self.state_file.with_suffix(".tmp")

        with temp_file.open("w") as file:
            json.dump(state, file)
            file.flush()

        temp_file.replace(self.state_file)

    def check_daily_limit(self, current_equity, current_time):
        current_equity = float(current_equity)

        if not math.isfinite(current_equity) or current_equity <= 0:
            raise ValueError(
                "Current equity must be positive and finite"
            )

        today = self.get_current_day(current_time)
        state = self.load_state()

        if state is None or state["date"] != today:
            state = {
                "date": today,
                "start_balance": current_equity,
                "limit_reached": False,
            }
            logger.info(
                "Daily risk baseline: date=%s, start_balance=%.2f",
                today,
                current_equity,
            )

        start_balance = state["start_balance"]
        daily_pnl = (current_equity - start_balance) / start_balance

        was_limit_reached = state["limit_reached"]

        if daily_pnl <= -self.DAILY_LOSS_LIMIT:
            state["limit_reached"] = True

        limit_reached = state["limit_reached"]

        if limit_reached and not was_limit_reached:
            logger.warning(
                "Daily loss limit reached: date=%s, "
                "start_balance=%.2f, current_equity=%.2f, "
                "daily_pnl=%.2f%%, limit=%.2f%%",
                today,
                start_balance,
                current_equity,
                daily_pnl * 100,
                self.DAILY_LOSS_LIMIT * 100,
            )

        should_log = (
            self._last_status_log_time is None
            or (
                current_time - self._last_status_log_time
            ).total_seconds() >= 900
            or limit_reached != was_limit_reached
        )

        if should_log:
            logger.info(
                "Risk status: date=%s, equity=%.2f, "
                "daily_pnl=%.2f%%, limit_reached=%s",
                today,
                current_equity,
                daily_pnl * 100,
                limit_reached,
            )
            self._last_status_log_time = current_time

        self.save_state(state)

        return limit_reached
