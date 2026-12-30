"""Separate Windows desktop approval window. No command execution in this process."""

import json
import sys
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText


def main():
    data = json.load(sys.stdin)
    window = tk.Tk()
    window.title("Deskline | Task review")
    window.geometry("780x470")
    window.attributes("-topmost", True)
    panel = ttk.Frame(window, padding=18)
    panel.pack(fill="both", expand=True)
    ttk.Label(panel, text="Review this task", font=("Segoe UI", 16, "bold")).pack(anchor="w")
    ttk.Label(panel, text=f"{data['shell']}   |   {data['cwd']}").pack(anchor="w", pady=6)
    ttk.Label(panel, text=data["task"], wraplength=730).pack(anchor="w", pady=6)
    box = ScrolledText(panel, font=("Consolas", 11), wrap="char", height=9)
    box.insert("1.0", data["command"])
    box.configure(state="disabled")
    box.pack(fill="both", expand=True)
    ttk.Label(
        panel,
        text=(
            "Send this prompt to T3's configured provider. It may use cloud credits and edit this project."
            if data["shell"] == "T3 Code"
            else "Approves all steps shown, once. Runs as your Windows user. Results may be spoken."
        ),
    ).pack(anchor="w", pady=10)
    buttons = ttk.Frame(panel)
    buttons.pack(fill="x")

    def allow():
        print("approve", flush=True)
        window.destroy()

    ttk.Button(buttons, text="Run task", command=allow).pack(side="right")
    reject = ttk.Button(buttons, text="Reject", command=window.destroy)
    reject.pack(side="right", padx=10)
    reject.focus_set()
    window.bind("<Escape>", lambda event: window.destroy())
    window.after(60000, window.destroy)
    window.mainloop()


if __name__ == "__main__":
    main()
