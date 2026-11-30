import tkinter as tk

from ui import FileDeduplicatorApp


def main() -> None:
    root = tk.Tk()
    FileDeduplicatorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
