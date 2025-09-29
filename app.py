#!/usr/bin/env python3
"""
Single-file To-Do Manager
- Archive (left) and Finished (right) panels are slimmer
- Center task list is dominant
- All buttons visible on archive/finished/task cards
- Self-contained Task model + JSON storage + utils
"""

import os
import json
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.scrolledtext import ScrolledText
from typing import List, Optional

# ---------- Paths ----------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TASKS_PATH = os.path.join(BASE_DIR, "tasks.json")
ARCHIVE_PATH = os.path.join(BASE_DIR, "archive.json")
LOG_PATH = os.path.join(BASE_DIR, "todo.log")

logging.basicConfig(filename=LOG_PATH, level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")

# ---------- Colors ----------
APP_COLORS = {
    "bg_main": "#f8fafc",
    "bg_card": "#ffffff",
    "bg_header": "#ffffff",
    "text_primary": "#1e293b",
    "text_secondary": "#64748b",
    "accent": "#6366f1",
    "border": "#e2e8f0",
    "hover": "#eef2ff",
    "success": "#10b981",
    "error": "#ef4444",
    "archive": "#94a3b8"
}

PRIORITY_COLORS = {
    "high": "#f43f5e",
    "medium": "#6366f1",
    "low": "#10b981",
    "done": "#64748b",
    "archived": "#94a3b8"
}

# ---------- Model + Storage + Utils ----------
@dataclass
class Task:
    id: int
    title: str
    description: str = ""
    status: str = "pending"   # pending / done / archived
    priority: str = "medium"  # low / medium / high
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    due_date: Optional[str] = None
    duration_seconds: int = 0
    remaining_seconds: int = 0

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        return cls(
            id=int(data.get("id", 0)),
            title=data.get("title", ""),
            description=data.get("description", ""),
            status=data.get("status", "pending"),
            priority=data.get("priority", "medium"),
            created_at=data.get("created_at") or datetime.now().isoformat(),
            due_date=data.get("due_date"),
            duration_seconds=int(data.get("duration_seconds", 0) or 0),
            remaining_seconds=int(data.get("remaining_seconds", 0) or 0),
        )

def load_tasks(path: str) -> List[Task]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return [Task.from_dict(item) for item in data] if isinstance(data, list) else []
    except FileNotFoundError:
        return []
    except json.JSONDecodeError:
        logging.exception("Failed to parse JSON from %s", path)
        return []

def save_tasks(path: str, tasks: List[Task]) -> None:
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump([t.to_dict() for t in tasks], f, indent=2, ensure_ascii=False)
    except Exception:
        logging.exception("Failed to save tasks to %s", path)

def get_next_id(tasks: List[Task]) -> int:
    return max((int(t.id) for t in tasks), default=0) + 1

def format_duration(seconds: Optional[int]) -> str:
    seconds = int(seconds or 0)
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}"

# ---------- UI ----------
class TodoApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("To-Do Manager")

        try:
            self.root.state("zoomed")
        except Exception:
            self.root.geometry("1200x700")
        self.root.minsize(900, 560)

        self.style = ttk.Style(root)
        self._setup_style()

        self.archived_tasks: List[Task] = load_tasks(ARCHIVE_PATH)
        self.tasks: List[Task] = [t for t in load_tasks(TASKS_PATH) if t.status != "archived"]
        self.timers, self.timer_labels = {}, {}

        self._build_ui()
        self._render_tasks()
        self._render_archive()
        self._render_finished()

    def _setup_style(self):
        try:
            self.style.theme_use("clam")
        except Exception:
            pass
        default_font = ("Segoe UI", 10)
        self.style.configure(".", font=default_font, background=APP_COLORS["bg_main"])
        self.style.configure("Card.TFrame", background=APP_COLORS["bg_card"], relief="solid", borderwidth=1)
        self.style.configure("Header.TLabel", font=("Segoe UI", 20, "bold"), foreground=APP_COLORS["text_primary"])
        self.root.configure(bg=APP_COLORS["bg_main"])

    def _build_ui(self):
        # Main frame
        self.main_frame = ttk.Frame(self.root, padding=10)
        self.main_frame.pack(expand=True, fill="both")
        self.main_frame.columnconfigure(0, weight=1)
        self.main_frame.columnconfigure(1, weight=3)
        self.main_frame.columnconfigure(2, weight=1)
        self.main_frame.rowconfigure(1, weight=1)

        # Top bar
        header_frame = ttk.Frame(self.main_frame, style="Card.TFrame", padding=10)
        header_frame.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 10))
        ttk.Label(header_frame, text="📋 To-Do Manager", style="Header.TLabel").pack(side="left")
        ttk.Button(header_frame, text="＋ Add Task", command=self._add_task_dialog).pack(side="right", padx=5)

        # Search
        search_frame = ttk.Frame(header_frame)
        search_frame.pack(side="right", padx=10)
        ttk.Label(search_frame, text="🔍").pack(side="left")
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(search_frame, textvariable=self.search_var, width=25)
        search_entry.pack(side="left", padx=5)
        search_entry.bind("<KeyRelease>", lambda e: self._render_tasks())

        # Filters
        filter_frame = ttk.Frame(header_frame)
        filter_frame.pack(side="right", padx=10)
        self.filter_var = tk.StringVar(value="all")
        for text, val in [("All", "all"), ("Pending", "pending"), ("Done", "done"), ("High Priority", "high")]:
            ttk.Radiobutton(filter_frame, text=text, value=val, variable=self.filter_var,
                            command=self._render_tasks).pack(side="left", padx=2)

        # Archive panel
        archive_frame = ttk.LabelFrame(self.main_frame,
                                       text=f"📦 Archive ({len(self.archived_tasks)})",
                                       padding=10, labelanchor="n")
        archive_frame.grid(row=1, column=0, sticky="nsew", padx=5, pady=5)
        self.archive_list = tk.Frame(archive_frame, bg=APP_COLORS["bg_main"])
        self.archive_list.pack(expand=True, fill="both")

        # Task panel
        tasks_frame = ttk.LabelFrame(self.main_frame,
                                     text=f"📝 Tasks ({len(self.tasks)})",
                                     padding=10, labelanchor="n")
        tasks_frame.grid(row=1, column=1, sticky="nsew", padx=5, pady=5)
        self.task_list = tk.Frame(tasks_frame, bg=APP_COLORS["bg_main"])
        self.task_list.pack(expand=True, fill="both")

        # Finished panel
        finished_frame = ttk.LabelFrame(self.main_frame,
                                        text=f"✅ Finished ({len([t for t in self.tasks if t.status == 'done'])})",
                                        padding=10, labelanchor="n")
        finished_frame.grid(row=1, column=2, sticky="nsew", padx=5, pady=5)
        self.finished_list = tk.Frame(finished_frame, bg=APP_COLORS["bg_main"])
        self.finished_list.pack(expand=True, fill="both")

    # ---------- Render ----------
    def _render_tasks(self):
        for w in self.task_list.winfo_children(): w.destroy()
        search, filter_val = self.search_var.get().lower(), self.filter_var.get()
        tasks = [t for t in self.tasks if search in t.title.lower() or search in t.description.lower()]
        if filter_val != "all":
            tasks = [t for t in tasks if t.status == filter_val or t.priority == filter_val]
        for task in tasks:
            self._create_task_card(self.task_list, task)
        self._update_headers()

    def _render_archive(self):
        for w in self.archive_list.winfo_children(): w.destroy()
        for task in self.archived_tasks:
            self._create_task_card(self.archive_list, task, is_archive=True)
        self._update_headers()

    def _render_finished(self):
        for w in self.finished_list.winfo_children(): w.destroy()
        for task in [t for t in self.tasks if t.status == "done"]:
            self._create_task_card(self.finished_list, task, is_finished=True)
        self._update_headers()

    def _update_headers(self):
        for child in self.main_frame.winfo_children():
            if isinstance(child, ttk.LabelFrame):
                if "Archive" in child.cget("text"):
                    child.config(text=f"📦 Archive ({len(self.archived_tasks)})")
                elif "Tasks" in child.cget("text"):
                    child.config(text=f"📝 Tasks ({len([t for t in self.tasks if t.status == 'pending'])})")
                elif "Finished" in child.cget("text"):
                    child.config(text=f"✅ Finished ({len([t for t in self.tasks if t.status == 'done'])})")

    # ---------- Task Cards ----------
    def _create_task_card(self, parent, task: Task, is_archive=False, is_finished=False):
        card = ttk.Frame(parent, style="Card.TFrame", padding=10)
        card.pack(fill="x", pady=4)

        header = ttk.Frame(card)
        header.pack(fill="x")
        ttk.Label(header, text=task.title, font=("Segoe UI", 11, "bold"),
                  foreground=PRIORITY_COLORS.get(task.priority, APP_COLORS["text_primary"])).pack(side="left", anchor="w")
        ttk.Label(header, text=f"Created: {task.created_at.split('T')[0]}",
                  font=("Segoe UI", 8), foreground=APP_COLORS["text_secondary"]).pack(side="right")

        if task.description:
            ttk.Label(card, text=task.description, wraplength=400,
                      font=("Segoe UI", 9), foreground=APP_COLORS["text_secondary"]).pack(anchor="w", pady=(2, 5))

        footer = ttk.Frame(card)
        footer.pack(fill="x")

        if not is_archive and not is_finished:
            ttk.Button(footer, text="✏ Edit", command=lambda t=task: self._edit_task_dialog(t)).pack(side="left", padx=2)
            ttk.Button(footer, text="✔ Done", command=lambda t=task: self._toggle_done(t)).pack(side="left", padx=2)
            ttk.Button(footer, text="📦 Archive", command=lambda t=task: self._archive_task(t)).pack(side="left", padx=2)
            ttk.Button(footer, text="🗑 Delete", command=lambda t=task: self._delete_task(t)).pack(side="left", padx=2)

        elif is_finished:
            ttk.Button(footer, text="↩ Reopen", command=lambda t=task: self._toggle_done(t)).pack(side="left", padx=2)
            ttk.Button(footer, text="📦 Archive", command=lambda t=task: self._archive_task(t)).pack(side="left", padx=2)

        elif is_archive:
            ttk.Button(footer, text="↩ Restore", command=lambda t=task: self._restore_task(t)).pack(side="left", padx=2)
            ttk.Button(footer, text="🗑 Delete", command=lambda t=task: self._delete_task(t, from_archive=True)).pack(side="left", padx=2)

        lbl = ttk.Label(footer, text=f"⏱ {format_duration(task.remaining_seconds)}", foreground=APP_COLORS["text_secondary"])
        lbl.pack(side="right")
        self.timer_labels[task.id] = lbl
        if task.remaining_seconds > 0: self._start_timer(task)

    # ---------- Task Management ----------
    def _add_task_dialog(self):
        self._task_dialog()

    def _edit_task_dialog(self, task: Task):
        self._task_dialog(task)

    def _task_dialog(self, task: Optional[Task] = None):
        dialog = tk.Toplevel(self.root)
        dialog.title("Edit Task" if task else "Add Task")
        dialog.geometry("400x400")
        dialog.transient(self.root)
        dialog.grab_set()

        title_var = tk.StringVar(value=task.title if task else "")
        desc_text = ScrolledText(dialog, height=6, wrap="word")
        if task: desc_text.insert("1.0", task.description)
        priority_var = tk.StringVar(value=task.priority if task else "medium")

        ttk.Label(dialog, text="Title:").pack(anchor="w", padx=10, pady=(10, 0))
        ttk.Entry(dialog, textvariable=title_var, width=40).pack(padx=10, pady=5, fill="x")

        ttk.Label(dialog, text="Description:").pack(anchor="w", padx=10, pady=(10, 0))
        desc_text.pack(padx=10, pady=5, fill="both", expand=True)

        ttk.Label(dialog, text="Priority:").pack(anchor="w", padx=10, pady=(10, 0))
        ttk.Combobox(dialog, textvariable=priority_var, values=["low", "medium", "high"],
                     state="readonly").pack(padx=10, pady=5)

        def save():
            title, desc, priority = title_var.get().strip(), desc_text.get("1.0", "end-1c").strip(), priority_var.get()
            if not title:
                messagebox.showerror("Error", "Title is required"); return
            if task:
                task.title, task.description, task.priority = title, desc, priority
            else:
                new_task = Task(id=get_next_id(self.tasks + self.archived_tasks),
                                title=title, description=desc, priority=priority)
                self.tasks.append(new_task)
            save_tasks(TASKS_PATH, self.tasks)
            self._render_tasks(); dialog.destroy()

        ttk.Button(dialog, text="Save", command=save).pack(pady=10)

    def _toggle_done(self, task: Task):
        task.status = "done" if task.status != "done" else "pending"
        save_tasks(TASKS_PATH, self.tasks)
        self._render_tasks(); self._render_finished()

    def _archive_task(self, task: Task):
        task.status = "archived"
        self.archived_tasks.append(task)
        self.tasks = [t for t in self.tasks if t.id != task.id]
        save_tasks(TASKS_PATH, self.tasks); save_tasks(ARCHIVE_PATH, self.archived_tasks)
        self._render_tasks(); self._render_archive()

    def _restore_task(self, task: Task):
        task.status = "pending"
        self.tasks.append(task)
        self.archived_tasks = [t for t in self.archived_tasks if t.id != task.id]
        save_tasks(TASKS_PATH, self.tasks); save_tasks(ARCHIVE_PATH, self.archived_tasks)
        self._render_tasks(); self._render_archive()

    def _delete_task(self, task: Task, from_archive=False):
        if messagebox.askyesno("Confirm Delete", f"Delete task: {task.title}?"):
            if from_archive:
                self.archived_tasks = [t for t in self.archived_tasks if t.id != task.id]
                save_tasks(ARCHIVE_PATH, self.archived_tasks); self._render_archive()
            else:
                self.tasks = [t for t in self.tasks if t.id != task.id]
                save_tasks(TASKS_PATH, self.tasks); self._render_tasks(); self._render_finished()

    # ---------- Timer ----------
    def _start_timer(self, task: Task):
        def tick():
            task.remaining_seconds += 1
            lbl = self.timer_labels.get(task.id)
            if lbl: lbl.config(text=f"⏱ {format_duration(task.remaining_seconds)}")
            self.timers[task.id] = self.root.after(1000, tick)
        tick()

# ---------- Run ----------
if __name__ == "__main__":
    root = tk.Tk()
    app = TodoApp(root)
    root.mainloop()
    