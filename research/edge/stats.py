"""Small statistics helpers on numpy only (no scipy on purpose: keeps the repo dependency-light)."""
from __future__ import annotations
import math
import numpy as np

SQRT2 = math.sqrt(2.0)


def norm_cdf(x):
    return 0.5 * (1 + math.erf(x / SQRT2))


def wilson(k, n, z=1.96):
    if n == 0:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def binom_p_two_sided(k, n, p0=0.5):
    """Exact two-sided binomial test, computed in log space."""
    if n == 0:
        return 1.0
    lg = math.lgamma
    lp = [lg(n + 1) - lg(i + 1) - lg(n - i + 1) + i * math.log(p0) + (n - i) * math.log(1 - p0) for i in range(n + 1)]
    lk = lp[k]
    return float(min(1.0, sum(math.exp(x) for x in lp if x <= lk + 1e-9)))


def rank(a):
    order = np.argsort(a, kind="mergesort")
    r = np.empty(len(a))
    r[order] = np.arange(len(a))
    # average ties
    s = np.asarray(a)[order]
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and s[j + 1] == s[i]:
            j += 1
        if j > i:
            r[order[i:j + 1]] = (i + j) / 2
        i = j + 1
    return r


def spearman(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    ok = ~(np.isnan(x) | np.isnan(y))
    if ok.sum() < 8:
        return None, int(ok.sum())
    rx, ry = rank(x[ok]), rank(y[ok])
    if rx.std() == 0 or ry.std() == 0:
        return None, int(ok.sum())
    return float(np.corrcoef(rx, ry)[0, 1]), int(ok.sum())


def spearman_perm_p(x, y, n_perm=999, seed=0, min_shift=20):
    """Two-sided p for the Spearman IC with circular shifts of x (keeps x's autocorrelation)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    ok = ~(np.isnan(x) | np.isnan(y))
    xs, ys = x[ok], y[ok]
    n = len(xs)
    if n < max(30, 2 * min_shift):
        return None
    ry = rank(ys)
    rx0 = rank(xs)
    ic = float(np.corrcoef(rx0, ry)[0, 1])
    rng = np.random.default_rng(seed)
    cnt = 0
    for _ in range(n_perm):
        k = int(rng.integers(min_shift, n - min_shift))
        rx = np.roll(rx0, k)
        if abs(float(np.corrcoef(rx, ry)[0, 1])) >= abs(ic) - 1e-12:
            cnt += 1
    return (cnt + 1) / (n_perm + 1)


def tstat(x):
    x = np.asarray(x, float)
    n = len(x)
    if n < 3 or x.std(ddof=1) == 0:
        return None
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(n)))


def boot_p_mean_gt0(x, n_boot=4000, seed=0):
    """One-sided p-value for mean(x) > 0 by bootstrapping the zero-centred sample."""
    x = np.asarray(x, float)
    n = len(x)
    if n < 5:
        return 1.0
    rng = np.random.default_rng(seed)
    c = x - x.mean()
    idx = rng.integers(0, n, size=(n_boot, n))
    means = c[idx].mean(axis=1)
    return float(((means >= x.mean()).sum() + 1) / (n_boot + 1))


def boot_ci_mean(x, n_boot=4000, seed=0, q=(2.5, 97.5)):
    x = np.asarray(x, float)
    n = len(x)
    if n < 5:
        return (None, None)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    m = x[idx].mean(axis=1)
    return (float(np.percentile(m, q[0])), float(np.percentile(m, q[1])))


def bh(pvals, q=0.10):
    """Benjamini-Hochberg. Returns list of bools (reject) in input order, and adjusted p-values."""
    m = len(pvals)
    order = np.argsort(pvals)
    adj = np.empty(m)
    prev = 1.0
    for rank_i in range(m - 1, -1, -1):
        i = order[rank_i]
        prev = min(prev, pvals[i] * m / (rank_i + 1))
        adj[i] = prev
    return [bool(a <= q) for a in adj], [float(a) for a in adj]


def logistic_fit(X, y, l2=1.0, iters=50):
    """Ridge logistic regression by IRLS. X has no intercept column; one is added."""
    X = np.asarray(X, float)
    y = np.asarray(y, float)
    mu, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1
    Z = np.hstack([np.ones((len(X), 1)), (X - mu) / sd])
    b = np.zeros(Z.shape[1])
    R = np.eye(Z.shape[1]) * l2
    R[0, 0] = 0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-Z @ b))
        W = p * (1 - p)
        g = Z.T @ (y - p) - R @ b
        H = Z.T @ (Z * W[:, None]) + R
        step = np.linalg.solve(H, g)
        b = b + step
        if np.abs(step).max() < 1e-8:
            break
    return b, mu, sd


def logistic_predict(b, mu, sd, X):
    Z = np.hstack([np.ones((len(X), 1)), (np.asarray(X, float) - mu) / sd])
    return 1 / (1 + np.exp(-Z @ b))


def auc(y, s):
    y = np.asarray(y); s = np.asarray(s)
    pos, neg = s[y == 1], s[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return None
    r = rank(np.concatenate([pos, neg]))
    return float((r[:len(pos)].sum() - len(pos) * (len(pos) - 1) / 2) / (len(pos) * len(neg)) + 0)  # rank is 0-based: fix below


def auc2(y, s):
    y = np.asarray(y); s = np.asarray(s)
    pos, neg = s[y == 1], s[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return None
    r = rank(np.concatenate([pos, neg])) + 1
    return float((r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def dsr(sr, n_obs, n_trials, skew=0.0, kurt=3.0, sr_var=None):
    """Deflated Sharpe ratio (Bailey and Lopez de Prado): P(true Sharpe > 0) after n_trials tries.

    sr: per-period Sharpe of the chosen strategy; sr_var: variance of Sharpe estimates across the trials.
    """
    if n_trials < 2 or sr_var is None or n_obs < 5:
        return None
    emc = 0.5772156649
    z1 = _ppf(1 - 1 / n_trials); z2 = _ppf(1 - 1 / (n_trials * math.e))
    sr0 = math.sqrt(sr_var) * ((1 - emc) * z1 + emc * z2)
    den = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr * sr))
    return float(norm_cdf((sr - sr0) * math.sqrt(n_obs - 1) / den))


def _ppf(p):
    # Acklam's rational approximation
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    pl, ph = 0.02425, 1 - 0.02425
    if p < pl:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    if p > ph:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    q = p - 0.5; r = q * q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)


def reality_check(D, n_boot=2000, seed=0, block=3):
    """White's reality check. D: (T, K) excess-return series of K strategies against the benchmark.

    Returns p-value for 'the best strategy has no edge' using a stationary bootstrap.
    """
    D = np.asarray(D, float)
    T, K = D.shape
    if T < 8:
        return None
    mean = D.mean(0)
    stat = np.sqrt(T) * mean.max()
    rng = np.random.default_rng(seed)
    cnt = 0
    for _ in range(n_boot):
        idx = np.empty(T, int)
        i = int(rng.integers(0, T))
        for k in range(T):
            idx[k] = i
            i = (i + 1) % T if rng.random() > 1 / block else int(rng.integers(0, T))
        bm = D[idx].mean(0) - mean
        if np.sqrt(T) * bm.max() >= stat:
            cnt += 1
    return (cnt + 1) / (n_boot + 1)
