import pandas as pd

df = pd.read_parquet('./data/prices_krw.parquet')

print(df.head())