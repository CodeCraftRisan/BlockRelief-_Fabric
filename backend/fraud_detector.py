"""
============================================================
  ML-Based Fraud Detection for Victim Registration
============================================================
  Uses Isolation Forest to detect suspicious patterns:
    - Unusually high vulnerability score (0-1 scale)
    - Suspiciously short victim name
    - Extreme region clustering
    - Out-of-hours registration

  IMPORTANT: Real CSV stores `Vulnerability_Score` on the
  0.0 - 1.0 scale (it's a normalised probability). The
  detector normalises everything internally so it works
  on both formats.
============================================================
"""

from __future__ import annotations

import logging
import os
import warnings
from datetime import datetime

# ---------------------------------------------------------------
# Heavy ML deps are OPTIONAL (SAC-safe).
# Windows Smart App Control can block scipy/sklearn native DLLs
# ("An Application Control policy has blocked this file"), which
# would crash this module at import time and take down everything
# that imports it (register_all.py, fabric_api_v2.py). Import them
# defensively: when unavailable, the detector degrades to the
# built-in rule-based heuristics instead of failing the import.
# ---------------------------------------------------------------
logger = logging.getLogger("blockrelief.fraud")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.WARNING)

try:
    import numpy as np
    import pandas as pd
    from sklearn.ensemble import IsolationForest
    from sklearn.preprocessing import StandardScaler
    ML_AVAILABLE = True
except Exception as _ml_exc:  # pragma: no cover - depends on host policy
    ML_AVAILABLE = False
    np = None  # type: ignore[assignment]
    pd = None  # type: ignore[assignment]
    IsolationForest = None  # type: ignore[assignment,misc]
    StandardScaler = None  # type: ignore[assignment,misc]
    logger.warning("ML deps unavailable (%s) — falling back to rule-based "
                   "fraud detection", _ml_exc)

# Silence noisy sklearn warnings about feature-name mismatches and
# the harmless "X does not have any features names" warning that fires
# every time we score a single DataFrame.
warnings.filterwarnings("ignore", category=UserWarning, module="sklearn")
warnings.filterwarnings("ignore", message="X has feature names")


def _score_to_0_100(score) -> float:
    """Normalise an input score to a 0-100 scale regardless of source.

    Real CSV uses 0.0 - 1.0 (probability). The synthetic training data
    uses 60-85 / 95-100. This helper brings them to the same scale so
    the IsolationForest decision boundary is meaningful.
    """
    s = float(score or 0)
    if s <= 1.0:
        return s * 100.0
    return s


def _parse_hour(ts) -> int | None:
    """Extract the hour (0-23) from a timestamp WITHOUT heavy deps.

    Works with or without pandas (pandas itself imports fine under
    Smart App Control; this is just belt-and-braces).
    """
    if not ts:
        return None
    if pd is not None:
        try:
            return pd.to_datetime(ts).hour
        except Exception:
            pass
    try:
        s = str(ts).strip().split(" ", 1)[-1]
        return int(s.split(":")[0])
    except Exception:
        return None


def _suspicious_reasons(victim_data: dict, region_victim_count: int) -> list:
    """Pure-Python rule signals — identical set the Isolation Forest was
    trained on. No numpy/sklearn needed, so it also works when the ML
    stack is blocked by OS policy (Smart App Control).
    """
    score = _score_to_0_100(victim_data.get("score", 0))
    name_length = len(victim_data.get("name", "") or "")
    hour = _parse_hour(victim_data.get("timestamp"))
    reasons = []
    if score >= 85:
        reasons.append(f"Unusually high vulnerability score ({score:.1f}/100)")
    if name_length < 6:
        reasons.append(f"Suspiciously short name ({name_length} chars)")
    if hour is not None and (hour < 6 or hour > 22):
        reasons.append(f"Off-hours registration ({hour}:00)")
    if region_victim_count > 150:
        reasons.append(f"Unusually high region clustering ({region_victim_count})")
    return reasons


class FraudDetector:
    def __init__(self, model_path: str = "ml/fraud_detector.pkl"):
        self.model_path = model_path
        self.model: IsolationForest | None = None
        self.scaler: StandardScaler | None = None

        if not ML_AVAILABLE:
            logger.warning("FraudDetector running in RULE-BASED mode "
                           "(numpy/sklearn unavailable)")
            return

        if os.path.exists(model_path):
            try:
                self.load_model()
            except Exception as exc:
                logger.warning("Could not load pre-trained model (%s) — retraining", exc)
                self._retrain()
        else:
            self._retrain()

    # ---------------- Training ----------------
    def _retrain(self) -> None:
        """Train (or re-train) the Isolation Forest on synthetic data."""
        if not ML_AVAILABLE:
            return
        try:
            df = self._generate_synthetic_data()
            features = self._extract_features(df)
            self.scaler = StandardScaler()
            features_scaled = self.scaler.fit_transform(features)

            self.model = IsolationForest(
                contamination=0.05,
                random_state=42,
                n_estimators=100,
            )
            self.model.fit(features_scaled)

            os.makedirs(os.path.dirname(self.model_path) or ".", exist_ok=True)
            import joblib
            joblib.dump({"model": self.model, "scaler": self.scaler, "version": _MODEL_VERSION}, self.model_path)
        except Exception as exc:
            logger.error("Training failed: %s", exc)
            self.model = None
            self.scaler = None

    def _generate_synthetic_data(self, n_samples: int = 1000) -> pd.DataFrame:
        """Realistic training data:
        - 92% normal:  score 15-65, name 8-20 chars, 10-100 in region, daytime hours
        -  8% fraudulent: score 78-99, name 1-5 chars, 160-350 in region, off-hours
        """
        rng = np.random.default_rng(42)
        n_fraud = int(n_samples * 0.08)
        n_normal = n_samples - n_fraud

        normal = pd.DataFrame({
            "score": rng.normal(50, 22, n_normal).clip(0, 100),
            "registration_hour": rng.integers(7, 22, n_normal),
            "name_length": rng.normal(14, 4, n_normal).clip(4, 30).astype(int),
            "region_victim_count": rng.poisson(45, n_normal).clip(0, 120),
        })
        fraud = pd.DataFrame({
            "score": rng.normal(90, 4, n_fraud).clip(78, 100),
            "registration_hour": rng.choice([0, 1, 2, 3, 4, 23], n_fraud),
            "name_length": rng.normal(4, 1, n_fraud).clip(1, 5).astype(int),
            "region_victim_count": rng.poisson(260, n_fraud).clip(160, 400),
        })
        return pd.concat([normal, fraud], ignore_index=True)

    def _extract_features(self, df: pd.DataFrame) -> np.ndarray:
        """Convert a DataFrame of victim features into a 2-D numpy array.
        Column order MUST stay consistent — used at predict time too.
        """
        return df[["score", "registration_hour", "name_length", "region_victim_count"]].values

    def load_model(self) -> None:
        import joblib
        saved = joblib.load(self.model_path)
        self.model = saved["model"]
        self.scaler = saved["scaler"]
        if saved.get("version") != _MODEL_VERSION:
            raise ValueError(f"Model version mismatch: {saved.get('version')} != {_MODEL_VERSION}")

    # ---------------- Inference ----------------
    def _victim_to_features(self, victim_data: dict, region_victim_count: int) -> np.ndarray:
        """Build a 1×4 feature row for a single victim. Returns numpy array
        (NOT a DataFrame) so sklearn doesn't complain about feature names.

        Phase 3 / C3 fix: `registration_hour` now comes from the victim's
        actual registration timestamp (victim_data['timestamp']) — previously
        it used datetime.now(), which made the feature non-reproducible.
        """
        score = _score_to_0_100(victim_data.get("score", 0))
        name_length = len(victim_data.get("name", "") or "")
        hour = _parse_hour(victim_data.get("timestamp"))
        if hour is None:
            hour = datetime.now().hour
        return np.array([[score, hour, name_length, int(region_victim_count)]],
                        dtype=float)

    def check_victim(self, victim_data: dict, region_victim_count: int) -> str:
        """Return VALID, SUSPICIOUS, or FLAGGED.

        If the ML model is unavailable (e.g. numpy/sklearn blocked by
        Windows Smart App Control), falls back to the rule-based signal
        count: >=3 signals -> FLAGGED, 2 -> SUSPICIOUS, else VALID.
        """
        if self.model is None or self.scaler is None:
            n_signals = len(_suspicious_reasons(victim_data, region_victim_count))
            if n_signals >= 3:
                return FLAGGED
            if n_signals == 2:
                return SUSPICIOUS
            return VALID
        try:
            X = self._victim_to_features(victim_data, region_victim_count)
            X_scaled = self.scaler.transform(X)
            prediction = self.model.predict(X_scaled)[0]   # 1 = inlier, -1 = outlier
            anomaly_score = self.model.score_samples(X_scaled)[0]
            if prediction == -1:
                # More negative score = stronger outlier. Threshold -0.55 chosen
                # empirically against the synthetic training set.
                return FLAGGED if anomaly_score < -0.55 else SUSPICIOUS
            return VALID
        except Exception as exc:
            logger.warning("Fraud check error: %s", exc)
            return VALID

    def get_fraud_explanation(self, victim_data: dict, region_victim_count: int) -> str:
        """Human-readable explanation built from rule-based heuristics."""
        reasons = _suspicious_reasons(victim_data, region_victim_count)
        return "No suspicious patterns detected" if not reasons else \
               "Suspicious patterns: " + ", ".join(reasons)


# ----- Class-level constants so check_victim() can avoid string typos
VALID = "VALID"
SUSPICIOUS = "SUSPICIOUS"
FLAGGED = "FLAGGED"
_MODEL_VERSION = "v2.2-2026-09-05"


# ---------------- Module-level singleton ----------------
_detector: FraudDetector | None = None


def get_detector() -> FraudDetector:
    global _detector
    if _detector is None:
        _detector = FraudDetector()
    return _detector


def check_victim_fraud(victim_data: dict, region_victim_count: int) -> tuple[str, str]:
    """Public API used by the rest of the codebase.

    Args:
        victim_data: dict with keys `name` and `score`.
        region_victim_count: how many victims are already in the region.

    Returns:
        (status, explanation). Status is one of VALID, SUSPICIOUS, FLAGGED.
    """
    detector = get_detector()
    status = detector.check_victim(victim_data, region_victim_count)
    explanation = detector.get_fraud_explanation(victim_data, region_victim_count)
    return status, explanation


if __name__ == "__main__":
    print("=== Testing Fraud Detector ===\n")
    test_cases = [
        {"name": "Abdul Rahman",   "score": 75.0},  # Normal-ish
        {"name": "Test",           "score": 0.98},  # Very short + very high (sus)
        {"name": "Mohammad Karim", "score": 82.0},  # Normal-ish
        {"name": "X",              "score": 0.999}, # Extreme (flagged)
    ]
    for i, victim in enumerate(test_cases, 1):
        status, explanation = check_victim_fraud(victim, region_victim_count=80)
        print(f"Test {i}: {victim['name']!r} (score={victim['score']})")
        print(f"  Status   : {status}")
        print(f"  Reason   : {explanation}")
        print()