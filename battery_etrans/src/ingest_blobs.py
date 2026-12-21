"""Move Drive-downloaded blob CSVs into ../data/raw/normal, identified by exact file size
(sizes are unique in normal_index.tsv). Prints progress and remaining IDs."""
import glob, os, re, shutil, sys
T = sys.argv[1]
idx = [l.rstrip("\n").split("\t") for l in open("normal_index.tsv")]
by_size = {int(s): (i, t) for i, s, t in idx}
dst = "../data/raw/normal"
for f in glob.glob(f"{T}/mcp-Google_Drive-blob-*.csv"):
    s = os.path.getsize(f)
    if s in by_size:
        i, t = by_size[s]
        m = re.search(r"case2_(\d{14})_(P\d-\d+)", t)
        name = f"{m.group(1)}_{m.group(2)}" + ("_55deg" if "55도" in t else "")
        out = f"{dst}/{name}.csv"
        if not os.path.exists(out):
            shutil.move(f, out)
        else:
            os.remove(f)
have = {os.path.getsize(f) for f in glob.glob(f"{dst}/*.csv")}
todo = [i for i, s, t in idx if int(s) not in have]
open("../data/todo_ids.txt", "w").write("\n".join(todo) + "\n")
print(f"normal files in place: {len(idx) - len(todo)}/{len(idx)}; remaining {len(todo)}")
