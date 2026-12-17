"""hashy - compute MD5, SHA-1, SHA-256 and SHA-512 of a file and check it against a known hash."""
import hashlib
import json
import os
import queue
import re
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog

ALGOS = (("MD5", "md5"), ("SHA-1", "sha1"), ("SHA-256", "sha256"), ("SHA-512", "sha512"))
LENGTHS = {32: "MD5", 40: "SHA-1", 64: "SHA-256", 128: "SHA-512"}
CHUNK = 1024 * 1024
MAX_HISTORY = 30


def config_dir(name="hashy"):
    """Return (and create) the per-user settings directory for this app."""
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.path.join(os.path.expanduser("~"), ".config")
    path = os.path.join(base, name)
    os.makedirs(path, exist_ok=True)
    return path


def hash_file(path, on_progress=None, cancel=None):
    """Return {label: hexdigest} for all algorithms, reading the file once.

    on_progress(done_bytes, total_bytes) is called after every chunk. If the
    threading.Event `cancel` is set, returns None early.
    """
    hashers = {label: hashlib.new(name) for label, name in ALGOS}
    total, done = os.path.getsize(path), 0
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(CHUNK)
            if not chunk:
                break
            if cancel is not None and cancel.is_set():
                return None
            for h in hashers.values():
                h.update(chunk)
            done += len(chunk)
            if on_progress:
                on_progress(done, total)
    if on_progress:
        on_progress(total, total)
    return {label: h.hexdigest() for label, h in hashers.items()}


def clean_expected(text):
    """Extract a hex digest from pasted text such as 'ABC123  file.iso' or 'sha256: abc...'."""
    for token in re.split(r"[\s:=]+", text.strip()):
        token = token.lower()
        if re.fullmatch(r"[0-9a-f]+", token) and len(token) in LENGTHS:
            return token
    return ""


def verify(expected, digests):
    """Return (algorithm label or None, matched). None means the length fits no algorithm."""
    expected = clean_expected(expected)
    if not expected:
        return None, False
    label = LENGTHS[len(expected)]
    return label, digests.get(label) == expected


def human_size(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return "%d B" % n if unit == "B" else "%.1f %s" % (n, unit)
        n /= 1024.0


class Hashy:
    def __init__(self, root):
        self.root = root
        root.title("hashy")
        root.geometry("760x520")
        self.store = os.path.join(config_dir(), "history.json")
        self.history = self._load()
        self.inbox = queue.Queue()
        self.cancel = threading.Event()
        self.worker = None
        self.path, self.digests = "", {}
        self.path_var = tk.StringVar()
        self.expected = tk.StringVar()
        self.out = {label: tk.StringVar() for label, _ in ALGOS}
        self.status = tk.StringVar(value="Choose a file to hash.")
        self._build()
        self._refresh_history()
        self.root.after(100, self._poll)

    def _build(self):
        top = ttk.Frame(self.root, padding=8)
        top.pack(fill="x")
        ttk.Entry(top, textvariable=self.path_var, state="readonly").pack(side="left", fill="x", expand=True)
        ttk.Button(top, text="Browse...", command=self.browse).pack(side="left", padx=4)
        self.cancel_btn = ttk.Button(top, text="Cancel", command=self.cancel.set, state="disabled")
        self.cancel_btn.pack(side="left")
        self.bar = ttk.Progressbar(self.root, maximum=100)
        self.bar.pack(fill="x", padx=8)
        grid = ttk.Frame(self.root, padding=8)
        grid.pack(fill="x")
        for row, (label, _) in enumerate(ALGOS):
            ttk.Label(grid, text=label, width=8).grid(row=row, column=0, sticky="w", pady=2)
            ttk.Entry(grid, textvariable=self.out[label], state="readonly", font=("TkFixedFont", 10)
                      ).grid(row=row, column=1, sticky="ew")
            ttk.Button(grid, text="Copy", width=6, command=lambda l=label: self.copy(l)).grid(row=row, column=2, padx=4)
        grid.columnconfigure(1, weight=1)
        check = ttk.LabelFrame(self.root, text="Expected hash", padding=8)
        check.pack(fill="x", padx=8, pady=4)
        ent = ttk.Entry(check, textvariable=self.expected)
        ent.pack(side="left", fill="x", expand=True)
        ttk.Button(check, text="Paste", command=self.paste).pack(side="left", padx=4)
        self.verdict = tk.Label(check, text="", width=26, anchor="w")
        self.verdict.pack(side="left")
        self.expected.trace_add("write", lambda *a: self.show_verdict())
        self.tree = ttk.Treeview(self.root, columns=("when", "size", "sha256"), height=6)
        for col, text, w in (("#0", "File", 240), ("when", "When", 130), ("size", "Size", 80), ("sha256", "SHA-256", 260)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w)
        self.tree.pack(fill="both", expand=True, padx=8, pady=4)
        ttk.Label(self.root, textvariable=self.status, relief="sunken", anchor="w", padding=3).pack(fill="x")
        self.root.bind("<Control-o>", lambda e: self.browse())
        self.root.bind("<Escape>", lambda e: self.cancel.set())

    def browse(self):
        path = filedialog.askopenfilename()
        if path:
            self.start(path)

    def start(self, path):
        if self.worker and self.worker.is_alive():
            self.status.set("Already hashing; cancel first.")
            return
        self.path, self.digests = path, {}
        self.path_var.set(path)
        for var in self.out.values():
            var.set("")
        self.cancel = threading.Event()
        self.cancel_btn.config(state="normal", command=self.cancel.set)
        self.bar["value"] = 0
        self.status.set("Hashing...")
        self.worker = threading.Thread(target=self._work, args=(path, self.cancel), daemon=True)
        self.worker.start()

    def _work(self, path, cancel):
        try:
            result = hash_file(path, lambda d, t: self.inbox.put(("progress", d, t)), cancel)
            self.inbox.put(("done", result))
        except OSError as exc:
            self.inbox.put(("error", str(exc)))

    def _poll(self):
        try:
            while True:
                kind, *args = self.inbox.get_nowait()
                if kind == "progress":
                    done, total = args
                    self.bar["value"] = 100.0 * done / total if total else 100
                    self.status.set("Hashing... %s of %s" % (human_size(done), human_size(total)))
                else:
                    self._finish(kind, args[0])
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _finish(self, kind, payload):
        self.cancel_btn.config(state="disabled")
        if kind == "error":
            self.status.set("Cannot read file: %s" % payload)
        elif payload is None:
            self.status.set("Cancelled.")
        else:
            self.digests = payload
            for label, value in payload.items():
                self.out[label].set(value)
            self.status.set("Done.")
            self._remember()
            self.show_verdict()

    def show_verdict(self):
        if not self.digests or not self.expected.get().strip():
            self.verdict.config(text="", bg=self.root.cget("bg"))
            return
        label, ok = verify(self.expected.get(), self.digests)
        if label is None:
            self.verdict.config(text="Not a valid hash length", bg="#f0d890")
        elif ok:
            self.verdict.config(text="MATCH (%s)" % label, bg="#9be7a6")
        else:
            self.verdict.config(text="DIFFERENT (%s)" % label, bg="#f4a6a6")

    def copy(self, label):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.out[label].get())

    def paste(self):
        try:
            self.expected.set(self.root.clipboard_get().strip())
        except tk.TclError:
            self.status.set("Clipboard is empty.")

    def _load(self):
        try:
            with open(self.store, encoding="utf-8") as fh:
                return [h for h in json.load(fh) if isinstance(h, dict)][:MAX_HISTORY]
        except (OSError, ValueError):
            return []

    def _remember(self):
        size = os.path.getsize(self.path) if os.path.exists(self.path) else 0
        self.history.insert(0, {"path": self.path, "when": time.strftime("%Y-%m-%d %H:%M"),
                                "size": size, "sha256": self.digests["SHA-256"]})
        del self.history[MAX_HISTORY:]
        try:
            with open(self.store, "w", encoding="utf-8") as fh:
                json.dump(self.history, fh, indent=1)
        except OSError:
            pass
        self._refresh_history()

    def _refresh_history(self):
        self.tree.delete(*self.tree.get_children())
        for h in self.history:
            self.tree.insert("", "end", text=os.path.basename(h.get("path", "")),
                             values=(h.get("when", ""), human_size(h.get("size", 0)), h.get("sha256", "")))


def main():
    root = tk.Tk()
    Hashy(root)
    root.mainloop()


if __name__ == "__main__":
    main()
