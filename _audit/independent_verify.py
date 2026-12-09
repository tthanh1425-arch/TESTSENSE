"""Independent verification script for THU088 TextSense (_audit/independent_verify.py).

Recomputes core data filtering, split hashes, locked model metrics (Validation, Test,
Bootstrap 95% CI), MLMA metrics (full, clean-of-ambiguous, primary subset), excluded-tweet
label audit, leakage checks, and 30-sentence web-vs-notebook parity WITHOUT importing
notebook helper functions.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parent.parent
SEED = 42
RACE_TARGETS = {"African", "Arab", "Asian", "Caucasian", "Hispanic"}
GENDER_TARGETS = {"Women", "Men"}
LOCKED_MODEL_SHA = "fdfe4c2e33913b1e4eaed452755ada71624d49575bd60ba87c8f6c0aa2aa487f"
LOCKED_TEST_ID_SHA = "d51585762287327aeadb4b9bb63c43001af7a35f2e9c4dd25ac7903bb138859a"
LOCKED_THRESHOLD = 0.18811216011696025


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def independent_metrics(y_true, y_pred, probs) -> dict:
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))
    return {
        "Accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "Precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "Recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "F1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "PR-AUC": round(float(average_precision_score(y_true, probs)), 4),
        "ROC-AUC": round(float(roc_auc_score(y_true, probs)), 4),
        "Balanced Accuracy": round(float(balanced_accuracy_score(y_true, y_pred)), 4),
        "TN": tn,
        "FP": fp,
        "FN": fn,
        "TP": tp,
    }


def independent_bootstrap_f1_roc(y_true, y_pred, probs, n_boot=10000, seed=42) -> dict:
    rng = np.random.default_rng(seed)
    yt = np.asarray(y_true, dtype=int)
    yp = np.asarray(y_pred, dtype=int)
    pr = np.asarray(probs, dtype=float)
    i0 = np.where(yt == 0)[0]
    i1 = np.where(yt == 1)[0]
    f1s = np.empty(n_boot, dtype=float)
    rocs = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        idx = np.concatenate([rng.choice(i0, len(i0), replace=True), rng.choice(i1, len(i1), replace=True)])
        ytb, ypb, prb = yt[idx], yp[idx], pr[idx]
        tp = int(np.sum((ytb == 1) & (ypb == 1)))
        fp = int(np.sum((ytb == 0) & (ypb == 1)))
        fn = int(np.sum((ytb == 1) & (ypb == 0)))
        denom = 2 * tp + fp + fn
        f1s[b] = (2 * tp / denom) if denom > 0 else np.nan
        rocs[b] = float(roc_auc_score(ytb, prb))
    return {
        "F1_CI95": (round(float(np.nanpercentile(f1s, 2.5)), 4), round(float(np.nanpercentile(f1s, 97.5)), 4)),
        "ROC_CI95": (round(float(np.nanpercentile(rocs, 2.5)), 4), round(float(np.nanpercentile(rocs, 97.5)), 4)),
    }


def main() -> int:
    sys.path.insert(0, str(ROOT / "03_GIAO_DIEN"))
    import predict as app_predict

    norm = app_predict.normalize_text

    # 1. Verify locked model SHA-256 and threshold
    model_path = ROOT / "01_TRAIN_MODEL/outputs/best_model.joblib"
    model_sha = sha256_bytes(model_path.read_bytes())
    assert model_sha == LOCKED_MODEL_SHA, f"Model SHA mismatch: {model_sha}"
    art = joblib.load(model_path)
    pipe = art["pipeline"]
    thr = float(art["threshold"])
    assert abs(thr - LOCKED_THRESHOLD) < 1e-12, f"Threshold mismatch: {thr}"
    print(f"[PASS] Locked model SHA-256 & threshold verified: {model_sha[:16]}... | thr={thr}")

    # 2. Independent HateXplain filtering (20,148 -> 9,055 -> 7,159 -> 7,139)
    raw = json.loads((ROOT / "00_DU_LIEU/raw/HateXplain/dataset.json").read_text(encoding="utf-8"))
    assert len(raw) == 20148
    non_gab = {k: v for k, v in raw.items() if not k.endswith("_gab")}
    assert len(non_gab) == 9055, f"Expected 9055 non-Gab, got {len(non_gab)}"

    kept_rows = []
    excl_ngoai = []
    excl_kdt = []
    for pid, rec in non_gab.items():
        text = " ".join(rec["post_tokens"])
        anns = rec["annotators"]
        lbl_counts = Counter(a["label"] for a in anns)
        top_lbl, top_cnt = lbl_counts.most_common(1)[0]
        if top_cnt < 2:
            continue
        if top_lbl == "normal":
            kept_rows.append({"id": pid, "text": text, "label": 0, "type": "none"})
            continue
        t_counts = Counter(t for a in anns for t in set(a["target"]) if t != "None")
        maj_targets = {t for t, c in t_counts.items() if c >= 2}
        if not maj_targets:
            excl_kdt.append({"id": pid, "text": text})
            continue
        has_race = bool(maj_targets & RACE_TARGETS)
        has_gender = bool(maj_targets & GENDER_TARGETS)
        if not (has_race or has_gender):
            excl_ngoai.append({"id": pid, "text": text})
            continue
        tp_name = "both" if (has_race and has_gender) else ("race" if has_race else "gender")
        kept_rows.append({"id": pid, "text": text, "label": 1, "type": tp_name})

    df_kept = pd.DataFrame(kept_rows)
    assert len(df_kept) == 7159, f"Expected 7159 kept, got {len(df_kept)}"
    assert len(excl_ngoai) == 1035 and len(excl_kdt) == 612
    print(f"[PASS] HateXplain filtering: 20,148 -> 9,055 -> {len(df_kept)} (excluded: {len(excl_ngoai)} out-of-scope, {len(excl_kdt)} no-consensus)")

    # 3. Independent deduplication -> 7,139 & stratified 70/15/15 split -> SHA-256 Test IDs
    df_kept["text_clean"] = df_kept["text"].map(norm)
    dedup_rows = []
    for _, grp in df_kept.groupby("text_clean", sort=True):
        if grp["label"].nunique() > 1:
            continue
        dedup_rows.append(grp.sort_values("id", ascending=True).iloc[0])
    df_clean = pd.DataFrame(dedup_rows).sort_values("id", ascending=True).reset_index(drop=True)
    assert len(df_clean) == 7139, f"Expected 7139 clean, got {len(df_clean)}"

    strata = df_clean["label"].astype(str) + "_" + df_clean["type"].astype(str)
    df_tr, df_tmp = train_test_split(df_clean, test_size=0.30, random_state=SEED, stratify=strata)
    strata_tmp = df_tmp["label"].astype(str) + "_" + df_tmp["type"].astype(str)
    df_va, df_te = train_test_split(df_tmp, test_size=0.50, random_state=SEED, stratify=strata_tmp)
    assert (len(df_tr), len(df_va), len(df_te)) == (4997, 1071, 1071)

    # Leakage checks: zero ID or text_clean overlap across Train / Val / Test
    assert not (set(df_tr["id"]) & set(df_va["id"]))
    assert not (set(df_tr["id"]) & set(df_te["id"]))
    assert not (set(df_va["id"]) & set(df_te["id"]))
    assert not (set(df_tr["text_clean"]) & set(df_va["text_clean"]))
    assert not (set(df_tr["text_clean"]) & set(df_te["text_clean"]))
    assert not (set(df_va["text_clean"]) & set(df_te["text_clean"]))

    test_id_sha = sha256_bytes("\n".join(sorted(df_te["id"].astype(str))).encode("utf-8"))
    assert test_id_sha == LOCKED_TEST_ID_SHA, f"Test ID SHA mismatch: {test_id_sha}"
    print(f"[PASS] Clean={len(df_clean)} | Split=4997/1071/1071 | Zero ID/text overlap | Test ID SHA-256 verified")

    # 4. Recompute Validation & Test metrics + Bootstrap CI
    p_va = pipe.predict_proba(df_va["text_clean"].tolist())[:, 1]
    m_va = independent_metrics(df_va["label"].to_numpy(), (p_va >= thr).astype(int), p_va)
    p_te = pipe.predict_proba(df_te["text_clean"].tolist())[:, 1]
    m_te = independent_metrics(df_te["label"].to_numpy(), (p_te >= thr).astype(int), p_te)
    ci_te = independent_bootstrap_f1_roc(df_te["label"].to_numpy(), (p_te >= thr).astype(int), p_te, n_boot=10000, seed=SEED)

    assert m_te["F1"] == 0.6376 and m_te["Precision"] == 0.5266 and m_te["Recall"] == 0.8077
    assert m_te["ROC-AUC"] == 0.8732 and m_te["PR-AUC"] == 0.6132
    assert (m_te["TN"], m_te["FP"], m_te["FN"], m_te["TP"]) == (712, 151, 40, 168)
    print(f"[PASS] Validation: {m_va}")
    print(f"[PASS] Test:       {m_te} | CI95={ci_te}")

    # 5. Recompute MLMA (full 5,588; clean 4,894; primary subset 3,001)
    df_mlma = pd.read_csv(ROOT / "00_DU_LIEU/raw/hate_speech_mlma/en_dataset_with_stop_words.csv", encoding="utf-8")
    df_mlma["mlma_label"] = (df_mlma["sentiment"].astype(str).str.strip() != "normal").astype(int)
    df_mlma["mo_ho"] = df_mlma["sentiment"].astype(str).str.strip().apply(lambda s: ("normal" in s.split("_")) and (s != "normal"))

    def clean_mlma(v):
        s = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), str(v))
        s = re.sub(r"@URL\b", " ", s.replace("\\n", " ").replace("\\t", " "), flags=re.I)
        return norm(s)

    df_mlma["text_clean"] = df_mlma["tweet"].map(clean_mlma)
    hx_all = set(df_clean["text_clean"])
    df_m1 = df_mlma[(~df_mlma["text_clean"].isin(hx_all)) & (df_mlma["text_clean"].str.strip() != "")].copy()
    m_rows = []
    for _, g in df_m1.groupby("text_clean", sort=True):
        if g["mlma_label"].nunique() > 1:
            continue
        m_rows.append(g.sort_values("HITId", ascending=True).iloc[0])
    df_m_valid = pd.DataFrame(m_rows).reset_index(drop=True)
    assert len(df_m_valid) == 5588

    p_m_full = pipe.predict_proba(df_m_valid["text_clean"].tolist())[:, 1]
    m_m_full = independent_metrics(df_m_valid["mlma_label"].to_numpy(), (p_m_full >= thr).astype(int), p_m_full)

    df_m_clean = df_m_valid[~df_m_valid["mo_ho"]].reset_index(drop=True)
    p_m_clean = pipe.predict_proba(df_m_clean["text_clean"].tolist())[:, 1]
    m_m_clean = independent_metrics(df_m_clean["mlma_label"].to_numpy(), (p_m_clean >= thr).astype(int), p_m_clean)

    mask_sub = (df_m_valid["mlma_label"] == 0) | (df_m_valid["target"].isin(["origin", "gender"]))
    df_m_sub = df_m_valid[mask_sub & (~df_m_valid["mo_ho"])].reset_index(drop=True)
    p_m_sub = pipe.predict_proba(df_m_sub["text_clean"].tolist())[:, 1]
    m_m_sub = independent_metrics(df_m_sub["mlma_label"].to_numpy(), (p_m_sub >= thr).astype(int), p_m_sub)
    assert len(df_m_sub) == 3001 and m_m_sub["ROC-AUC"] == 0.5797 and m_m_full["ROC-AUC"] == 0.5532
    print(f"[PASS] MLMA full (N=5588):  {m_m_full}")
    print(f"[PASS] MLMA clean (N={len(df_m_clean)}): {m_m_clean}")
    print(f"[PASS] MLMA subset (N=3001): {m_m_sub}")

    # 6. Excluded tweets flag rates (13.43% / 32.03%)
    r_ngoai = round(100.0 * float((pipe.predict_proba([norm(r["text"]) for r in excl_ngoai])[:, 1] >= thr).mean()), 2)
    r_kdt = round(100.0 * float((pipe.predict_proba([norm(r["text"]) for r in excl_kdt])[:, 1] >= thr).mean()), 2)
    assert abs(r_ngoai - 13.43) < 0.01 and abs(r_kdt - 32.03) < 0.01
    print(f"[PASS] Excluded tweets flag rate: out-of-scope={r_ngoai}% | no-consensus={r_kdt}%")

    # 7. 30-sentence Web (predict_active) vs Notebook (pipe_khoa) parity using kiemthu.csv + tweets_demo.csv
    df_kt = pd.read_csv(ROOT / "00_DU_LIEU/demo/kiemthu.csv", encoding="utf-8")
    df_dm = pd.read_csv(ROOT / "00_DU_LIEU/demo/tweets_demo.csv", encoding="utf-8")
    sample_30 = df_kt["tweet"].head(15).tolist() + df_dm["tweet"].head(15).tolist()
    assert len(sample_30) == 30
    web_rows = app_predict.predict_active(model_path, sample_30)
    nb_probs = pipe.predict_proba([norm(s) for s in sample_30])[:, 1]
    nb_preds = (nb_probs >= thr).astype(int)
    max_diff = 0.0
    matched = 0
    for wr, p_nb, y_nb in zip(web_rows, nb_probs, nb_preds):
        diff = abs(float(wr["probability"]) - float(p_nb))
        max_diff = max(max_diff, diff)
        if int(wr["predicted_label"]) == int(y_nb) and diff < 1e-9:
            matched += 1
    assert matched == 30, f"Expected 30/30 parity, got {matched}/30"
    print(f"[PASS] 30-sentence Web vs Notebook parity: {matched}/30 | max prob diff={max_diff:.2e}")
    print("\nALL INDEPENDENT AUDIT CHECKS PASSED (0 discrepancies > 0.0001).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
