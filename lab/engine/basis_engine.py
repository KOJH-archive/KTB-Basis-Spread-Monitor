# Adapted for KTB Lab from KOJH-archive/ktb_rtd_monitor-Extended- (2490ca2).
# Apache-2.0. Selected routines and local imports; see README.md.
"""KTB cash-settled basket carry and executable-side model; no order routing."""
from __future__ import annotations
import calendar
import math
from datetime import date, datetime, timezone, timedelta

KST=timezone(timedelta(hours=9))
FACE=100_000_000
MULT=FACE/100
TICK=.01


def dt(x):
    t=datetime.fromisoformat(str(x))
    if t.tzinfo is None: raise ValueError("timezone required")
    return t.astimezone(timezone.utc)


def n(x, lo=None, hi=None):
    if isinstance(x,bool): raise ValueError("boolean numeric input")
    x=float(x)
    if not math.isfinite(x) or (lo is not None and x<lo) or (hi is not None and x>hi):
        raise ValueError("number out of range")
    return x


def day(x): return date.fromisoformat(str(x))


def shift_month(d, k):
    y,m=divmod(d.year*12+d.month-1+k,12)
    return date(y,m+1,min(d.day,calendar.monthrange(y,m+1)[1]))


def schedule(bond, settle):
    maturity=day(bond["maturity"])
    if settle>=maturity: raise ValueError("bond matured")
    dates=[]
    k=0
    while True:
        d=shift_month(maturity,-6*k)
        if d<=settle: break
        dates.append(d); k+=1
    return d,list(reversed(dates))


def ai(bond, settle):
    prev,dates=schedule(bond,settle)
    return n(bond["coupon_pct"],0,100)/2*(settle-prev).days/(dates[0]-prev).days


def dirty_from_yield(bond, settle, yield_pct):
    """KRX-style simple first fractional coupon period, semiannual compounding thereafter."""
    prev,dates=schedule(bond,settle)
    q=n(yield_pct,-50,100)/200
    coupon=n(bond["coupon_pct"],0,100)/2
    fraction=(dates[0]-settle).days/(dates[0]-prev).days
    return (sum(coupon/(1+q)**i for i in range(len(dates)))+100/(1+q)**(len(dates)-1))/(1+q*fraction)


def yield_from_dirty(bond, settle, price):
    price=n(price,.0001)
    lo,hi=-50.,100.
    if not dirty_from_yield(bond,settle,hi)<=price<=dirty_from_yield(bond,settle,lo):
        raise ValueError("price outside yield solver range")
    for _ in range(48):
        mid=(lo+hi)/2
        if dirty_from_yield(bond,settle,mid)>price: lo=mid
        else: hi=mid
    return (lo+hi)/2


def standard_price(tenor,yield_pct):
    periods={"3y":6,"10y":20}[tenor]
    q=n(yield_pct,-50,100)/200
    return sum(2.5/(1+q)**i for i in range(1,periods+1))+100/(1+q)**periods


def growth(rate_pct, days):
    return 1+n(rate_pct,-20,100)/100*days/365


def forward_dirty(bond, spot, horizon, dirty, rate, reinvest, borrow_fee=0.):
    """Simple ACT/365 flat term rates; coupon receipts reinvested to horizon.
    Short proceeds rate and lending fee handled separately (fee on initial dirty value).
    Horizon is pricing/fixing date, not futures cash-payment date."""
    if horizon<spot: raise ValueError("spot settlement after fixing")
    _,dates=schedule(bond,spot)
    coupon=n(bond["coupon_pct"],0,100)/2
    fv=n(dirty,.0001)*growth(rate,(horizon-spot).days)
    receipts=sum(coupon*growth(reinvest,(horizon-d).days) for d in dates if d<=horizon)
    return fv-receipts-dirty*n(borrow_fee,0,100)/100*(horizon-spot).days/365
