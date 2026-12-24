def hit_rate(results, answers):
    """Return the share of searches where the right bag was found (0 to 1)."""
    if not results:
        raise ValueError("There are no searches to measure")

    found = 0
    for result, answer in zip(results, answers, strict=True):
        bags = [bag for bag, score in result]
        if answer in bags:
            found = found + 1

    return found / len(results)