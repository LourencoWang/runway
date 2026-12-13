# Runway v5: feature engineering, Optuna tuning and MLflow tracking, on v4's training (2012-2022) and validation (2023)
# companies only. Tuning never sees 2023: every trial is scored on rolling year-ahead checks inside the training years
# (train to 2019 -> 2020, to 2020 -> 2021, to 2021 -> 2022). 2023 is scored once per feature set at the end.
# Run in Colab (Drive mounted, v4's functions not needed):  exec(requests.get(GH + "v5/tune.py").text)
# Writes ROOT/v5/mlflow (tracking database and artifacts) and ROOT/v5/tune_results.json; prints RUNWAY_TUNE lines.
import os, json, shutil, subprocess, time, datetime as dt, numpy as np, pandas as pd
subprocess.run("pip -q install optuna mlflow", shell=True, check=True)
import optuna, mlflow, lightgbm as lgb
from sklearn.metrics import roc_auc_score
ROOT = "/content/drive/MyDrive/runway_v4"; P1 = f"{ROOT}/v5"
N_TRIALS = globals().get("N_TRIALS", 150)
OUT = {}
def say(k, v): OUT[k] = v; print("RUNWAY_TUNE:" + json.dumps({k: v}, default=str), flush=True)

# ---------- data: v4 rows up to 2023 + phase 1 inputs (+ petitions when The Gazette download is complete)
d = pd.read_pickle(f"{ROOT}/features_12m.pkl"); d["filed_d"] = pd.to_datetime(d["filed"]).dt.date
d = d[d["filed_d"] <= dt.date(2023, 12, 31)]
X1 = pd.read_pickle(f"{P1}/phase1_features.pkl").drop(columns=["p1_miss"], errors="ignore")
df = d.merge(X1, on=["company_number", "made_up", "filed"], how="left").reset_index(drop=True)
df["year"] = pd.to_datetime(df["filed"]).dt.year
gz_months = len([f for f in os.listdir(f"{P1}/gazette")]) if os.path.exists(f"{P1}/gazette") else 0
if gz_months >= 191 and os.path.exists(f"{P1}/gazette.jsonl"):
    gz = pd.read_json(f"{P1}/gazette.jsonl", lines=True); gz = gz[gz["code"].astype(str) == "2450"].dropna(subset=["company_number"])
    gz["published"] = pd.to_datetime(gz["published"]).dt.date; pm = gz.groupby("company_number")["published"].apply(list).to_dict()
    df["petition_24m"] = [sum(1 for p in pm.get(c, []) if f - dt.timedelta(days=731) <= p < f) for c, f in zip(df["company_number"], df["filed_d"])]
say("data", {"rows": len(df), "failed": int(df["label"].sum()), "gazette_months": gz_months, "petitions": "petition_24m" in df})

# ---------- feature engineering: Companies House specific combinations
num = lambda c: pd.to_numeric(df[c], errors="coerce") if c in df else pd.Series(np.nan, index=df.index)
def safe_div(a, b): return (a / b.where(b != 0)).replace([np.inf, -np.inf], np.nan)
ta = num("fixed").fillna(0) + num("current"); emp = num("employees")
E = pd.DataFrame(index=df.index)
E["log_ta"] = np.log1p(ta.clip(lower=0)); E["log_emp"] = np.log1p(emp.clip(lower=0))
E["ta_per_emp"] = safe_div(ta, emp.where(emp > 0)); E["cl_per_emp"] = safe_div(num("cl"), emp.where(emp > 0))
E["equity_per_emp"] = safe_div(num("equity"), emp.where(emp > 0))
E["cash_ratio"] = safe_div(num("cash"), num("cl")); E["debtors_cl"] = safe_div(num("debtors"), num("cl"))
E["ltdebt_ta"] = safe_div(num("cd").fillna(0), ta); E["prov_ta"] = safe_div(num("prov").fillna(0), ta)
E["neg_equity"] = (num("equity") < 0).astype(float).where(num("equity").notna())
E["neg_equity_young"] = E["neg_equity"] * (num("age") < 3).astype(float)
E["lev_x_late"] = num("X2") * np.log1p(num("days_late").clip(lower=0))
E["late_streak"] = ((num("days_late") > 0) & (num("prev_days_late") > 0)).astype(float)
E["creditors_outpace_assets"] = num("g_cl") - num("g_ta")
E["equity_eroding"] = ((num("d_equity_ta") < 0) & (num("X10") < 0.2)).astype(float).where(num("d_equity_ta").notna())
E["tax_x_late"] = num("tax_ta") * (num("days_late") > 0)
E["director_churn"] = safe_div(num("tm01_24m"), num("n_directors"))
flags = [num("days_late") > 0, num("conf_late_24m") > 0, num("gaz1_24m") > 0, num("tm01_24m") > 0, num("ad01_24m") > 0,
         num("aud_24m") > 0, num("kind_down") == 1, num("period_odd") == 1] + ([num("petition_24m") > 0] if "petition_24m" in df else [])
E["filing_distress_count"] = sum(f.astype(float) for f in flags)
# where a company sits among its own sector's training companies (0 to 1), fit on training years only
REL = ["X2", "X10", "X40", "X4", "X51", "cash_change", "tax_ta", "delay_days"]
train_mask = df["filed_d"] <= dt.date(2022, 12, 31)
for c in REL + ["log_ta", "log_emp"]:
    v = E[c] if c in E else num(c); out = pd.Series(np.nan, index=df.index)
    for s, idx in df.groupby("sector").groups.items():
        ref = np.sort(v[idx][train_mask[idx]].dropna().values)
        if len(ref) < 50: continue
        x = v[idx]; out[idx] = np.where(x.notna(), np.searchsorted(ref, x.fillna(0), side="right") / len(ref), np.nan)
    E[f"{c}_sector_pct"] = out
df = pd.concat([df, E], axis=1)
ENG = list(E.columns)
say("engineered_inputs", ENG)

import pickle
V4 = [c for c in pickle.load(open(f"{ROOT}/model_v4.pkl", "rb"))["cols"] if c not in ("bank_rate", "bank_rate_chg")]
P1C = ["d_equity_ta", "g_ta", "g_current", "g_cl", "g_debtors", "employees", "g_emp", "tax_ta", "tax_cl", "g_tax", "dirloan_ta",
       "turnover_ta", "margin", "roa", "delay_days", "delay_prev", "delay_trend", "period_m", "period_odd", "kind_down", "n_prev_accts", "aa01_24m"]
P1C += ["petition_24m"] if "petition_24m" in df else []
SETS = {"v4_no_bank_rate": V4, "plus_phase1": V4 + P1C, "plus_phase1_engineered": V4 + P1C + ENG}

Xf = lambda z, c: z[c].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], [1e12, -1e12])
tr = df[train_mask].reset_index(drop=True); va = df[~train_mask].reset_index(drop=True)
FOLDS = [(tr[tr["year"] <= y - 1], tr[tr["year"] == y]) for y in (2020, 2021, 2022)]
def cv(params, cols):
    aucs = []
    for a, b in FOLDS:
        m = lgb.LGBMClassifier(**params, verbose=-1, random_state=0).fit(Xf(a, cols), a["label"])
        aucs.append(roc_auc_score(b["label"], m.predict_proba(Xf(b, cols))[:, 1]))
    return float(np.mean(aucs)), aucs
DEFAULT = dict(num_leaves=15, n_estimators=400, learning_rate=0.03, min_child_samples=200, colsample_bytree=0.5, reg_lambda=20,
               subsample=0.8, subsample_freq=1, class_weight="balanced")
def val_scores(params, cols, seeds=(1, 2, 3)):
    return np.mean([lgb.LGBMClassifier(**params, verbose=-1, random_state=s).fit(Xf(tr, cols), tr["label"]).predict_proba(Xf(va, cols))[:, 1] for s in seeds], axis=0)
def per(s): return {"pooled": round(float(roc_auc_score(va["label"], s)), 4), **{k: round(float(roc_auc_score(g["label"], s[g.index])), 4) for k, g in va.groupby("sector")}}
def pdiff(a, b, n=1000):
    y = va["label"].values; r = np.random.default_rng(0); pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]; v = []
    for _ in range(n):
        i = np.r_[r.choice(pos, len(pos)), r.choice(neg, len(neg))]; v.append(roc_auc_score(y[i], b[i]) - roc_auc_score(y[i], a[i]))
    return [round(float(roc_auc_score(y, b) - roc_auc_score(y, a)), 4), round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)]

# ---------- MLflow: local SQLite store (Drive can't host a database), copied to Drive at the end
ML = "/content/mlflow"; os.makedirs(ML, exist_ok=True)
if os.path.exists(f"{P1}/mlflow/mlflow.db") and not os.path.exists(f"{ML}/mlflow.db"): shutil.copytree(f"{P1}/mlflow", ML, dirs_exist_ok=True)
mlflow.set_tracking_uri(f"sqlite:///{ML}/mlflow.db")
if mlflow.get_experiment_by_name("runway-v5") is None: mlflow.create_experiment("runway-v5", artifact_location=f"file://{ML}/artifacts")
mlflow.set_experiment("runway-v5")
optuna.logging.set_verbosity(optuna.logging.WARNING)

# 1. feature sets compared with the default settings, on the rolling checks
for name, cols in SETS.items():
    with mlflow.start_run(run_name=f"features:{name}"):
        m, folds = cv(DEFAULT, cols)
        mlflow.log_params({"stage": "feature_set", "feature_set": name, "n_inputs": len(cols), **DEFAULT})
        mlflow.log_metrics({"cv_auc_mean": m, **{f"cv_auc_{y}": a for y, a in zip((2020, 2021, 2022), folds)}})
        say(f"cv_default_{name}", {"mean": round(m, 4), "folds": [round(a, 4) for a in folds], "n_inputs": len(cols)})

# 2. Optuna on the largest set (each trial is an MLflow run inside one parent run)
cols_t = SETS["plus_phase1_engineered"]
def objective(trial):
    p = dict(num_leaves=trial.suggest_int("num_leaves", 4, 96, log=True), max_depth=trial.suggest_int("max_depth", 3, 12),
             n_estimators=trial.suggest_int("n_estimators", 150, 2000, log=True), learning_rate=trial.suggest_float("learning_rate", 0.005, 0.1, log=True),
             min_child_samples=trial.suggest_int("min_child_samples", 10, 400, log=True), subsample=trial.suggest_float("subsample", 0.5, 1.0),
             subsample_freq=1, colsample_bytree=trial.suggest_float("colsample_bytree", 0.2, 1.0),
             reg_alpha=trial.suggest_float("reg_alpha", 1e-3, 30, log=True), reg_lambda=trial.suggest_float("reg_lambda", 1e-3, 100, log=True),
             min_split_gain=trial.suggest_float("min_split_gain", 0, 1), path_smooth=trial.suggest_float("path_smooth", 0, 50),
             class_weight=trial.suggest_categorical("class_weight", ["balanced", None]))
    aucs = []
    for k, (a, b) in enumerate(FOLDS):
        mdl = lgb.LGBMClassifier(**p, verbose=-1, random_state=0).fit(Xf(a, cols_t), a["label"])
        aucs.append(roc_auc_score(b["label"], mdl.predict_proba(Xf(b, cols_t))[:, 1]))
        trial.report(float(np.mean(aucs)), k)
        if trial.should_prune(): raise optuna.TrialPruned()
    with mlflow.start_run(run_name=f"trial:{trial.number}", nested=True):
        mlflow.log_params({"stage": "optuna_trial", **trial.params}); mlflow.log_metrics({"cv_auc_mean": float(np.mean(aucs)), **{f"cv_auc_{y}": a for y, a in zip((2020, 2021, 2022), aucs)}})
    return float(np.mean(aucs))
with mlflow.start_run(run_name="optuna:plus_phase1_engineered"):
    study = optuna.create_study(direction="maximize", storage=f"sqlite:///{ML}/optuna.db", study_name=time.strftime("runway-v5-%Y%m%d-%H%M"), sampler=optuna.samplers.TPESampler(seed=0), pruner=optuna.pruners.MedianPruner(n_startup_trials=15, n_warmup_steps=1))
    study.enqueue_trial({k: v for k, v in DEFAULT.items() if k in ("num_leaves", "n_estimators", "learning_rate", "min_child_samples", "colsample_bytree", "reg_lambda", "subsample", "class_weight")} | {"max_depth": 12, "reg_alpha": 1e-3, "min_split_gain": 0.0, "path_smooth": 0.0})
    study.optimize(objective, n_trials=N_TRIALS)
    best = {**study.best_params, "subsample_freq": 1}
    mlflow.log_params({"stage": "optuna_best", **{f"best_{k}": v for k, v in best.items()}}); mlflow.log_metric("cv_auc_best", study.best_value)
    imp = optuna.importance.get_param_importances(study)
    say("optuna", {"trials": len(study.trials), "pruned": sum(t.state == optuna.trial.TrialState.PRUNED for t in study.trials),
                   "cv_best": round(study.best_value, 4), "cv_default": round(study.trials[0].value, 4), "best": best,
                   "param_importance": {k: round(v, 3) for k, v in imp.items()}})

# 3. 2023 validation, once per candidate, then the best registered
base = val_scores(DEFAULT, V4); say("val_base", per(base))
cands = {"phase1_default": (DEFAULT, SETS["plus_phase1"]), "phase1_engineered_default": (DEFAULT, cols_t), "phase1_engineered_tuned": (best, cols_t)}
scores = {}
for name, (p, cols) in cands.items():
    s = val_scores(p, cols); scores[name] = s
    with mlflow.start_run(run_name=f"val2023:{name}") as run:
        res = per(s); gain = pdiff(base, s)
        mlflow.log_params({"stage": "validation_2023", "candidate": name, "n_inputs": len(cols), **{k: v for k, v in p.items()}})
        mlflow.log_metrics({f"val_auc_{k}": v for k, v in res.items()} | {"gain_vs_v4": gain[0], "gain_low": gain[1], "gain_high": gain[2]})
        say(f"val_{name}", {"auc": res, "gain_vs_v4_no_bank_rate": gain})
        if name == "phase1_engineered_tuned":
            mdl = lgb.LGBMClassifier(**p, verbose=-1, random_state=1).fit(Xf(tr, cols), tr["label"])
            ip = pd.Series(mdl.booster_.feature_importance("gain"), index=cols).sort_values(ascending=False)
            ip.to_csv(f"{ML}/importance.csv"); mlflow.log_artifact(f"{ML}/importance.csv")
            json.dump(cols, open(f"{ML}/inputs.json", "w")); mlflow.log_artifact(f"{ML}/inputs.json")
            mlflow.lightgbm.log_model(mdl.booster_, artifact_path="model", registered_model_name="runway-v5-candidate")
            say("top_inputs", {k: round(float(v / ip.sum()), 3) for k, v in ip.head(20).items()})

runs = mlflow.search_runs(experiment_names=["runway-v5"]); runs.to_csv(f"{ML}/all_runs.csv", index=False)
shutil.copytree(ML, f"{P1}/mlflow", dirs_exist_ok=True)
json.dump(OUT, open(f"{P1}/tune_results.json", "w"), default=str, indent=1)
print("RUNWAY_TUNE_DONE", flush=True)
