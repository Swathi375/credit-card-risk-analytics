import sys, nbformat, time
from nbclient import NotebookClient
p = sys.argv[1]; nb = nbformat.read(p, 4); t = time.time()
NotebookClient(nb, timeout=3000, kernel_name="python3", resources={"metadata": {"path": "notebooks"}}).execute()
nbformat.write(nb, p); print("executed", p, round(time.time() - t), "s")
