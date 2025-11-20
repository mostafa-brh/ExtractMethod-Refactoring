import re
import pandas as pd
import sys, contextlib


TXT_PATH = ".\jasml 0.10\long_methods(0.5).txt"     # predictions TXT
CSV_PATH = ".\jasml 0.10\Long_Methods.csv"     # ground-truth CSV
OUT_PATH = r".\jasml 0.10\Results(0.5).txt"         # output TXT


# --- 1) Robustly parse (Class, Method) predictions from TXT ---
predicted = set()
meth, cls = None, None
with open(TXT_PATH, "r", encoding="utf-8", errors="ignore") as f:
    for raw in f:
        line = raw.strip()
        m_method = re.match(r"(?i)^method\s*:\s*(.+)$", line)
        m_class  = re.match(r"(?i)^class\s*:\s*(.+)$",  line)
        if m_method:
            meth = m_method.group(1).strip()
        if m_class:
            cls = m_class.group(1).strip()
        # record as soon as we have both, regardless of order
        if meth and cls:
            predicted.add((cls, meth))
            meth, cls = None, None

# --- 2) Read CSV and build y_true / y_pred ---
df = pd.read_csv(CSV_PATH)

label = (df["is_long_method"]
         .astype(str).str.strip().str.lower()
         .map({"true": True, "false": False, "1": True, "0": False, "yes": True, "no": False}))
y_true = label.fillna(False).astype(bool).values

keys   = list(zip(df["Class"].astype(str).str.strip(),
                  df["Method"].astype(str).str.strip()))
y_pred = [k in predicted for k in keys]

# --- 3) Confusion matrix + metrics ---
TP = sum(yp and yt       for yp, yt in zip(y_pred, y_true))
FP = sum(yp and not yt   for yp, yt in zip(y_pred, y_true))
TN = sum((not yp) and (not yt) for yp, yt in zip(y_pred, y_true))
FN = sum((not yp) and yt for yp, yt in zip(y_pred, y_true))
N  = len(y_true)

accuracy  = (TP + TN) / N if N else float("nan")
recall    = TP / (TP + FN) if (TP + FN) else float("nan")
precision = TP / (TP + FP) if (TP + FP) else float("nan")
f1        = 2 * precision * recall / (precision + recall) if (precision + recall) else float("nan")

class Tee:
    def __init__(self, *streams): self.streams = streams
    def write(self, data):
        for s in self.streams:
            s.write(data); s.flush()
    def flush(self):
        for s in self.streams: s.flush()

with open(OUT_PATH, "w", encoding="utf-8") as fout:
    tee = Tee(sys.stdout, fout)
    with contextlib.redirect_stdout(tee):
        print(f"N = {N}")
        print(f"TP = {TP}, FP = {FP}, TN = {TN}, FN = {FN}")
        print(f"Accuracy = {accuracy:.4f}")
        print(f"Recall = {recall:.4f}")
        print(f"Precision = {precision:.4f}")
        print(f"F1 = {f1:.4f}")

        # --- 4) Lists of FP and FN (optional) ---
        print("\nFalse Positives (predicted Long but actually Not Long):")
        for (k, yt, yp) in zip(keys, y_true, y_pred):
            if yp and not yt:
                print(f"  {k[0]} | {k[1]}")

        print("\nFalse Negatives (predicted Not Long but actually Long):")
        for (k, yt, yp) in zip(keys, y_true, y_pred):
            if (not yp) and yt:
                print(f"  {k[0]} | {k[1]}")