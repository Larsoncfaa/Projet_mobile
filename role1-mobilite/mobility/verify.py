"""Vérifications locales sur les vraies sorties; option SNAPSHOT pour comparer deux passages."""
import json
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from .common import *
from .train import RESULTS

def run():
    checks=[]
    for m in MONTHS:
        q=json.loads((ROOT/"quality"/f"{m}.json").read_text())
        clean_path=ROOT/"clean"/filename(m)
        p=pq.ParquetFile(clean_path)
        assert p.metadata.num_rows==q["accepted"]
        # La suite des identifiants de lignes doit rester strictement croissante.
        last=-1
        for batch in p.iter_batches(batch_size=250000,columns=["source_row"]):
            x=batch.column(0).to_numpy()
            assert not len(x) or (x[0]>last and (np.diff(x)>0).all())
            if len(x): last=int(x[-1])
        blue=pd.read_csv(ROOT/"blue"/f"{m}.csv")
        green=pd.read_csv(ROOT/"green"/f"{m}.csv")
        pd.testing.assert_frame_equal(blue,green[blue.columns],check_exact=True)
        assert not blue.duplicated(["hour","zone_id"]).any()
        assert blue.trip_count.sum()==q["accepted"]
        checks.append({"month":m,"clean_rows":q["accepted"],"aggregated_rows_each":len(blue),
            "trips_each":int(blue.trip_count.sum()),"clean_sha256":sha256(clean_path),
            "blue_sha256":sha256(ROOT/"blue"/f"{m}.csv"),"green_sha256":sha256(ROOT/"green"/f"{m}.csv")})
    f=pd.read_csv(RESULTS/"forecast.csv.gz")
    e=pd.read_csv(RESULTS/"evaluation.csv.gz")
    metrics=json.loads((RESULTS/"metrics.json").read_text())
    n=metrics["zones"]*metrics["horizon_hours"]
    for df in (f,e):
        assert len(df)==n and not df.duplicated(["hour","zone_id"]).any()
        assert (df.prediction>=0).all()
        assert df.hour.nunique()==metrics["horizon_hours"]
    from .train import metrics as score
    # Les prévisions CSV sont arrondies à 6 décimales.
    for col,k in [("prediction","selected_model"),("baseline_prediction","baseline")]:
        for metric,val in score(e.actual,e[col]).items():
            assert np.isclose(val,metrics[k][metric],rtol=1e-5)
    result={"months":checks,"forecast_rows":len(f),"evaluation_rows":len(e),
            "forecast_content_sha256":__import__("hashlib").sha256(f.to_csv(index=False).encode()).hexdigest(),
            "evaluation_content_sha256":__import__("hashlib").sha256(e.to_csv(index=False).encode()).hexdigest(),
            "checks_passed":True}
    snapshot=os.getenv("SNAPSHOT_PATH")
    if snapshot:
        path=Path(snapshot)
        if path.exists():
            old=json.loads(path.read_text())
            assert result==old,"Les résultats diffèrent de la première exécution"
            result["idempotent_full_rerun"]=True
        else:
            write_json(path,result)
    write_json(RESULTS/"verification.json",result)
    LOG.info("Vérifications réussies: %s",json.dumps(result))
    return result

if __name__=="__main__":
    run()
