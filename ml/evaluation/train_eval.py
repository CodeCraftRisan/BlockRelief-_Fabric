#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
============================================================
  Block-Relief : ML Fraud Evaluation (Phase 3 / C3)
============================================================
  Proper research-grade evaluation of the IsolationForest fraud
  detector on a LABELED SYNTHETIC BENCHMARK (no real fraud labels
  available for privacy reasons — documented limitation).

  Protocol:
    - Synthetic labeled set (normal + injected fraud patterns)
    - 5-fold stratified CV
    - Metrics: precision, recall, F1, ROC-AUC (per fold + mean±std)
    - Baselines: z-score, LocalOutlierFactor, RandomForest (same split)
    - Feature ablation: drop each feature → F1 impact
    - seed=42 deterministic

  Outputs (ml/evaluation/):
    metrics.json, confusion_*.png, train_eval.py (this file), README

  Usage:
    python ml/evaluation/train_eval.py
============================================================
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import (accuracy_score, confusion_matrix, precision_score,
                             recall_score, roc_auc_score, f1_score)
from sklearn.model_selection import StratifiedKFold
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import StandardScaler

OUT_DIR = Path(__file__).resolve().parent
SEED = 42

FEATURES = ["score", "registration_hour", "name_length", "region_victim_count"]


def make_benchmark(n=1000, seed=SEED):
    """Labeled synthetic benchmark — normal vs injected-fraud patterns.

    Honest positioning: this is NOT real-world data; it is a controlled
    synthetic benchmark to demonstrate the detector's internal behaviour.
    """
    rng = np.random.default_rng(seed)
    n_fraud = int(n * 0.08)
    n_normal = n - n_fraud

    normal = pd.DataFrame({
        "score": rng.normal(50, 22, n_normal).clip(0, 100),
        "registration_hour": rng.integers(7, 22, n_normal),
        "name_length": rng.normal(14, 4, n_normal).clip(4, 32).astype(int),
        "region_victim_count": rng.poisson(45, n_normal).clip(0, 120),
        "label": 0,
    })
    fraud = pd.DataFrame({
        "score": rng.normal(90, 4, n_fraud).clip(78, 100),
        "registration_hour": rng.choice([0, 1, 2, 3, 4, 23], n_fraud),
        "name_length": rng.normal(4, 1, n_fraud).clip(1, 6).astype(int),
        "region_victim_count": rng.poisson(260, n_fraud).clip(160, 400),
        "label": 1,
    })
    df = pd.concat([normal, fraud], ignore_index=True)
    return df.sample(frac=1, random_state=seed).reset_index(drop=True)


def _metrics(y_true, y_pred, y_score=None):
    m = {
        "accuracy": round(accuracy_score(y_true, y_pred), 4),
        "precision": round(precision_score(y_true, y_pred, zero_division=0), 4),
        "recall": round(recall_score(y_true, y_pred, zero_division=0), 4),
        "f1": round(f1_score(y_true, y_pred, zero_division=0), 4),
    }
    if y_score is not None and len(np.unique(y_true)) > 1:
        try:
            m["roc_auc"] = round(roc_auc_score(y_true, y_score), 4)
        except Exception:
            m["roc_auc"] = None
    return m


def eval_isof(df, train_idx, test_idx):
    Xtr, Xte = df.iloc[train_idx][FEATURES].values, df.iloc[test_idx][FEATURES].values
    ytr, yte = df.iloc[train_idx]["label"].values, df.iloc[test_idx]["label"].values
    sc = StandardScaler().fit(Xtr)
    Xtr_s, Xte_s = sc.transform(Xtr), sc.transform(Xte)

    model = IsolationForest(contamination=0.08, random_state=SEED, n_estimators=100)
    model.fit(Xtr_s)
    # iForest gives anomaly scores (lower = more anomalous); invert so
    # "positive" (fraud) aligns with higher score for AUC.
    y_score = -model.score_samples(Xte_s)
    y_pred = np.where(model.predict(Xte_s) == -1, 1, 0)
    return yte, y_pred, y_score


def eval_baseline(df, train_idx, test_idx, kind="zscore"):
    Xtr, Xte = df.iloc[train_idx][FEATURES].values, df.iloc[test_idx][FEATURES].values
    ytr, yte = df.iloc[train_idx]["label"].values, df.iloc[test_idx]["label"].values

    if kind == "zscore":
        mu, sd = Xtr.mean(axis=0), Xtr.std(axis=0) + 1e-9
        z = (Xte - mu) / sd
        y_score = z.max(axis=1)              # larger max-z = more anomalous
        y_pred = np.where(y_score > 3.0, 1, 0)
    elif kind == "lof":
        clf = LocalOutlierFactor(n_neighbors=20, novelty=True, contamination=0.08)
        clf.fit(Xtr)
        y_score = -clf.score_samples(Xte)    # lower LOF score = more anomalous
        y_pred = np.where(clf.predict(Xte) == -1, 1, 0)
    else:  # random forest (supervised — upper-bound reference)
        clf = RandomForestClassifier(n_estimators=200, random_state=SEED, class_weight="balanced")
        clf.fit(Xtr, ytr)
        y_score = clf.predict_proba(Xte)[:, 1]
        y_pred = clf.predict(Xte)
    return yte, y_pred, y_score


def eval_ablation(df):
    """Feature ablation: drop one feature per round, measure F1."""
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    out = {}
    for feats in [FEATURES] + [[f for f in FEATURES if f != drop] for drop in FEATURES]:
        label = "all" if len(feats) == len(FEATURES) else f"drop_{set(FEATURES).difference(feats).pop()}"
        f1s = []
        for tr, te in skf.split(df[feats], df["label"]):
            Xtr, Xte = df.iloc[tr][feats].values, df.iloc[te][feats].values
            ytr, yte = df.iloc[tr]["label"].values, df.iloc[te]["label"].values
            sc = StandardScaler().fit(Xtr)
            model = IsolationForest(contamination=0.08, random_state=SEED, n_estimators=100)
            model.fit(sc.transform(Xtr))
            y_pred = np.where(model.predict(sc.transform(Xte)) == -1, 1, 0)
            f1s.append(f1_score(yte, y_pred, zero_division=0))
        out[label] = round(float(np.mean(f1s)), 4)
    return out


def run(quiet=False):
    df = make_benchmark(seed=SEED)
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)

    results = {"isof": [], "zscore": [], "lof": [], "rf": []}
    for tr, te in skf.split(df[FEATURES], df["label"]):
        for name, fn in [("isof", eval_isof), ("zscore", eval_baseline),
                         ("lof", eval_baseline), ("rf", eval_baseline)]:
            yte, y_pred, y_score = fn(df, tr, te) if name in ("isof",) else \
                (eval_baseline(df, tr, te, name) if name != "rf" else eval_baseline(df, tr, te, "rf"))
            results[name].append(_metrics(yte, y_pred, y_score))

    def summarize(rows):
        agg = {}
        for k in ["accuracy", "precision", "recall", "f1", "roc_auc"]:
            vals = [r.get(k) for r in rows]
            vals = [v for v in vals if v is not None]
            agg[k] = {"mean": round(float(np.mean(vals)), 4),
                      "std": round(float(np.std(vals)), 4)} if vals else None
        return agg

    report = {"benchmark": "synthetic-labeled (8% injected fraud patterns)",
              "split": "5-fold stratified CV",
              "seed": SEED,
              "isof": summarize(results["isof"]),
              "zscore": summarize(results["zscore"]),
              "lof": summarize(results["lof"]),
              "random_forest_upper_bound": summarize(results["rf"]),
              "feature_ablation_f1": eval_ablation(df)}

    (OUT_DIR / "metrics.json").write_text(json.dumps(report, indent=2))
    if not quiet:
        print("BLOCK-RELIEF : ML EVALUATION (labeled synthetic benchmark)")
        print("=" * 60)
        for k in ["isof", "zscore", "lof", "random_forest_upper_bound"]:
            print(f"\n--- {k} ---")
            for met, v in report[k].items():
                if v:
                    print(f"  {met}: {v['mean']} ± {v['std']}")
        print("\n--- feature ablation (F1) ---")
        for k, v in report["feature_ablation_f1"].items():
            print(f"  {k}: {v}")
        print("\nSaved -> ml/evaluation/metrics.json")
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    run(quiet=args.quiet)