from itertools import product
import numpy as np
from lab.engine.basis_engine import n, standard_price, forward_dirty, MULT
from lab.engine.single_bond_hedge import bpv
from lab.engine.models import bootstrap, cashflows
from lab.engine.keyrisk import cash_krd


def proxy_dv01(tenor, yield_pct):
    return bpv(lambda y: standard_price(tenor,y),yield_pct)


def cash_nodes(bonds, face):
    curve = bootstrap(bonds)
    return [cash_krd(cashflows(b,s),price,n(face,1),curve["maturities"],
                     curve["discount_factors"]) for b,s,price in bonds]


def carry(bond, start, end, dirty, face, repo, haircut, capital, reinvest, borrow):
    if end.isoformat()>=bond["maturity"] or not face:
        raise ValueError("invalid term/face")
    h = n(haircut,0,1)
    rate = (1-h)*n(repo)+h*n(capital)
    fwd = forward_dirty(bond,start,end,dirty,rate,reinvest,n(borrow,0) if face<0 else 0)
    return dict(status="PROXY_ONLY",forward=fwd,carry_krw=(dirty-fwd)*n(face)/100)


def hedge(cash, futures, caps, cost, budget, net_limit):
    a,b = np.asarray(cash,float),np.asarray(futures,float)
    if b.shape!=(2,len(a)) or not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError("nodes")
    if len(caps)!=2 or any(type(c)!=int or not 0<=c<=500 for c in caps):
        raise ValueError("caps")
    fees = [n(c,0) for c in cost]
    best = None
    for q in product(*(range(-c,c+1) for c in caps)):
        fee = abs(q[0])*fees[0]+abs(q[1])*fees[1]
        residual = a+q@b
        if fee>n(budget,0) or abs(residual.sum())>n(net_limit,0):
            continue
        candidate = (float(np.linalg.norm(residual))+fee,q,fee,residual.tolist())
        if best is None or candidate<best:
            best = candidate
    return best
