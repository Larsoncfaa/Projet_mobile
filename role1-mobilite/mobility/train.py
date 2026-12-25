"""Étape 4: prévision directe à 168 heures, évaluation chronologique sans fuite."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn import __version__ as sklearn_version
from threadpoolctl import threadpool_limits
from .common import *

HORIZON = 168
LAGS = [168, 336, 504, 672]
VERSION = os.getenv("MODEL_VERSION", "hgb-weekly-v1")
N_THREADS = int(os.getenv("MODEL_THREADS", "4"))
RESULTS = Path(os.getenv("RESULTS_DIR", "results"))
FEATURES = ["hour_sin","hour_cos","dow_sin","dow_cos","weekend","hour","dow","zone_id",
            "lag_168","lag_336","lag_504","lag_672","lag_mean","lag_std",
            "lag_169","lag_170","lag_335","lag_337","lag_503","lag_505"]

def load_series():
    start, _ = month_bounds(MONTHS[0])
    _, end = month_bounds(MONTHS[-1])
    required = list(pd.period_range(start, end - pd.Timedelta(days=1), freq="M").astype(str))
    if required != MONTHS:
        raise ValueError("Les mois de train doivent être consécutifs")
    if MODE == "local":
        zones = sorted(load_zones().LocationID.astype(int).tolist())
        frames = []
        manifest = []
        for m in MONTHS:
            q = json.loads((ROOT/"quality"/f"{m}.json").read_text())
            a = json.loads((ROOT/SCHEMA/f"{m}.json").read_text())
            df = pd.read_csv(ROOT/SCHEMA/f"{m}.csv", parse_dates=["hour"])
            if q["source_sha256"] != a["source_sha256"] or int(df.trip_count.sum()) != q["accepted"] or len(df)!=a["row_count"]:
                raise ValueError(f"Agrégats incomplets/périmés: {m}")
            manifest.append({"month":m,"sha256":q["source_sha256"]})
            frames.append(df[["hour","zone_id","trip_count"]])
        agg = pd.concat(frames, ignore_index=True)
    else:
        from psycopg import sql
        with db() as conn:
            # Lecture cohérente des zones, états et agrégats pour un même snapshot.
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            zones = [r[0] for r in conn.execute("SELECT zone_id FROM mobility.zones ORDER BY zone_id")]
            manifest = []
            for m in MONTHS:
                s,_ = month_bounds(m)
                r = conn.execute("""SELECT a.source_sha256,a.trip_count,q.source_sha256,q.rows_accepted
                   FROM mobility.aggregate_runs a JOIN mobility.quality q USING(source_month)
                   WHERE a.target_schema=%s AND a.source_month=%s""",(SCHEMA,s.date())).fetchone()
                if not r or r[0] != r[2] or r[1] != r[3]:
                    raise ValueError(f"Agrégats incomplets/périmés: {m}")
                manifest.append({"month":m,"sha256":r[0]})
            rows = conn.execute(sql.SQL("SELECT hour,zone_id,trip_count FROM {} WHERE hour >= %s AND hour < %s").format(sql.Identifier(SCHEMA,"hourly_indicators")),
                                (start.to_pydatetime(),end.to_pydatetime())).fetchall()
            agg = pd.DataFrame(rows,columns=["hour","zone_id","trip_count"])
    if agg.duplicated(["hour","zone_id"]).any() or not agg.zone_id.isin(zones).all():
        raise ValueError("Clés agrégées invalides")
    if agg.empty or not zones or (agg.trip_count < 0).any():
        raise ValueError("Série vide ou nombre de courses négatif")
    origin = pd.Timestamp(os.getenv("FORECAST_ORIGIN", str(end)))
    if origin.tzinfo is not None or origin != origin.floor("h") or not start < origin <= end:
        raise ValueError("FORECAST_ORIGIN doit être une heure locale entière dans la période traitée")
    hours = pd.date_range(start, origin, freq="h", inclusive="left")
    # Absence de ligne zone-heure dans un mois traité avec succès = zéro course.
    wide = agg.pivot(index="hour",columns="zone_id",values="trip_count").reindex(index=hours, columns=zones).fillna(0)
    return hours, np.array(zones), wide.to_numpy(dtype=np.float32), manifest

def feature_matrix(hours, zones, counts, indices):
    """Toutes les sources temporelles sont à t-168h ou avant.
    Pour toute prévision de la semaine suivante, elles existent à l'origine."""
    inds = np.asarray(indices)
    if inds.min() < max(LAGS) or inds.max()-min(LAGS) >= len(counts):
        raise ValueError("Historique insuffisant pour les retards")
    n,z = len(inds),len(zones)
    ts = hours[inds]
    hr = ts.hour.to_numpy()
    dw = ts.dayofweek.to_numpy()
    broadcast = lambda x: np.broadcast_to(np.asarray(x).reshape(-1,1), (n,z))
    lag = [counts[inds-k] for k in LAGS]
    stack = np.stack(lag)
    cols = [broadcast(np.sin(2*np.pi*hr/24)),broadcast(np.cos(2*np.pi*hr/24)),
            broadcast(np.sin(2*np.pi*dw/7)),broadcast(np.cos(2*np.pi*dw/7)),
            broadcast(dw>=5),broadcast(hr),broadcast(dw),np.broadcast_to(zones,(n,z)),
            *lag,stack.mean(axis=0),stack.std(axis=0)]
    # Jamais de retard inférieur à 168; les voisins sont donc aussi connus.
    cols.extend(counts[inds-k] for k in [169,170,335,337,503,505])
    return np.column_stack([c.reshape(-1) for c in cols]).astype(np.float32)

def new_model():
    return HistGradientBoostingRegressor(loss="poisson", max_iter=160, learning_rate=0.08,
                max_leaf_nodes=31, min_samples_leaf=30, l2_regularization=1.0,
                early_stopping=False, random_state=42)

def metrics(y, p):
    return dict(mae=float(mean_absolute_error(y,p)), rmse=float(root_mean_squared_error(y,p)))

def prediction_table(hours,zones,indices,baseline,pred,actual=None):
    frame = pd.DataFrame({"hour":np.repeat(hours[indices],len(zones)),"zone_id":np.tile(zones,len(indices)),
                           "baseline_prediction":baseline,"prediction":pred})
    if actual is not None:
        frame["actual"]=actual
    return frame

def persist_pg(future, report):
    from psycopg.types.json import Jsonb
    origin=pd.Timestamp(report["forecast_origin"]).to_pydatetime()
    # Conserver l'historique par origine; relance de la même origine/version = remplacement atomique.
    with db() as conn:
        require_schema(conn)
        conn.commit()
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("train:"+str(origin)+":"+VERSION,))
            conn.execute("DELETE FROM mobility.forecasts WHERE forecast_origin=%s AND model_version=%s", (origin,VERSION))
            with conn.cursor().copy("""COPY mobility.forecasts
                (forecast_origin,hour,zone_id,model_version,prediction,baseline_prediction) FROM STDIN""") as copy:
                for r in future.itertuples(index=False):
                    copy.write_row((origin,pd.Timestamp(r.hour).to_pydatetime(),int(r.zone_id),VERSION,
                                    float(r.prediction),float(r.baseline_prediction)))
            conn.execute("""INSERT INTO mobility.model_evaluations VALUES (%s,%s,%s)
                ON CONFLICT(forecast_origin,model_version) DO UPDATE SET metrics=EXCLUDED.metrics""",
                (origin,VERSION,Jsonb(report)))

def run():
    hours,zones,counts,manifest=load_series()
    end=len(hours)
    if end < max(LAGS)+3*HORIZON:
        raise ValueError("Au moins 7 semaines complètes d'historique sont nécessaires")
    extended=hours.append(pd.date_range(hours[-1]+pd.Timedelta(hours=1),periods=HORIZON,freq="h"))
    first=max(LAGS)
    val_start=end-2*HORIZON
    test_start=end-HORIZON
    train_i=np.arange(first,val_start)
    val_i=np.arange(val_start,test_start)
    test_i=np.arange(test_start,end)
    future_i=np.arange(end,end+HORIZON)
    X=feature_matrix(extended,zones,counts,np.arange(first,end+HORIZON))
    z=len(zones)
    def data(i):
        a=(i[0]-first)*z
        b=(i[-1]-first+1)*z
        return X[a:b]
    def target(i): return counts[i].reshape(-1)
    def baseline(i): return counts[i-HORIZON].reshape(-1)
    with threadpool_limits(limits=N_THREADS):
        # Validation dans la pénultième semaine pour choisir la part de modèle ML
        # (le test final n'intervient jamais dans la sélection).
        model=new_model().fit(data(train_i),target(train_i))
        val_ml=np.maximum(0,model.predict(data(val_i)))
        val_base=baseline(val_i)
        candidates={str(w):metrics(target(val_i),w*val_ml+(1-w)*val_base) for w in [0.25,0.5,0.75,1.0]}
        weight=float(min(candidates, key=lambda k:candidates[k]["mae"]))
        model=new_model().fit(data(np.arange(first,test_start)),target(np.arange(first,test_start)))
        test_base=baseline(test_i)
        test_ml=np.maximum(0,model.predict(data(test_i)))
        test_pred=weight*test_ml+(1-weight)*test_base
        y=target(test_i)
        mb,mm=metrics(y,test_base),metrics(y,test_pred)
        pure=metrics(y,test_ml)
        # Refit sur toutes les données disponibles seulement après évaluation.
        model=new_model().fit(data(np.arange(first,end)),target(np.arange(first,end)))
        future_base=baseline(future_i)
        future_pred=weight*np.maximum(0,model.predict(data(future_i)))+(1-weight)*future_base
    report = dict(model_version=VERSION, model_type="HistGradientBoostingRegressor (Poisson) + baseline",
        model_weight=weight, baseline_weight=1-weight, sklearn_version=sklearn_version,
        months=MONTHS, source_manifest=manifest, zones=len(zones), horizon_hours=HORIZON,
        local_civil_time="America/New_York, timestamps TLC sans fuseau explicite",
        train_initial_start=str(hours[first]), train_initial_end=str(hours[val_start-1]),
        validation_start=str(hours[val_start]),validation_end=str(hours[test_start-1]),
        test_start=str(hours[test_start]),test_end=str(hours[-1]),forecast_origin=str(extended[end]),
        forecast_end=str(extended[-1]), training_zones_hours=int((test_start-first)*z),
        evaluation_rows=int(len(y)), baseline=mb, gradient_boosting_pure=pure, selected_model=mm,
        validation_baseline=metrics(target(val_i),val_base),validation_candidates=candidates,
        improvement_mae_pct=float(100*(1-mm["mae"]/mb["mae"])) if mb["mae"] else None,
        improvement_rmse_pct=float(100*(1-mm["rmse"]/mb["rmse"])) if mb["rmse"] else None,
        beats_baseline=bool(mm["mae"]<mb["mae"] or mm["rmse"]<mb["rmse"]))
    ev=prediction_table(extended,zones,test_i,test_base,test_pred,y)
    future=prediction_table(extended,zones,future_i,future_base,future_pred)
    assert not future.duplicated(["hour","zone_id"]).any() and len(future)==HORIZON*z
    RESULTS.mkdir(parents=True,exist_ok=True)
    write_json(RESULTS/"metrics.json",report)
    write_csv(RESULTS/"evaluation.csv.gz",ev,compression={"method":"gzip","mtime":0},float_format="%.6f")
    write_csv(RESULTS/"forecast.csv.gz",future,compression={"method":"gzip","mtime":0},float_format="%.6f")
    tmp=RESULTS/"model.joblib.tmp"
    joblib.dump({"model":model,"model_weight":weight,"features":FEATURES,"zones":zones,
                 "lags":LAGS,"forecast_origin":report["forecast_origin"],"manifest":manifest},tmp,compress=3)
    tmp.replace(RESULTS/"model.joblib")
    if MODE=="service":
        persist_pg(future,report)
    LOG.info("train %s",json.dumps(report,ensure_ascii=False))
    if not report["beats_baseline"]:
        LOG.warning("Le modèle ne bat pas la baseline: améliorer sur la validation sans modifier le test")
    return report

if __name__=="__main__":
    run()
