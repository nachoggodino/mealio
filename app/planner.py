"""Pure allocation logic, independent from HTTP and persistence."""
from collections import Counter
from datetime import timedelta
import random

SLOTS = ("lunch", "dinner")

class AllocationError(ValueError):
    pass

def allocate(dishes, start, days, rng=None):
    if start.weekday() != 0:
        raise AllocationError("El plan debe empezar en lunes")
    if len(dishes) != days * 2:
        raise AllocationError(f"Se necesitan exactamente {days * 2} platos")
    rng = rng or random.Random()
    groups = {slot: [] for slot in (*SLOTS, "any")}
    for dish in dishes:
        groups[dish["default_slot"]].append(dish["id"])
    if any(len(groups[s]) > days for s in SLOTS):
        raise AllocationError("Demasiadas comidas o cenas para los huecos disponibles")
    best, best_score = None, float("inf")
    # Random restarts with a preference for dishes absent from the previous day.
    for _ in range(160):
        pool = {s: groups[s][:] for s in groups}
        rng.shuffle(pool["any"])
        for s in SLOTS:
            pool[s] += [pool["any"].pop() for _ in range(days - len(pool[s]))]
        result, previous, score = [], set(), 0
        for offset in range(days):
            current = set()
            for s in SLOTS:
                choices = [i for i in pool[s] if i not in previous and i not in current]
                if not choices:
                    choices = [i for i in pool[s] if i not in previous] or pool[s]
                counts = Counter(pool[s])
                highest = max(counts[i] for i in choices)
                dish_id = rng.choice([i for i in set(choices) if counts[i] == highest])
                pool[s].remove(dish_id)
                score += int(dish_id in previous) + int(dish_id in current)
                current.add(dish_id)
                result.append({"date": (start + timedelta(days=offset)).isoformat(),
                               "slot": s, "dish_id": dish_id})
            previous = current
        if score < best_score:
            best, best_score = result, score
        if score == 0:
            break
    return {"items": best, "repetitions": best_score}
