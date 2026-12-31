# Adapted for KTB Lab from KOJH-archive/ktb_rtd_monitor-Extended- (2490ca2).
# Apache-2.0. Selected routines and local imports; see README.md.
import math

def fill_price(q,quantity,depth_fraction=1.,max_levels=5):
    """VWAP for signed lots; floor displayed capacity after configured haircut."""
    if quantity==0:return (q.bid+q.ask)/2
    levels=(q.asks or ((q.ask,q.ask_size),)) if quantity>0 else (q.bids or ((q.bid,q.bid_size),))
    remain=abs(quantity);notional=0.
    for price,size in levels[:max_levels]:
        take=min(remain,math.floor(size*depth_fraction+1e-9))
        notional+=take*price;remain-=take
        if remain<=1e-9:return notional/abs(quantity)
    return None
