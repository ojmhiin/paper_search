"""Loader for pack discharge CSVs (98S pack, 1 s logging, cell voltages + 4 temps)."""
import io, re
import numpy as np, pandas as pd

def _t2s(s):
    s = str(s).strip()
    h, m, sec = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)

def load_pack(path):
    raw = open(path, encoding="utf-8-sig", errors="replace").read().splitlines()
    hdr = next(i for i, l in enumerate(raw) if l.startswith("스텝,작업타입"))
    df = pd.read_csv(io.StringIO("\n".join(raw[hdr:])), low_memory=False)
    df = df.rename(columns={"스텝": "step", "작업타입": "mode", "전압(V)": "V", "전류(A)": "I",
                            "용량(Ah)": "Ah", "작업 시간(hh:mm:ss)": "t_str", "스텝 시간(hh:mm:ss)": "ts_str",
                            "최소전압": "Vmin", "최대전압": "Vmax", "평균전압": "Vavg",
                            "최소온도": "Tmin", "최대온도": "Tmax", "평균온도": "Tavg",
                            "최소전압 채널": "Vmin_ch", "최대전압 채널": "Vmax_ch"})
    df = df.copy(); df["t"] = df["t_str"].map(_t2s)
    cells = [c for c in df.columns if re.fullmatch(r"Cell\d+", c)]
    temps = [c for c in df.columns if re.fullmatch(r"Temp\d+", c)]
    for c in cells + temps + ["V", "I", "Ah", "Vmin", "Vmax", "Tmin", "Tmax", "Tavg"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df, cells, temps
