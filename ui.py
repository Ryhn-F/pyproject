import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from deduplicator import delete_duplicate, find_duplicates
from models import DuplicateFile


def format_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            if unit == "B":
                return f"{value:,.0f} {unit}"
            return f"{value:,.2f} {unit}"
        value /= 1024
    return f"{size} B"


class FileDeduplicatorApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Pencari File Duplikat")
        self.root.geometry("900x500")
        self.folder = tk.StringVar()
        self.status = tk.StringVar(value="Pilih folder untuk mulai.")
        self.files: dict[str, DuplicateFile] = {}
        self.events: queue.Queue = queue.Queue()
        self.create_widgets()
        self.root.after(100, self.process_events)

    def create_widgets(self) -> None:
        frame = ttk.Frame(self.root, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(2, weight=1)

        ttk.Label(
            frame, text="Pencari File Duplikat", font=("Segoe UI", 16, "bold")
        ).grid(row=0, column=0, sticky="w", pady=(0, 10))

        folder_frame = ttk.Frame(frame)
        folder_frame.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        folder_frame.columnconfigure(0, weight=1)
        self.folder_entry = ttk.Entry(folder_frame, textvariable=self.folder)
        self.folder_entry.grid(row=0, column=0, sticky="ew")
        self.browse_button = ttk.Button(
            folder_frame, text="Pilih folder", command=self.choose_folder
        )
        self.browse_button.grid(row=0, column=1, padx=6)
        self.scan_button = ttk.Button(folder_frame, text="Scan", command=self.scan)
        self.scan_button.grid(row=0, column=2)

        self.tree = ttk.Treeview(
            frame,
            columns=("duplicate", "original", "size"),
            show="headings",
            selectmode="extended",
        )
        self.tree.heading("duplicate", text="Duplikat (bisa dihapus)")
        self.tree.heading("original", text="File yang dipertahankan")
        self.tree.heading("size", text="Ukuran")
        self.tree.column("duplicate", width=350)
        self.tree.column("original", width=350)
        self.tree.column("size", width=100, anchor="e")
        self.tree.grid(row=2, column=0, sticky="nsew")

        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        scrollbar.grid(row=2, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)

        bottom = ttk.Frame(frame)
        bottom.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        bottom.columnconfigure(0, weight=1)
        ttk.Label(bottom, textvariable=self.status).grid(row=0, column=0, sticky="w")
        self.delete_button = ttk.Button(
            bottom, text="Hapus yang dipilih", command=self.delete_selected
        )
        self.delete_button.grid(row=0, column=1)

    def choose_folder(self) -> None:
        folder = filedialog.askdirectory(title="Pilih folder")
        if folder:
            self.folder.set(folder)

    def scan(self) -> None:
        folder_text = self.folder.get().strip()
        folder = Path(folder_text) if folder_text else None
        if folder is None or not folder.is_dir():
            messagebox.showerror("Folder tidak valid", "Pilih folder terlebih dahulu.")
            return

        for item_id in self.tree.get_children():
            self.tree.delete(item_id)
        self.files.clear()
        self.status.set("Sedang memindai file...")
        self.set_busy(True)
        threading.Thread(target=self.scan_worker, args=(folder,), daemon=True).start()

    def scan_worker(self, folder: Path) -> None:
        try:
            duplicates, errors = find_duplicates(folder)
            self.events.put(("scan_done", duplicates, errors))
        except OSError as error:
            self.events.put(("scan_error", str(error)))

    def show_scan_results(
        self, duplicates: list[DuplicateFile], errors: list[str]
    ) -> None:
        for index, entry in enumerate(duplicates):
            item_id = str(index)
            self.files[item_id] = entry
            self.tree.insert(
                "",
                "end",
                iid=item_id,
                values=(entry.duplicate, entry.original, format_size(entry.size)),
            )

        self.status.set(f"Ditemukan {len(duplicates)} file duplikat.")
        self.set_busy(False)
        if errors:
            messagebox.showwarning(
                "Ada file yang tidak bisa diperiksa",
                f"{len(errors)} file dilewati. Contoh error:\n{errors[0]}",
            )

    def delete_selected(self) -> None:
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo(
                "Belum ada pilihan", "Pilih file duplikat yang ingin dihapus."
            )
            return

        if not messagebox.askyesno(
            "Konfirmasi",
            f"Hapus permanen {len(selected)} file duplikat yang dipilih?",
            icon="warning",
        ):
            return

        entries = [(item_id, self.files[item_id]) for item_id in selected]
        self.status.set("Memverifikasi dan menghapus file...")
        self.set_busy(True)
        threading.Thread(
            target=self.delete_worker, args=(entries,), daemon=True
        ).start()

    def delete_worker(self, entries: list[tuple[str, DuplicateFile]]) -> None:
        results = []
        for item_id, entry in entries:
            try:
                delete_duplicate(entry)
                results.append((item_id, True, ""))
            except OSError as error:
                results.append((item_id, False, str(error)))
        self.events.put(("delete_done", results))

    def show_delete_results(self, results: list[tuple[str, bool, str]]) -> None:
        deleted = 0
        errors = []
        for item_id, success, error in results:
            if success:
                self.tree.delete(item_id)
                self.files.pop(item_id, None)
                deleted += 1
            else:
                entry = self.files[item_id]
                errors.append(f"{entry.duplicate}: {error}")

        self.status.set(f"{deleted} file dihapus.")
        self.set_busy(False)
        if errors:
            messagebox.showwarning("Sebagian file tidak dihapus", "\n".join(errors[:5]))

    def set_busy(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        self.folder_entry.configure(state=state)
        self.browse_button.configure(state=state)
        self.scan_button.configure(state=state)
        self.delete_button.configure(state=state)

    def process_events(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == "scan_done":
                    self.show_scan_results(event[1], event[2])
                elif event[0] == "scan_error":
                    self.status.set("Scan gagal. Coba pilih folder lain.")
                    self.set_busy(False)
                    messagebox.showerror("Scan gagal", event[1])
                elif event[0] == "delete_done":
                    self.show_delete_results(event[1])
        except queue.Empty:
            pass
        self.root.after(100, self.process_events)
