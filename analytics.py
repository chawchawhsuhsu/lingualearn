"""Data-mining pipeline (blueprint section 10): feature table, K-Means clustering, progress classifier.

Design rules followed here
  * one row per learner for a defined window; identifiers are replaced by a pseudonymous key and are
    never used as model features
  * features for the progress classifier only use records dated on/before the prediction point; the
    target is built from the NEXT assessment only
  * train/test split is by learner (GroupShuffleSplit) -> no learner appears on both sides
  * results are exploratory/advisory and are reported with the sample sizes behind them
"""
import hashlib
import json

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support, silhouette_score
from sklearn.model_selection import GroupKFold, GroupShuffleSplit, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

import db
from config import ANALYTICS_VERSION, PROGRESS_DELTA, PSEUDO_SALT
from utils import now_iso, now_utc

CLUSTER_FEATURES = ["practice_days_per_week", "completed_activities", "vocab_pct", "grammar_pct",
                    "trend", "lessons_completed"]
FEATURE_LABELS = {
    "practice_days_per_week": "practice days/week", "completed_activities": "completed activities",
    "vocab_pct": "vocabulary score", "grammar_pct": "grammar score", "trend": "score trend",
    "lessons_completed": "lessons completed"}
PROGRESS_FEATURES = ["score_prev", "score_last", "delta_prev", "vocab_last", "grammar_last",
                     "gap_days", "act_count", "act_avg_pct", "act_days_per_week"]
CLASSES = ["declined / needs review", "maintained", "improved"]
MIN_SAMPLES, MIN_PER_CLASS = 40, 6

DATA_DICTIONARY = pd.DataFrame([
    ("learner_key", "Pseudonymous 8-char hash of the user id (never the id/name/email)", "-"),
    ("practice_days_per_week", "Distinct days with >=1 activity attempt in the window / window weeks", "activity_attempts"),
    ("completed_activities", "Number of activity attempts in the window", "activity_attempts"),
    ("avg_activity_pct", "Mean activity score (0-1) in the window", "activity_attempts"),
    ("vocab_pct / grammar_pct", "Latest diagnostic score per skill (0-1)", "assessment_results"),
    ("trend", "Latest minus first diagnostic overall score (0-1); missing if only 1 attempt (median-imputed)", "assessment_attempts"),
    ("lessons_completed", "Completed tutor lessons", "bookings"),
    ("score_prev / score_last / delta_prev", "Overall diagnostic %: previous, latest, and their difference", "assessment_attempts"),
    ("gap_days / act_count / act_avg_pct / act_days_per_week", "Practice between the previous and latest diagnostic", "activity_attempts"),
    ("TARGET progress_category", f"Change from latest to NEXT diagnostic: >= +{PROGRESS_DELTA:.0%} improved, "
                                 f"<= -{PROGRESS_DELTA:.0%} declined/needs review, otherwise maintained", "assessment_attempts"),
], columns=["Field", "Definition", "Source"])


def pseudo_key(uid: int) -> str:
    return hashlib.sha256(f"{PSEUDO_SALT}-{uid}".encode()).hexdigest()[:8]


# ------------------------------------------------------------------ raw tables
def _read(sql, params=()):
    with db.session() as c:
        return pd.read_sql_query(sql, c, params=params)


def assessment_table() -> pd.DataFrame:
    df = _read(
        "SELECT a.id AS attempt_id, a.student_id, a.submitted_at, a.total_score, a.max_score, "
        "SUM(CASE WHEN r.skill='vocabulary' THEN r.score ELSE 0 END) v_s, "
        "SUM(CASE WHEN r.skill='vocabulary' THEN r.max_score ELSE 0 END) v_m, "
        "SUM(CASE WHEN r.skill='grammar' THEN r.score ELSE 0 END) g_s, "
        "SUM(CASE WHEN r.skill='grammar' THEN r.max_score ELSE 0 END) g_m "
        "FROM assessment_attempts a JOIN assessment_results r ON r.attempt_id=a.id "
        "GROUP BY a.id ORDER BY a.student_id, a.submitted_at")
    if df.empty:
        return df.assign(ts=pd.Series(dtype="datetime64[ns]"), pct=pd.Series(dtype=float),
                         v_pct=pd.Series(dtype=float), g_pct=pd.Series(dtype=float))
    df["ts"] = pd.to_datetime(df["submitted_at"], format="%Y-%m-%dT%H:%M:%S")
    df["pct"] = df["total_score"] / df["max_score"]
    df["v_pct"] = np.where(df["v_m"] > 0, df["v_s"] / df["v_m"].replace(0, np.nan), np.nan)
    df["g_pct"] = np.where(df["g_m"] > 0, df["g_s"] / df["g_m"].replace(0, np.nan), np.nan)
    return df


def activity_table() -> pd.DataFrame:
    df = _read("SELECT student_id, completed_at, score, max_score FROM activity_attempts")
    if df.empty:
        return df.assign(ts=pd.Series(dtype="datetime64[ns]"), pct=pd.Series(dtype=float), day=pd.Series(dtype=str))
    df["ts"] = pd.to_datetime(df["completed_at"], format="%Y-%m-%dT%H:%M:%S")
    df["pct"] = df["score"] / df["max_score"]
    df["day"] = df["ts"].dt.strftime("%Y-%m-%d")
    return df


def _students(include_synthetic: bool) -> pd.DataFrame:
    sql = "SELECT id AS student_id, is_synthetic FROM users WHERE role='student' AND is_active=1"
    if not include_synthetic:
        sql += " AND is_synthetic=0"
    return _read(sql)


# ------------------------------------------------------------------ Experiment A
def student_feature_table(window_weeks: int = 12, include_synthetic: bool = True) -> pd.DataFrame:
    students = _students(include_synthetic)
    att, act = assessment_table(), activity_table()
    cutoff = pd.Timestamp(now_utc().replace(tzinfo=None)) - pd.Timedelta(weeks=window_weeks)
    act_w = act[act["ts"] >= cutoff]
    a = act_w.groupby("student_id").agg(completed_activities=("pct", "size"), avg_activity_pct=("pct", "mean"),
                                        active_days=("day", "nunique")).reset_index()
    s = att.groupby("student_id").agg(n_assessments=("pct", "size"), first_pct=("pct", "first"),
                                      last_pct=("pct", "last"), vocab_pct=("v_pct", "last"),
                                      grammar_pct=("g_pct", "last")).reset_index()
    s["trend"] = np.where(s["n_assessments"] >= 2, s["last_pct"] - s["first_pct"], np.nan)
    lessons = _read("SELECT student_id, COUNT(*) AS lessons_completed FROM bookings "
                    "WHERE status='completed' GROUP BY student_id")
    df = students.merge(s, on="student_id", how="inner").merge(a, on="student_id", how="left") \
                 .merge(lessons, on="student_id", how="left")
    for col in ("completed_activities", "active_days", "lessons_completed"):
        df[col] = df[col].fillna(0)
    df["practice_days_per_week"] = df["active_days"] / window_weeks
    df["learner_key"] = df["student_id"].map(pseudo_key)
    return df.reset_index(drop=True)


def cluster_learners(df: pd.DataFrame, k_min: int = 2, k_max: int = 6, seed: int = 42, k: int = None) -> dict:
    n = len(df)
    if n < 12:
        return {"ok": False, "reason": f"Need at least 12 learners with a diagnostic result (have {n})."}
    X_all = df[CLUSTER_FEATURES].astype(float)
    used, excluded = [], []          # guard: near-constant features only create outlier clusters
    for f in CLUSTER_FEATURES:
        col = X_all[f].round(6)
        if col.nunique(dropna=True) > 1 and (col != col.mode().iloc[0]).mean() >= 0.05:
            used.append(f)
        else:
            excluded.append(f)
    if len(used) < 2:
        return {"ok": False, "reason": "Fewer than two informative features are available."}
    X = X_all[used]
    n_missing = int(X.isna().sum().sum())
    Xs = Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]).fit_transform(X)
    k_max = min(k_max, n - 1)
    min_size = max(3, int(0.03 * n))
    sil = []
    for kk in range(k_min, k_max + 1):
        lab = KMeans(n_clusters=kk, n_init=10, random_state=seed).fit_predict(Xs)
        smallest = int(np.bincount(lab).min())
        sil.append({"k": kk, "silhouette": float(silhouette_score(Xs, lab)), "smallest cluster": smallest,
                    "eligible": smallest >= min_size})
    sil_df = pd.DataFrame(sil)
    elig = sil_df[sil_df["eligible"]]
    pool = elig if len(elig) else sil_df.head(1)
    best_k = int(k or pool.loc[pool["silhouette"].idxmax(), "k"])
    km = KMeans(n_clusters=best_k, n_init=10, random_state=seed).fit(Xs)
    labels = km.labels_
    centers = pd.DataFrame(km.cluster_centers_, columns=used)
    desc = {}
    for ci in range(best_k):
        z = centers.loc[ci]
        top = z.reindex(z.abs().sort_values(ascending=False).index)[:2]
        parts = [f"{'higher' if v > 0 else 'lower'} {FEATURE_LABELS[f]}" for f, v in top.items() if abs(v) >= 0.4]
        desc[ci] = ", ".join(parts) if parts else "close to the overall average"
    prof = df[used].assign(cluster=labels).groupby("cluster").mean().round(3)
    prof.insert(0, "learners", pd.Series(labels).value_counts().sort_index())
    prof["what stands out"] = pd.Series(desc)
    xy = PCA(n_components=2, random_state=seed).fit_transform(Xs)
    plot_df = pd.DataFrame({"PC1": xy[:, 0], "PC2": xy[:, 1], "cluster": [f"Cluster {c}" for c in labels]})
    return {"ok": True, "k": best_k, "silhouette": sil_df, "labels": labels, "profile": prof, "descriptions": desc,
            "plot": plot_df, "n": n, "n_missing_imputed": n_missing, "features_used": used,
            "features_excluded": excluded, "min_cluster_size_rule": min_size,
            "silhouette_selected": float(sil_df.loc[sil_df["k"] == best_k, "silhouette"].iloc[0])}


# ------------------------------------------------------------------ Experiment B
def _progress_features(prev, last, acts) -> dict:
    gap_days = max((last["ts"] - prev["ts"]).total_seconds() / 86400, 1.0)
    if acts is not None and len(acts):
        a = acts[(acts["ts"] > prev["ts"]) & (acts["ts"] <= last["ts"])]       # nothing after `last`
    else:
        a = pd.DataFrame(columns=["pct", "day"])
    return {"score_prev": prev["pct"], "score_last": last["pct"], "delta_prev": last["pct"] - prev["pct"],
            "vocab_last": last["v_pct"], "grammar_last": last["g_pct"], "gap_days": gap_days,
            "act_count": len(a), "act_avg_pct": float(a["pct"].mean()) if len(a) else np.nan,
            "act_days_per_week": a["day"].nunique() / (gap_days / 7) if len(a) else 0.0}


def label_progress(delta: float) -> str:
    if delta >= PROGRESS_DELTA:
        return "improved"
    if delta <= -PROGRESS_DELTA:
        return "declined / needs review"
    return "maintained"


def build_progress_samples(include_synthetic: bool = True) -> pd.DataFrame:
    keep = set(_students(include_synthetic)["student_id"])
    att, act = assessment_table(), activity_table()
    att = att[att["student_id"].isin(keep)]
    act_by = {sid: g for sid, g in act.groupby("student_id")}
    rows = []
    for sid, g in att.groupby("student_id"):
        g = g.sort_values("ts").reset_index(drop=True)
        for i in range(len(g) - 2):
            prev, last, nxt = g.iloc[i], g.iloc[i + 1], g.iloc[i + 2]
            row = _progress_features(prev, last, act_by.get(sid))
            row.update({"student_id": sid, "delta_next": nxt["pct"] - last["pct"],       # audit only, NOT a feature
                        "target": label_progress(nxt["pct"] - last["pct"])})
            rows.append(row)
    return pd.DataFrame(rows)


def latest_feature_rows(include_synthetic: bool = True) -> pd.DataFrame:
    """Current-state features (last two diagnostics) for learners with >= 2 attempts."""
    keep = set(_students(include_synthetic)["student_id"])
    att, act = assessment_table(), activity_table()
    att = att[att["student_id"].isin(keep)]
    act_by = {sid: g for sid, g in act.groupby("student_id")}
    rows = []
    for sid, g in att.groupby("student_id"):
        g = g.sort_values("ts").reset_index(drop=True)
        if len(g) >= 2:
            r = _progress_features(g.iloc[-2], g.iloc[-1], act_by.get(sid))
            r["student_id"] = sid
            rows.append(r)
    return pd.DataFrame(rows)


def _models(seed):
    imp = lambda: SimpleImputer(strategy="median")
    return {
        "Baseline (most frequent)": Pipeline([("imp", imp()), ("m", DummyClassifier(strategy="most_frequent"))]),
        "Decision Tree": Pipeline([("imp", imp()), ("m", DecisionTreeClassifier(max_depth=4, min_samples_leaf=5,
                                                                              class_weight="balanced", random_state=seed))]),
        "Random Forest": Pipeline([("imp", imp()), ("m", RandomForestClassifier(n_estimators=200, min_samples_leaf=3,
                                                                              class_weight="balanced_subsample",
                                                                              random_state=seed, n_jobs=1))]),
        "Gradient Boosting": Pipeline([("imp", imp()), ("m", GradientBoostingClassifier(random_state=seed))]),
    }


def train_progress_models(samples: pd.DataFrame, seed: int = 42) -> dict:
    n = len(samples)
    if n < MIN_SAMPLES:
        return {"ok": False, "reason": f"Only {n} labelled samples; at least {MIN_SAMPLES} are needed "
                                       "(each learner needs >= 3 diagnostic attempts). Treat as not yet feasible."}
    counts = samples["target"].value_counts()
    if len(counts) < 2 or counts.min() < MIN_PER_CLASS:
        return {"ok": False, "reason": f"Class distribution too thin for training: {counts.to_dict()} "
                                       f"(need >= {MIN_PER_CLASS} per class)."}
    X, y, groups = samples[PROGRESS_FEATURES], samples["target"], samples["student_id"]
    split = None
    for s in range(seed, seed + 20):
        tr, te = next(GroupShuffleSplit(n_splits=1, test_size=0.3, random_state=s).split(X, y, groups))
        if set(y.iloc[tr]) == set(y) and y.iloc[te].nunique() >= 2:
            split = (tr, te)
            break
    if split is None:
        return {"ok": False, "reason": "Could not build a learner-level split containing all classes."}
    tr, te = split
    labels = [c for c in CLASSES if c in set(y)]
    rows, cms, fitted = [], {}, {}
    cv = GroupKFold(n_splits=min(5, groups.iloc[tr].nunique()))
    for name, pipe in _models(seed).items():
        cv_f1 = float(np.mean(cross_val_score(pipe, X.iloc[tr], y.iloc[tr], groups=groups.iloc[tr],
                                              cv=cv, scoring="f1_macro")))
        pipe.fit(X.iloc[tr], y.iloc[tr])
        pred = pipe.predict(X.iloc[te])
        p, r, f, _ = precision_recall_fscore_support(y.iloc[te], pred, labels=labels, average="macro", zero_division=0)
        rows.append({"model": name, "accuracy": accuracy_score(y.iloc[te], pred), "macro precision": p,
                     "macro recall": r, "macro F1 (test)": f, "macro F1 (CV on train)": cv_f1})
        cms[name] = pd.DataFrame(confusion_matrix(y.iloc[te], pred, labels=labels),
                                 index=[f"actual: {l}" for l in labels], columns=[f"pred: {l}" for l in labels])
        fitted[name] = pipe
    res = pd.DataFrame(rows).set_index("model")
    cand = res.drop(index="Baseline (most frequent)")
    best = cand["macro F1 (CV on train)"].idxmax()          # chosen on TRAIN-side CV, reported on held-out test
    imp = None
    mdl = fitted[best].named_steps["m"]
    if hasattr(mdl, "feature_importances_"):
        imp = pd.Series(mdl.feature_importances_, index=PROGRESS_FEATURES).sort_values(ascending=False)
    return {"ok": True, "results": res, "confusion": cms, "best": best, "model": fitted[best], "labels": labels,
            "importance": imp, "n_samples": n, "n_learners": int(groups.nunique()),
            "n_train": len(tr), "n_test": len(te), "class_distribution": counts.to_dict(),
            "test_distribution": y.iloc[te].value_counts().to_dict()}


# ------------------------------------------------------------------ persist
def save_model_run(task, model_name, window, n_samples, metrics) -> int:
    return db.execute("INSERT INTO model_runs(task,model_name,version,training_window,n_samples,metrics,created_at)"
                      " VALUES(?,?,?,?,?,?,?)",
                      (task, model_name, ANALYTICS_VERSION, window, int(n_samples), json.dumps(metrics, default=float), now_iso()))


def prof_sizes(clus) -> dict:
    return {f"cluster_{k}": int(v) for k, v in clus["profile"]["learners"].items()}


def generate_progress_records(window_weeks: int = 12, include_synthetic: bool = True) -> dict:
    """Run clustering + classification, store ModelRun rows and one ProgressRecord per learner."""
    feats = student_feature_table(window_weeks, include_synthetic)
    clus = cluster_learners(feats)
    clf = train_progress_models(build_progress_samples(include_synthetic))
    window = f"last {window_weeks} weeks to {now_utc().strftime('%Y-%m-%d')}"
    run_c = run_p = None
    if clus["ok"]:
        run_c = save_model_run("clustering", f"KMeans(k={clus['k']})", window, clus["n"],
                               {"silhouette": clus["silhouette_selected"], "sizes": prof_sizes(clus)})
    if clf["ok"]:
        best = clf["best"]
        run_p = save_model_run("progress_classification", best, window, clf["n_samples"],
                               {"macro_f1_test": float(clf["results"].loc[best, "macro F1 (test)"]),
                                "accuracy": float(clf["results"].loc[best, "accuracy"]),
                                "n_learners": clf["n_learners"]})
    proba_by = {}
    if clf["ok"]:
        live = latest_feature_rows(include_synthetic)
        if len(live):
            P = clf["model"].predict_proba(live[PROGRESS_FEATURES])
            classes = list(clf["model"].classes_)
            for i, sid in enumerate(live["student_id"]):
                proba_by[int(sid)] = {c: round(float(P[i][j]), 3) for j, c in enumerate(classes)}
    ts, rows = now_iso(), []
    for i, r in feats.iterrows():
        sid = int(r["student_id"])
        cl = f"Cluster {clus['labels'][i]}: {clus['descriptions'][clus['labels'][i]]}" if clus["ok"] else ""
        pr = proba_by.get(sid, {})
        top = max(pr, key=pr.get) if pr else ""
        rows.append((sid, window, json.dumps({k: (None if pd.isna(r[k]) else round(float(r[k]), 4))
                                              for k in CLUSTER_FEATURES}), cl, top, json.dumps(pr), run_p or run_c, ts))
    with db.session() as c:
        c.executemany("INSERT INTO progress_records(student_id,period,metrics,cluster_label,predicted_category,"
                      "probabilities,model_run_id,generated_at) VALUES(?,?,?,?,?,?,?,?)", rows)
    return {"records": len(rows), "clustering": clus["ok"], "classification": clf["ok"],
            "reason": clf.get("reason", "") if not clf["ok"] else clus.get("reason", "")}


def latest_progress_record(student_id: int):
    r = db.fetch_one("SELECT * FROM progress_records WHERE student_id=? ORDER BY generated_at DESC, id DESC LIMIT 1",
                     (student_id,))
    if r:
        r["probabilities"] = json.loads(r["probabilities"] or "{}")
        r["metrics"] = json.loads(r["metrics"] or "{}")
    return r
