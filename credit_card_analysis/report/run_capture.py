"""
รันทุก Part ตามลำดับ (เหมือนกด Run all ใน Colab) แล้วเก็บผลลัพธ์จริงไว้ทำรายงาน PDF
    - ข้อความที่ print           -> เก็บเป็นข้อความ
    - ตาราง (DataFrame)          -> เก็บเป็น HTML table (ภาษาไทยไม่เพี้ยนเหมือน to_string)
    - กราฟ (plt.show)            -> บันทึกเป็น PNG
ผลทั้งหมดบันทึกใน report/build/outputs.json

วิธีรัน (จาก folder credit_card_analysis):  python report/run_capture.py
"""

import contextlib
import io
import json
import os
import sys
import types

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                                   # credit_card_analysis/
BUILD = os.path.join(HERE, "build")
os.makedirs(os.path.join(BUILD, "fig"), exist_ok=True)

PARTS = [
    ("p1", "part1_data_cleaning.py"),
    ("p1b", "part1_summary_tables.py"),
    ("p2", "part2_default_rate.py"),
    ("p2b", "part2_default_rate_summary.py"),
    ("p3", "part3_features.py"),
    ("p4", "part4_woe_iv.py"),
    ("p5", "part5_models.py"),
    ("p5b", "part5b_equation.py"),
    ("p5c", "part5c_interpretation.py"),
    ("p6", "part6_validation.py"),
    ("p7", "part7_scorecard.py"),
    ("p7b", "part7b_risk_management.py"),
]

# ---------------------------------------------------------------------------
# เก็บตาราง: แทน DataFrame.to_string / Series.to_string ด้วย token แล้วเก็บ HTML ไว้
# ---------------------------------------------------------------------------
TABLES = []
_orig_df_to_string = pd.DataFrame.to_string
_orig_s_to_string = pd.Series.to_string


def _fmt(x):
    if isinstance(x, (float, np.floating)):
        if np.isnan(x):
            return "–"
        if float(x).is_integer() and abs(x) >= 1:
            return f"{x:,.0f}"
        return f"{x:,.3f}".rstrip("0").rstrip(".") if abs(x) < 1e6 else f"{x:,.0f}"
    if isinstance(x, (int, np.integer)):
        return f"{x:,}"
    return str(x)


def _table_html(df, index=True, header=True):
    df = df.copy()
    for c in df.columns:
        df[c] = df[c].map(_fmt)
    if index:
        df.index = [_fmt(i) for i in df.index]
    return df.to_html(index=index, header=header, escape=True, border=0, classes="out-table")


def _df_to_string(self, *a, index=True, header=True, **k):
    TABLES.append(_table_html(self, index=index, header=header))
    return f"\x00T{len(TABLES) - 1}\x00"


def _s_to_string(self, *a, index=True, **k):
    TABLES.append(_table_html(self.to_frame(name=self.name if self.name is not None else ""), index=index))
    return f"\x00T{len(TABLES) - 1}\x00"


pd.DataFrame.to_string = _df_to_string
pd.Series.to_string = _s_to_string

# ---------------------------------------------------------------------------
# เลียนแบบ IPython ให้ฟังก์ชัน show() ของแต่ละ Part แสดงเป็นตาราง
# ---------------------------------------------------------------------------
plt.switch_backend("Agg")                                      # ตั้ง backend ก่อนใส่ IPython ปลอม
plt.close(plt.figure())
ipy = types.ModuleType("IPython")
ipy_display = types.ModuleType("IPython.display")
ipy.get_ipython = lambda: object()


class Math:                                                    # สูตร LaTeX ใน Part 5b (มีแบบข้อความอยู่แล้ว)
    def __init__(self, s):
        self.s = s


def display(obj):
    if isinstance(obj, Math):
        return
    data = getattr(obj, "data", obj)                           # pandas Styler -> DataFrame
    if isinstance(data, pd.DataFrame):
        hidden = any(getattr(obj, "hide_index_", [False]))       # show() ซ่อน index ไว้
        TABLES.append(_table_html(data, index=not hidden))
        print(f"\x00T{len(TABLES) - 1}\x00")
    else:
        print(obj)


ipy_display.display = display
ipy_display.Math = Math
ipy.display = ipy_display
sys.modules["IPython"] = ipy
sys.modules["IPython.display"] = ipy_display

# ---------------------------------------------------------------------------
# เก็บกราฟ
# ---------------------------------------------------------------------------
FIGS = []
current = {"part": ""}


def _show(*a, **k):
    name = f"{current['part']}_{len(FIGS)}.png"
    plt.savefig(os.path.join(BUILD, "fig", name), dpi=130, bbox_inches="tight")
    plt.close("all")
    FIGS.append(name)
    print(f"\x00F{name}\x00")


plt.show = _show

# ---------------------------------------------------------------------------
# รันทุก Part ใน namespace เดียวกัน (เหมือน notebook)
# ---------------------------------------------------------------------------
os.chdir(ROOT)
g = {"__name__": "__main__"}
outputs = {}
for key, fname in PARTS:
    current["part"] = key
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        exec(compile(open(fname, encoding="utf-8").read(), fname, "exec"), g)
    outputs[key] = buf.getvalue()
    print(f"{key:4s} {fname:32s} OK  ({len(buf.getvalue()):,} chars)", file=sys.stderr)

# ---------------------------------------------------------------------------
# ผลเสริมที่ใช้ตอบคำถามระหว่างทาง (ตัวเลขทั้งหมดคำนวณจริงจากข้อมูลชุดปัจจุบัน)
# ---------------------------------------------------------------------------
extra = {}
raw = pd.read_csv(os.path.join(ROOT, "data", "UCI_Credit_Card.csv"))
T = "default.payment.next.month"
unk = raw["EDUCATION"].isin([0, 5, 6]) | (raw["MARRIAGE"] == 0)
extra["unknown"] = {
    "all_rate": raw[T].mean(), "n_drop": int(unk.sum()), "drop_rate": raw.loc[unk, T].mean(),
    "left_n": int((~unk).sum()), "left_rate": raw.loc[~unk, T].mean(),
    "edu": raw.groupby("EDUCATION")[T].agg(["count", "mean"]).reset_index().values.tolist(),
    "mar": raw.groupby("MARRIAGE")[T].agg(["count", "mean"]).reset_index().values.tolist(),
}
feat = [c for c in raw.columns if c not in ("ID", T)]
dmask = raw.duplicated(subset=feat, keep=False)
d = raw[dmask].copy()
amt = [c for c in raw.columns if "AMT" in c]
d["zero"] = (d[amt] == 0).all(axis=1)
grp = d.groupby(feat)
extra["dups"] = {
    "n": int(dmask.sum()), "groups": int(grp.ngroups), "zero": int(d["zero"].sum()),
    "conflict": int((grp[T].nunique() > 1).sum()),
    "nonzero_rows": d[~d["zero"]].sort_values(feat)[["ID", "LIMIT_BAL", "AGE", "BILL_AMT1", "PAY_AMT1", T]]
    .values.tolist(),
}

# ตัวอย่างลูกค้า ID 225 (ใช้อธิบาย Part 3)
feat_df = pd.read_csv(os.path.join(ROOT, "data", "UCI_Credit_Card_features.csv"))
c225 = feat_df[feat_df["ID"] == 225].iloc[0]
extra["c225"] = {k: (float(v) if isinstance(v, (int, float, np.integer, np.floating)) else v)
                 for k, v in c225.items()}

# logistic แบบ statsmodels: pseudo R² ทีละตัว + เบต้ามาตรฐาน (ตอบคำถาม "ทำไมไม่ใช้เบต้า / R²")
import statsmodels.api as sm  # noqa: E402

clean = pd.read_csv(os.path.join(ROOT, "data", "UCI_Credit_Card_clean.csv"))
y = clean["DEFAULT"]
X = pd.DataFrame({
    "PAY_0": clean["PAY_0"], "LIMIT_BAL": clean["LIMIT_BAL"], "AGE": clean["AGE"],
    "MALE": (clean["SEX"] == 1).astype(int),
    "EDU_UNI": (clean["EDUCATION"] == 2).astype(int), "EDU_HS": (clean["EDUCATION"] == 3).astype(int),
    "EDU_OTHER": (clean["EDUCATION"] == 4).astype(int),
    "MARRIED": (clean["MARRIAGE"] == 1).astype(int), "MAR_OTHER": (clean["MARRIAGE"] == 3).astype(int),
})
groups = {"PAY_0": ["PAY_0"], "LIMIT_BAL": ["LIMIT_BAL"], "AGE": ["AGE"], "SEX": ["MALE"],
          "EDUCATION": ["EDU_UNI", "EDU_HS", "EDU_OTHER"], "MARRIAGE": ["MARRIED", "MAR_OTHER"]}
extra["pseudo_r2"] = sorted([(k, float(sm.Logit(y, sm.add_constant(X[v])).fit(disp=0).prsquared))
                             for k, v in groups.items()], key=lambda t: -t[1])
Z = (X - X.mean()) / X.std()
m = sm.Logit(y, sm.add_constant(Z)).fit(disp=0)
extra["std_beta"] = [(k, float(m.params[k]), float(np.exp(m.params[k])), float(m.pvalues[k]))
                     for k in m.params.abs().sort_values(ascending=False).index if k != "const"]
extra["full_r2"] = float(m.prsquared)

# ค่าหลักจาก namespace ของ notebook
extra["logit_b0"] = float(g["logit"].intercept_[0])
extra["logit_betas"] = dict(zip(g["FEATURES"], map(float, g["logit"].coef_[0])))
extra["features"] = list(g["FEATURES"])
extra["n_train"], extra["n_test"] = int(len(g["X_train"])), int(len(g["X_test"]))

json.dump({"outputs": outputs, "tables": TABLES, "figs": FIGS, "extra": extra},
          open(os.path.join(BUILD, "outputs.json"), "w", encoding="utf-8"), ensure_ascii=False, default=str)
print(f"saved {len(TABLES)} tables, {len(FIGS)} figures", file=sys.stderr)
