import pandas as pd
import plotly.express as px

pathname = './data/kospi200_5minbars.csv'
kospi200_5min = pd.read_csv(pathname)


# assume kospi200_5min has columns 'Date' and 'close'

# 1) parse the datetime
kospi200_5min['Date'] = pd.to_datetime(kospi200_5min['Date'])

# 2) make a "time of day" column
kospi200_5min['time'] = kospi200_5min['Date'].dt.time

# 3) we want the last close at 2:20, so define that time
target_time = pd.to_datetime('2:20').time()

# 4) for each calendar date, find the close at 2:20
#    first, make a date-only column to group by
kospi200_5min['date_only'] = kospi200_5min['Date'].dt.date

# get the rows that *are* exactly 2:20
at_220 = kospi200_5min[kospi200_5min['Date'].dt.time == target_time].copy()
at_220 = at_220[['date_only', 'close']].rename(columns={'close': 'last_close'})

# 5) merge back so every row for that day gets that day's 2:20 close
kospi200_5min = kospi200_5min.merge(at_220, on='date_only', how='left')

# (optional) drop helpers
kospi200_5min = kospi200_5min.drop(columns=['time', 'date_only'])


kospi200_5min['time_only'] = kospi200_5min['Date'].dt.time

# define market open and close times
market_open = pd.to_datetime('09:30').time()
market_close = pd.to_datetime('16:10').time()

# filter to only keep rows during market hours
kospi200_5min = kospi200_5min[(kospi200_5min['time_only'] >= market_open) & (kospi200_5min['time_only'] <= market_close)]

# (optional) drop the helper column
kospi200_5min = kospi200_5min.drop(columns=['time_only'])

kospi200_5min['last_close'] = kospi200_5min['last_close'].ffill()
kospi200_5min['return_since_close'] = (kospi200_5min['close'] - kospi200_5min['last_close']) / kospi200_5min['last_close']

kospi200_5min = kospi200_5min.set_index('Date')
kospi200_5min.to_csv('./data/kospi200_5min_returns_since_close.csv')



