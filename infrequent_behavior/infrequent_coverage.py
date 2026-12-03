"""Infrequent behavior and infrequent coverage of event logs, computed on n-grams.

Definitions (paper, Section "Infrequent Behavior Reproducibility")
  n-gram                 sequence of n consecutive activities of a trace.
  G_L                    multiset of the n-grams of the traces of log L; G_L(x) is the number of occurrences
                         of x in the traces of L (every occurrence is counted, also within the same trace).
  Inf_theta(L)           infrequent behavior of L: the least frequent n-grams that jointly account for at most
                         100*(1-theta)% of the n-gram occurrences of L. N-grams with the same number of
                         occurrences are added in a fixed order (alphabetical) as long as the threshold is
                         not exceeded.
  IC_theta(L1, L2)       infrequent coverage: fraction of the infrequent behavior of L1 that occurs at least
                         once in L2, each n-gram counting as many times as it occurs in L1:
                         |[x in Inf_theta(L1) | x in G_L2]| / |Inf_theta(L1)|

The functions work on pandas DataFrames with the XES column names (case:concept:name, concept:name and,
optionally, lifecycle:transition); read_log() also accepts the column names used by the compared techniques.
"""
from collections import Counter
import pandas as pd

CASE, ACTIVITY, LIFECYCLE = 'case:concept:name', 'concept:name', 'lifecycle:transition'
RENAME = {'caseid': CASE, 'case_id': CASE, 'task': ACTIVITY, 'activity': ACTIVITY, 'activity_name': ACTIVITY}


def read_log(path):
    """Read an event log (.xes or .csv) as a DataFrame with the XES column names, in file order."""
    if str(path).lower().endswith(('.xes', '.xes.gz')):
        import pm4py
        df = pm4py.convert_to_dataframe(pm4py.read_xes(str(path)))
    else:
        with open(path) as f:
            first = f.readline()
        df = pd.read_csv(path, sep=';' if first.count(';') > first.count(',') else ',')
    return standardize(df)


def standardize(df):
    """Rename the case and activity columns to the XES names (existing XES columns are never overwritten)."""
    df = df.rename(columns={old: new for old, new in RENAME.items() if old in df.columns and new not in df.columns})
    return df.assign(**{CASE: df[CASE].astype(str)})


def activity_sequences(df, lifecycle='complete', short_labels=False, merge_duplicated_events=False):
    """Multiset (Counter) of the activity sequences of the traces of a log, in the order of the events in the log.

    lifecycle                if the log has a lifecycle column, only the events with this transition are kept
                             ('complete' or 'start'; 'start' falls back to 'complete' if there is none).
                             Logs with one row per activity are used as they are.
    short_labels             cut the activity labels at ' - ' (Production: the techniques other than the
                             baseline do not generate the machine suffix of the activity).
    merge_duplicated_events  for logs without lifecycle that write every event twice (VAE): keep one of the two.
    Artificial 'Start' / 'End' events are dropped.
    """
    if LIFECYCLE in df.columns and df[LIFECYCLE].notna().any():
        d = df[df[LIFECYCLE] == lifecycle]
        if lifecycle == 'start' and not len(d):
            d = df[df[LIFECYCLE] == 'complete']
    else:
        d = df
        if merge_duplicated_events:
            keep = []
            for _, g in d.groupby(CASE, sort=False):
                a = g[ACTIVITY].tolist()
                keep += list(g.index[0::2]) if len(a) % 2 == 0 and a[0::2] == a[1::2] else list(g.index)
            d = d.loc[keep]
    d = d[~d[ACTIVITY].astype(str).str.strip().str.lower().isin(['start', 'end'])]
    act = d[ACTIVITY].astype(str)
    if short_labels:
        act = act.str.split(' - ').str[0].str.strip()
    return Counter(act.groupby(d[CASE], sort=False).agg(tuple))


def n_grams(sequences, n):
    """Multiset G_L of the n-grams: Counter {n-gram: number of occurrences in the traces of the log}."""
    grams = Counter()
    for seq, count in sequences.items():
        for i in range(len(seq) - n + 1):
            grams[seq[i:i + n]] += count
    return grams


def infrequent_behavior(grams, theta=0.95):
    """Inf_theta(L): Counter with the infrequent n-grams of the multiset `grams` and their occurrences.

    The n-grams are sorted by decreasing number of occurrences (ties in alphabetical order); an n-gram is
    infrequent if the n-grams before it already account for at least 100*theta% of the occurrences.
    """
    total = sum(grams.values())
    infrequent, before = Counter(), 0
    for gram, count in sorted(grams.items(), key=lambda kv: (-kv[1], str(kv[0]))):
        if before >= theta * total - 1e-9:
            infrequent[gram] = count
        before += count
    return infrequent


def infrequent_coverage(grams_1, grams_2, theta=0.95):
    """IC_theta(L1, L2) in [0, 1] given the n-gram multisets of the two logs (NaN if Inf_theta(L1) is empty)."""
    infrequent = infrequent_behavior(grams_1, theta)
    total = sum(infrequent.values())
    if not total:
        return float('nan')
    return sum(count for gram, count in infrequent.items() if gram in grams_2) / total


def log_infrequent_coverage(log_1, log_2, n=2, theta=0.95, lifecycles=('complete',), short_labels=False,
                            merge_duplicated_events=False):
    """IC_theta(L1, L2) on n-grams for two logs given as DataFrames.

    lifecycles  event orderings of L1 to consider when it has lifecycle information: ('complete',) orders the
                activities by completion; ('complete', 'start') also tries the order by start and returns the
                highest coverage. The latter is used for the techniques that generate one row per activity,
                since their logs do not say which of the two orderings they follow.
    """
    grams_2 = n_grams(activity_sequences(log_2, 'complete', short_labels, merge_duplicated_events), n)
    values = [infrequent_coverage(n_grams(activity_sequences(log_1, lc, short_labels), n), grams_2, theta) for lc in lifecycles]
    values = [v for v in values if v == v]
    return max(values) if values else float('nan')
