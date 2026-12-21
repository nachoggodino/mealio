"""Assign selected dishes to slots, with soft calendar preferences."""
from datetime import timedelta
import random

SLOTS=("lunch","dinner")
class AllocationError(ValueError):
    pass

def penalty(dish, day, offset):
    rules=dish.get("rules") or {}
    return (int(bool(rules.get("weekdays")) and day.weekday() not in rules["weekdays"])
            +int(bool(rules.get("weekend")) and day.weekday()<5)
            +int(bool(rules.get("first_days")) and offset>=rules["first_days"]))

def hungarian(cost):
    """Minimum-cost square assignment in O(n^3)."""
    n=len(cost)
    u=[0]*(n+1); v=u[:]; p=u[:]; way=u[:]
    for i in range(1,n+1):
        p[0]=i; j0=0; dist=[float("inf")]*(n+1); used=[False]*(n+1)
        while True:
            used[j0]=True; i0=p[j0]; delta=float("inf"); j1=0
            for j in range(1,n+1):
                if not used[j]:
                    cur=cost[i0-1][j-1]-u[i0]-v[j]
                    if cur<dist[j]: dist[j]=cur; way[j]=j0
                    if dist[j]<delta: delta=dist[j]; j1=j
            for j in range(n+1):
                if used[j]: u[p[j]]+=delta; v[j]-=delta
                else: dist[j]-=delta
            j0=j1
            if p[j0]==0: break
        while j0:
            j1=way[j0]; p[j0]=p[j1]; j0=j1
    return [p[j]-1 for j in range(1,n+1)]

def allocate(dishes,start,days,rng=None):
    if len(dishes)>days*2 or any(sum(d["default_slot"]==s for d in dishes)>days for s in SLOTS):
        raise AllocationError("Demasiados platos para los huecos disponibles")
    rng=rng or random.Random()
    rows=list(dishes)+[None]*(days*2-len(dishes))
    cells=[(start+timedelta(days=i),s,i) for i in range(days) for s in SLOTS]
    hard=1000000
    costs=[[0 if d is None else hard if d["default_slot"] not in (slot,"any") else penalty(d,day,i)
            for day,slot,i in cells] for d in rows]
    # Preferences first, then minimize the total day offset of occupied cells.
    # The scale dominates the maximum possible offset sum.
    scale=days*2*(days-1)+1
    placement=[[c*scale+(i if d is not None else 0) for c,(_,_,i) in zip(row,cells)] for d,row in zip(rows,costs)]
    best=None; best_score=(float("inf"),float("inf"))
    for _ in range(24):
        matrix=[[c*1000+rng.randrange(20) for c in row] for row in placement]
        assignment=hungarian(matrix)
        def score(a):
            rules=sum(placement[r][j] for j,r in enumerate(a))
            rep=0; previous=set(); current=set()
            for j,r in enumerate(a):
                if j%2==0: previous,current=current,set()
                if rows[r] is not None:
                    d=rows[r]["id"]; rep+=int(d in previous)+int(d in current); current.add(d)
            return rules,rep
        # Improve repetitions without sacrificing the globally optimal preference score.
        value=score(assignment)
        for _ in range(100):
            if value[1]==0: break
            a,b=rng.sample(range(len(cells)),2)
            if placement[assignment[a]][b]+placement[assignment[b]][a]!=placement[assignment[a]][a]+placement[assignment[b]][b]: continue
            assignment[a],assignment[b]=assignment[b],assignment[a]
            candidate=score(assignment)
            if candidate<=value: value=candidate
            else: assignment[a],assignment[b]=assignment[b],assignment[a]
        if value<best_score: best,best_score=assignment[:],value
        if best_score[1]==0: break
    if best_score[0]>=hard*scale: raise AllocationError("No hay suficientes huecos compatibles")
    return {"items":[{"date":day.isoformat(),"slot":slot,"dish_id":rows[r]["id"]}
            for (day,slot,_),r in zip(cells,best) if rows[r] is not None],
            "repetitions":best_score[1],"rule_violations":sum(costs[r][j] for j,r in enumerate(best))}
