#!/usr/bin/env python3
"""Infrequent coverage IC_theta(L_test, L_gen) of a set of generated logs, and IC_theta(L_test, L_train).

Example (from the repository root):
    python infrequent_behavior/compute_infrequent_coverage.py \
        --train data/bpi12/logTrain.xes --test data/bpi12/logTest.xes \
        --generated simulations/bpi12/sim.csv --baseline

Options
    --n            n-gram sizes (default: 2 3)
    --theta        threshold (default: 0.95)
    --baseline     the generated logs come from the baseline (same event format as the real logs): the activities
                   of the test log are ordered by completion only. Without it, the order by start is also tried
                   and the highest coverage is kept.
    --short-labels cut the activity labels at ' - ' (Production, techniques other than the baseline)
    --merge-duplicated-events  generated logs that write every event twice (VAE)
    --out          optional CSV file with one row per generated log
"""
import argparse, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from infrequent_coverage import read_log, activity_sequences, n_grams, infrequent_behavior, log_infrequent_coverage


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--train', required=True); p.add_argument('--test', required=True)
    p.add_argument('--generated', nargs='*', default=[])
    p.add_argument('--n', nargs='+', type=int, default=[2, 3]); p.add_argument('--theta', type=float, default=0.95)
    p.add_argument('--baseline', action='store_true'); p.add_argument('--short-labels', action='store_true')
    p.add_argument('--merge-duplicated-events', action='store_true'); p.add_argument('--out')
    a = p.parse_args()
    train, test = read_log(a.train), read_log(a.test)
    lifecycles = ('complete',) if a.baseline else ('complete', 'start')
    rows = []
    for n in a.n:
        grams = n_grams(activity_sequences(test), n)
        inf = infrequent_behavior(grams, a.theta)
        print(f'{n}-grams: {len(inf)} infrequent of {len(grams)} distinct '
              f'({100 * sum(inf.values()) / sum(grams.values()):.1f}% of the occurrences of the test log)')
        ic_train = 100 * log_infrequent_coverage(test, train, n, a.theta)
        print(f'  IC(test, train) = {ic_train:.1f}%')
        values = []
        for path in a.generated:
            v = 100 * log_infrequent_coverage(test, read_log(path), n, a.theta, lifecycles, a.short_labels, a.merge_duplicated_events)
            values.append(v); rows.append(dict(n=n, theta=a.theta, log=path, infrequent_coverage=v, ic_test_train=ic_train))
        if values:
            print(f'  IC(test, gen)   = {np.mean(values):.1f}% +- {np.std(values, ddof=1) if len(values) > 1 else 0:.1f} '
                  f'over {len(values)} generated log(s)')
    if a.out and rows:
        pd.DataFrame(rows).to_csv(a.out, index=False)


if __name__ == '__main__':
    main()
