def rank_bags(search, photos, bag_ids, top=5):
    """Return the best bags as (bag, score) pairs, best first."""
    scores = photos @ search

    best = {}
    for bag, score in zip(bag_ids, scores,strict=True):
        if bag not in best or score > best[bag]:
            best[bag] = float(score)

    ranked = sorted(best.items(), key=lambda item: item[1], reverse=True)
    return ranked[:top]