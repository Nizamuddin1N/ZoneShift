import hashlib
from pathlib import Path
import duckdb
import pandas as pd
import pyarrow.parquet as pq
from pyarrow import types
from zoneshift.quality import check_source_columns


def audit(root: Path):
    data = root/'data'
    manifest = pd.read_csv(data/'manifest.csv').set_index('month')
    months = pd.period_range('2024-01','2025-12',freq='M').astype(str)
    files = sorted((data/'raw').glob('yellow_tripdata_*.parquet'))
    if [p.stem[-7:] for p in files] != list(months) or list(manifest.index) != list(months):
        raise ValueError('Expected the complete 24-month study window. Run download first.')
    rows = []
    with duckdb.connect(config={'threads':3,'memory_limit':'2GB'}) as db:
        for path, month in zip(files, months):
            with path.open('rb') as stream:
                if hashlib.file_digest(stream,'sha256').hexdigest() != manifest.loc[month,'sha256']:
                    raise ValueError(f'Checksum changed for {month}. Review the source revision.')
            schema = pq.ParquetFile(path).schema_arrow
            issues = check_source_columns(set(schema.names),int(month[:4]))
            for col in ['PULocationID','DOLocationID','fare_amount','tip_amount','trip_distance'] + (['cbd_congestion_fee'] if month >= '2025-01' else []):
                if col not in schema.names or not (types.is_integer(schema.field(col).type) or types.is_floating(schema.field(col).type)):
                    issues.append(f'{col} must be numeric')
            for col in ['tpep_pickup_datetime','tpep_dropoff_datetime']:
                if col not in schema.names or not types.is_timestamp(schema.field(col).type):
                    issues.append(f'{col} must be a timestamp')
            if issues:
                raise ValueError((month,issues))
            n, missing, repeats = db.execute("""
                select count(*), count(*)-count(fare_amount), count(*)-count(distinct hash(t))
                from read_parquet(?) t""",[str(path)]).fetchone()
            rows.append((month,n,missing/n,repeats))
    report = pd.DataFrame(rows,columns=['month','rows','fare_null_rate','possible_duplicate_rows'])
    report['volume_alert'] = report.rows.pct_change().abs() > .25
    (root/'output').mkdir(exist_ok=True)
    report.to_csv(root/'output/source_audit.csv',index=False)
    print(report.sum(numeric_only=True))


if __name__ == '__main__':
    audit(Path('.'))
