THRESHOLD = 0.8

def results_filter(results, threshold = THRESHOLD):
    filtered_results = []
    for unit in results:
        if unit['score'] >= THRESHOLD:
            filtered_results.append(unit)

    return filtered_results