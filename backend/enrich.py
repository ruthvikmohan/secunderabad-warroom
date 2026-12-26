import random

import pandas as pd


def add_locations(df):
    df = df.copy()
    df["lat"] = 17.45 + (df.index * 0.0008)
    df["lon"] = 78.48 + (df.index * 0.0008)
    return df


def add_demographics(df, seed=None):
    df = df.copy()
    langs = ["Telugu", "Hindi", "Tamil", "Urdu"]
    rng = random.Random(seed)
    df["dominant_language"] = [rng.choice(langs) for _ in range(len(df))]
    return df
