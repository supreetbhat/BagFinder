def rank_bags(search, photos, bag_ids, top=5):
    """Return the best bags as (bag, score) pairs, best first."""
    scores = photos @ search

    best = {}
    for bag, score in zip(bag_ids, scores,strict=True):
        if bag not in best or score > best[bag]:
            best[bag] = float(score)

    ranked = sorted(best.items(), key=lambda item: item[1], reverse=True)
    return ranked[:top]


def close_matches(ranked, gap):
    """Keep only the bags that score almost as well as the best one."""
    if not ranked:  # no bags found
        return []
    best = ranked[0][1]  # score of the first bag
    return [(bag, score) for bag, score in ranked if score >= best - gap]
