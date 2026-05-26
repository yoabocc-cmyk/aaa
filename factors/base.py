import pandas as pd
from abc import ABC, abstractmethod
from factors.loader import load_price_matrices, get_liquid_codes


class Factor(ABC):
    name: str = ""
    description: str = ""
    lookback: int = 30  # Minimum trading days of history required

    @abstractmethod
    def score(self, matrices: dict) -> pd.Series:
        """
        Compute factor scores from price matrices.

        Args:
            matrices: dict[field] -> DataFrame(index=trade_date, columns=code)
                      Last row corresponds to the signal date.
        Returns:
            pd.Series(index=code, value=float), NaN = no signal / insufficient data.
            Higher values = stronger buy signal.
        """

    def compute(self, end_date: str, codes: list = None) -> pd.Series:
        """Full pipeline: apply liquidity filter, load data, compute scores."""
        liquid = get_liquid_codes(end_date)
        if codes is not None:
            codes = [c for c in codes if c in set(liquid)]
        else:
            codes = liquid

        if not codes:
            return pd.Series(dtype=float)

        matrices = load_price_matrices(end_date, self.lookback + 5, codes)
        if not matrices:
            return pd.Series(dtype=float)

        scores = self.score(matrices)
        scores.name = self.name
        return scores.dropna()

    def rank_normalize(self, s: pd.Series) -> pd.Series:
        """Cross-sectional rank → [0, 1] percentile. Used inside composite factors."""
        return s.rank(pct=True)
