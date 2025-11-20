import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import subprocess
import threading
import os
from typing import Optional

from base_call_graph import calculate_closeness
from get_candidates import get_candidate_functions


APP_TITLE = "Long Method Detector"
JAVACG_JAR = "javacg-0.1-SNAPSHOT-static.jar"


class ModernLongMethodDetectorApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("950x750")
        self.root.minsize(800, 640)

        # --- Styles ---
        self.style = ttk.Style(self.root)
        self.style.theme_use('clam')
        self.style.configure("Blue.Horizontal.TProgressbar",
                             troughcolor="#E6EEF7", background="#1E90FF")
        self.style.configure('Accent.TButton',
                             font=('Helvetica', 12, 'bold'),
                             foreground='white',
                             background='#0078D7')

        # --- Main layout ---
        main_frame = ttk.Frame(self.root, padding="10 10 10 10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # --- Input frame ---
        input_frame = ttk.LabelFrame(main_frame, text="Project Configuration", padding="10")
        input_frame.pack(fill=tk.X, pady=(0, 10))
        input_frame.columnconfigure(1, weight=1)

        ttk.Label(input_frame, text="Project Directory:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.project_path_entry = ttk.Entry(input_frame)
        self.project_path_entry.grid(row=0, column=1, padx=5, pady=5, sticky="ew")
        ttk.Button(input_frame, text="Browse...", command=self.browse_project_path)\
           .grid(row=0, column=2, padx=5, pady=5)

        ttk.Label(input_frame, text="JAR File:").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        self.jar_file_entry = ttk.Entry(input_frame)
        self.jar_file_entry.grid(row=1, column=1, padx=5, pady=5, sticky="ew")
        ttk.Button(input_frame, text="Browse...", command=self.browse_jar_file)\
           .grid(row=1, column=2, padx=5, pady=5)

        # --- Results frame ---
        results_frame = ttk.LabelFrame(main_frame, text="Analysis Results", padding="10")
        results_frame.pack(fill=tk.BOTH, expand=True)

        self.results_text = scrolledtext.ScrolledText(
            results_frame, wrap=tk.WORD, state='disabled', font=("Consolas", 10)
        )
        self.results_text.pack(fill=tk.BOTH, expand=True)

        # --- Summary line ---
        summary_frame = ttk.Frame(main_frame)
        summary_frame.pack(fill=tk.X, pady=(10, 0))
        self.summary_label = ttk.Label(summary_frame, text="", font=("Helvetica", 11, "bold"))
        self.summary_label.pack(side=tk.LEFT)

        # --- Progress bar ---
        progress_frame = ttk.Frame(main_frame)
        progress_frame.pack(fill=tk.X, pady=(6, 10))
        ttk.Label(progress_frame, text="Progress:").pack(side=tk.LEFT, padx=(0, 8))
        self.progress_var = tk.IntVar(value=0)
        self.progressbar = ttk.Progressbar(
            progress_frame, orient="horizontal", mode="determinate",
            maximum=100, variable=self.progress_var,
            style="Blue.Horizontal.TProgressbar"
        )
        self.progressbar.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.status_label = ttk.Label(progress_frame, text="Ready", foreground="blue")
        self.status_label.pack(side=tk.RIGHT)

        # --- Threshold filter ---
        filter_frame = ttk.Frame(main_frame)
        filter_frame.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(filter_frame, text="Threshold:").pack(side=tk.LEFT)
        self.threshold_var = tk.StringVar(value="1.25")
        self.threshold_combo = ttk.Combobox(
            filter_frame,
            textvariable=self.threshold_var,
            values=["0.50", "0.75", "1.00", "1.25", "1.35", "1.45", "MAX"],
            state="readonly",
            width=8
        )
        self.threshold_combo.pack(side=tk.LEFT, padx=(6, 12))
        self.threshold_combo.bind("<<ComboboxSelected>>", lambda e: self.display_results())

        # --- Actions ---
        action_frame = ttk.Frame(main_frame)
        action_frame.pack(fill=tk.X, pady=(8, 0))
        self.start_button = ttk.Button(
            action_frame, text="Start Analysis",
            command=self.start_analysis_thread, style='Accent.TButton'
        )
        self.start_button.pack(side=tk.LEFT, padx=(0, 10))
        self.save_button = ttk.Button(
            action_frame, text="Save Results", command=self.save_results, state='disabled'
        )
        self.save_button.pack(side=tk.LEFT)

        # --- Data holders ---
        self.candidates = []
        self.counters = {}
        self.dataset_size = 0

    # ---------------- UI helpers ----------------
    def log(self, message: str):
        """Append a line to the results panel in a thread-safe way."""
        def _append():
            self.results_text.config(state='normal')
            self.results_text.insert(tk.END, message + "\n")
            self.results_text.see(tk.END)
            self.results_text.config(state='disabled')
        self.root.after(0, _append)

    def set_progress(self, value: int, status: Optional[str] = None):
        """
        Immediately set the progress bar to the specific value (0..100).
        This is robust with frequent updates from a worker thread.
        """
        value = int(max(0, min(100, value)))
        if status is not None:
            self.root.after(0, lambda: self.status_label.config(text=status))
        self.root.after(0, lambda v=value: self.progress_var.set(v))

    # ---------------- File pickers ----------------
    def browse_project_path(self):
        path = filedialog.askdirectory()
        if path:
            self.project_path_entry.delete(0, tk.END)
            self.project_path_entry.insert(0, path)

    def browse_jar_file(self):
        path = filedialog.askopenfilename(filetypes=[("JAR files", "*.jar")])
        if path:
            self.jar_file_entry.delete(0, tk.END)
            self.jar_file_entry.insert(0, path)

    # ---------------- Analysis flow ----------------
    def start_analysis_thread(self):
        """Validate inputs and start analysis in a background thread."""
        project_path = self.project_path_entry.get()
        jar_path = self.jar_file_entry.get()

        self.set_progress(0, "Ready")

        if not project_path or not os.path.isdir(project_path):
            messagebox.showerror("Error", "Please select a valid project directory.")
            return
        if not jar_path or not os.path.isfile(jar_path):
            messagebox.showerror("Error", "Please select a valid JAR file.")
            return

        # Clear UI
        def _clear_ui():
            self.results_text.config(state='normal')
            self.results_text.delete('1.0', tk.END)
            self.results_text.config(state='disabled')
            self.summary_label.config(text="")
        self.root.after(0, _clear_ui)

        self.start_button.config(state='disabled', text="Analyzing...")
        self.save_button.config(state='disabled')
        self.status_label.config(text="Analyzing...", foreground="orange")

        t = threading.Thread(target=self.run_analysis, args=(project_path, jar_path), daemon=True)
        t.start()

    def run_analysis(self, project_path: str, jar_path: str):
        """Run: (1) call graph, (2) closeness, (3) candidate extraction."""
        try:
            self.set_progress(3, "Preparing...")

            # 1) Generate call graph
            self.log("💬 Generating call graph...")
            if not os.path.exists(JAVACG_JAR):
                self.log(f"Error: {JAVACG_JAR} not found!")
                raise FileNotFoundError("javacg tool not found.")
            call_file_path = os.path.join(project_path, "call.txt")
            self.set_progress(10, "Running call graph tool...")
            cmd = f"java -jar {JAVACG_JAR} {jar_path}"
            with open(call_file_path, "w", encoding="utf-8", errors="ignore") as f:
                subprocess.run(
                    cmd, shell=True, stdout=f, stderr=subprocess.PIPE,
                    check=True, text=True
                )
            self.log("✅ Call graph generated successfully.")
            self.set_progress(28, "Call graph OK")

            # 2) Closeness centrality
            self.log("📊 Calculating closeness centrality...")
            graph_res = calculate_closeness(call_file_path)
            self.log("✅ Closeness calculation complete.")
            self.set_progress(58, "Closeness OK")

            # 3) Candidate extraction
            self.log("🔍 Extracting long method candidates... (This may take a while)")

            # Progress callback: sets exact percentage immediately
            def progress_cb(pct: int):
                self.set_progress(pct, f"Extracting... {pct}%")

            self.candidates, self.counters, self.dataset_size = get_candidate_functions(
                graph_res, project_path, min_store_threshold=0.50, progress_cb=progress_cb
            )
            self.log("✅ Candidate extraction complete.")
            self.set_progress(100, "Analysis Complete")

            # Summary and table render
            self.log("\n" + "=" * 80)
            self.log(f"✅ Total candidates stored (score > 0.50): {len(self.candidates)}")
            self.log("=" * 80 + "\n")

            self.display_results()
            self.status_label.config(text="Analysis Complete", foreground="green")
            self.save_button.config(state='normal')

        except FileNotFoundError as e:
            messagebox.showerror("Error", str(e))
            self.status_label.config(text="Error", foreground="red")
        except subprocess.CalledProcessError as e:
            err = f"Failed to generate call graph.\n\nError:\n{e.stderr}"
            self.log(err)
            messagebox.showerror("Execution Error", err)
            self.status_label.config(text="Error", foreground="red")
        except Exception as e:
            self.log(f"An unexpected error occurred:\n{str(e)}")
            messagebox.showerror("Error", f"An unexpected error occurred:\n{str(e)}")
            self.status_label.config(text="Error", foreground="red")
        finally:
            self.start_button.config(state='normal', text="Start Analysis")

    # ---------------- Rendering ----------------
    def display_results(self):
        """Render threshold-filtered results and update dataset summary."""
        thr_map = {
            "0.50": 0.50, "0.75": 0.75, "1.00": 1.00,
            "1.25": 1.25, "1.35": 1.35, "1.45": 1.45,
        }
        tag = self.threshold_var.get()

        if tag == "MAX":
            def passes(f): return abs(f.get('score', 0.0) - 1.5) < 1e-9
        else:
            thr = thr_map.get(tag, 1.25)
            def passes(f): return f.get('score', 0.0) > thr

        filtered = [f for f in self.candidates if passes(f)]
        filtered.sort(key=lambda x: (x.get("score", 0.0), x.get("num_loc", 0), x.get("DE", 0.0)))

        # Update dataset match line
        tag_key_map = {
            "0.50": "0_50", "0.75": "0_75", "1.00": "1",
            "1.25": "1_25", "1.35": "1_35", "1.45": "1_45",
            "MAX": "max"
        }
        sel_key = tag_key_map.get(tag, "1_25")
        same_val = self.counters.get(f"same_{sel_key}", 0)
        base = self.dataset_size
        pct = (same_val / base * 100.0) if base else 0.0
        self.summary_label.config(text=f"📊 Dataset Matches ({tag}): {pct:.2f}% ({same_val} of {base})",
                                  foreground="#005A9E")

        # Render text table
        self.results_text.config(state='normal')
        self.results_text.delete('1.0', tk.END)

        count_text = f"Total Long Methods: {len(filtered)}"
        border = "#" * (len(count_text) + 8)
        self.results_text.insert(tk.END, f"{border}\n#   {count_text}   #\n{border}\n\n")

        header = f"{'#':<4}{'Class':<35}{'Method (simple)':<35}{'LOC':<7}{'DE':<10}{'Score':<10}"
        self.results_text.insert(tk.END, header + "\n")
        self.results_text.insert(tk.END, "-" * len(header) + "\n")

        for idx, func in enumerate(filtered, start=1):
            class_name = func.get('class', '')
            method_simple = func.get('method', '')
            loc = func.get('num_loc', 0)
            de = func.get('DE', 0.0)
            score = func.get('score', 0.0)

            c_disp = (class_name[:32] + '...') if len(class_name) > 35 else class_name
            m_disp = (method_simple[:32] + '...') if len(method_simple) > 35 else method_simple

            line = f"{idx:<4}{c_disp:<35}{m_disp:<35}{loc:<7}{de:0.4f}{' ':<6}{score:0.4f}"
            self.results_text.insert(tk.END, line + "\n")

        self.results_text.config(state='disabled')

    # ---------------- Save (TXT or CSV) ----------------
    def save_results(self):
        """
        Ask the user which format to export (CSV or TXT),
        then open a save dialog for the selected type and write accordingly.
        CSV does NOT include the banner/header block.
        """
        project_name = os.path.basename(self.project_path_entry.get().rstrip("/\\")) or "project"

        # Ask user: CSV or TXT?
        save_as_csv = messagebox.askyesno(
            "Export format",
            "Save as CSV?\n\nYes = CSV\nNo = TXT"
        )

        # Prepare filtered data according to current threshold
        thr_map = {"0.50": 0.50, "0.75": 0.75, "1.00": 1.00, "1.25": 1.25, "1.35": 1.35, "1.45": 1.45}
        tag = self.threshold_var.get()
        if tag == "MAX":
            def passes(f): return abs(f.get('score', 0.0) - 1.5) < 1e-9
        else:
            thr = thr_map.get(tag, 1.25)
            def passes(f): return f.get('score', 0.0) > thr

        filtered = [f for f in self.candidates if passes(f)]
        filtered.sort(key=lambda x: (x.get("score", 0.0), x.get("num_loc", 0), x.get("DE", 0.0)))

        if save_as_csv:
            # CSV save dialog
            output_file_path = filedialog.asksaveasfilename(
                defaultextension=".csv",
                initialfile=f"long_methods_{project_name}.csv",
                filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
            )
            if not output_file_path:
                return

            try:
                import csv
                with open(output_file_path, "w", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    w.writerow(["Class", "Method", "LOC", "DE", "Score"])
                    for func in filtered:
                        w.writerow([
                            func.get('class', ''),
                            func.get('method', ''),
                            func.get('num_loc', 0),
                            f"{func.get('DE', 0.0):.4f}",
                            f"{func.get('score', 0.0):.4f}",
                        ])
                messagebox.showinfo("Success", f"Results saved to {output_file_path}")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to save results: {e}")
        else:
            # TXT save dialog
            output_file_path = filedialog.asksaveasfilename(
                defaultextension=".txt",
                initialfile=f"long_methods_{project_name}.txt",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
            )
            if not output_file_path:
                return

            try:
                with open(output_file_path, "w", encoding="utf-8") as f:
                    f.write(self.results_text.get("1.0", tk.END))
                messagebox.showinfo("Success", f"Results saved to {output_file_path}")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to save results: {e}")


if __name__ == "__main__":
    root = tk.Tk()
    app = ModernLongMethodDetectorApp(root)
    root.mainloop()
