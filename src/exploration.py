from itertools import combinations
import numpy as np
from .config import FIELDS, SHARES, TEST, VALID, iso
from .estimators import scaler, transform


def distances(x, centers):
    return np.maximum(0, (x * x).sum(1)[:, None] + (centers * centers).sum(1) - 2 * x @ centers.T)


def kmeans(x, k, seed):
    rng = np.random.default_rng(seed)
    centers = [x[rng.integers(len(x))]]
    while len(centers) < k:
        d = distances(x, np.asarray(centers)).min(1)
        centers.append(x[rng.choice(len(x), p=d / d.sum())])
    centers = np.asarray(centers)
    for _ in range(70):
        d = distances(x, centers)
        group = d.argmin(1)
        updated = np.array(
            [x[group == j].mean(0) if (group == j).any() else x[d.min(1).argmax()] for j in range(k)]
        )
        if np.allclose(centers, updated):
            break
        centers = updated
    return centers, float(distances(x, centers).min(1).sum())


def silhouette(x, group):
    d = np.sqrt(distances(x, x))
    np.fill_diagonal(d, 0)
    scores = np.zeros(len(x))
    for label in np.unique(group):
        mask = group == label
        if mask.sum() < 2 or mask.all():
            continue
        a = d[mask][:, mask].sum(1) / (mask.sum() - 1)
        b = np.min([d[mask][:, group == j].mean(1) for j in np.unique(group) if j != label], axis=0)
        scores[mask] = (b - a) / np.maximum(np.maximum(a, b), 1e-12)
    return float(scores.mean())


def explore(hours, data):
    clean = np.isfinite(data).all(1)
    h, a = hours[clean], data[clean]
    train, val = h < VALID, (h >= VALID) & (h < TEST)
    shares = a[:, [FIELDS.index(s) for s in SHARES]]
    sc = scaler(shares[train])
    z = transform(shares, sc)
    _, singular, axes = np.linalg.svd(z[train], full_matrices=False)
    variance = singular**2 / (singular**2).sum()
    choices, models = [], {}
    valid_sample = z[val][np.random.default_rng(351).choice(val.sum(), min(700, val.sum()), replace=False)]
    for k in range(2, 7):
        centers, inertia = min((kmeans(z[train], k, seed) for seed in (351, 352, 353)), key=lambda pair: pair[1])
        score = silhouette(valid_sample, distances(valid_sample, centers).argmin(1))
        choices.append(dict(k=k, inertia=inertia, silhouette=score))
        models[k] = centers
    k = max(choices, key=lambda row: row["silhouette"])["k"]
    centers = models[k]
    group = distances(z, centers).argmin(1)
    original = centers * np.array(sc["scale"]) + sc["mean"]
    profiles = []
    for j in range(k):
        members = group == j
        profiles.append(
            dict(
                cluster=j,
                hours=int(members.sum()),
                train_hours=int((members & train).sum()),
                mean_carbon=float(a[members, 0].mean()),
                centroid=dict(zip(SHARES, original[j].tolist(), strict=True)),
            )
        )
    sample = np.linspace(0, len(a) - 1, min(850, len(a))).astype(int)
    projection = z[sample] @ axes[:2].T
    points = [
        dict(time=iso(h[i]), pc1=float(p[0]), pc2=float(p[1]), cluster=int(group[i]))
        for i, p in zip(sample, projection, strict=True)
    ]
    return dict(
        pca=dict(
            features=SHARES,
            variance=variance.tolist(),
            cumulative=variance.cumsum().tolist(),
            loadings=axes.tolist(),
            sample=points,
            scaler=sc,
        ),
        clusters=dict(k=k, candidates=choices, profiles=profiles),
    )


def association(hours, data, carbon_cuts):
    clean = np.isfinite(data).all(1)
    a, h = data[clean], hours[clean]
    train, test = h < VALID, h >= TEST
    items, cuts = {}, {}
    for s in ("WIND_perc", "SOLAR_perc", "FOSSIL_perc", "GAS_perc"):
        v = a[:, FIELDS.index(s)]
        lo, hi = np.quantile(v[train], [1 / 3, 2 / 3])
        cuts[s] = [lo, hi]
        items[s + "_low"], items[s + "_high"] = v <= lo, v > hi
    items["weekend"] = (h // 86400 + 3) % 7 >= 5
    items["night"] = h // 3600 % 24 < 6
    labels = np.digitize(a[:, 0], carbon_cuts)
    # Apriori with a constrained consequent: carbon category; antecedents up to two items.
    frequent = {s: v for s, v in items.items() if v[train].mean() >= 0.10}
    pairs = [(s,) for s in frequent]
    pairs += [p for p in combinations(frequent, 2) if np.mean((frequent[p[0]] & frequent[p[1]])[train]) >= 0.10]
    rows = []
    for ant in pairs:
        mask = np.logical_and.reduce([items[s] for s in ant])
        for i, label in enumerate(("low", "medium", "high")):
            carbon = labels == i
            joint = mask & carbon

            def metrics(scope):
                support = float(joint[scope].mean())
                confidence = support / mask[scope].mean() if mask[scope].any() else 0.0
                lift = confidence / carbon[scope].mean() if carbon[scope].any() else 0.0
                return dict(support=support, confidence=float(confidence), lift=float(lift))

            fit = metrics(train)
            if fit["support"] >= 0.10 and fit["confidence"] >= 0.60 and fit["lift"] > 1.0:
                rows.append(
                    dict(antecedent=" & ".join(ant), consequent="carbon_" + label, **fit, holdout=metrics(test))
                )
    return dict(
        cuts=cuts,
        rules=sorted(rows, key=lambda r: -r["lift"]),
        train_hours=int(train.sum()),
        test_hours=int(test.sum()),
    )
