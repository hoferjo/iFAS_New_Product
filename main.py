import tkinter as tk
from tkinter import filedialog, scrolledtext, messagebox
import pdfplumber
import json
import csv
import re
from pathlib import Path


class PDFReaderApp:
    def __init__(self, root):
        self.root = root
        self.root.title("PDF Information Extractor")
        self.root.geometry("900x700")
        
        self.pdf_path = None
        
        # Create UI elements
        self.create_widgets()
    
    def create_widgets(self):
        # Top frame for buttons
        button_frame = tk.Frame(self.root)
        button_frame.pack(pady=10)
        
        tk.Button(button_frame, text="Open PDF", command=self.open_pdf, bg="lightblue", padx=10).pack(side=tk.LEFT, padx=5)
        tk.Button(button_frame, text="Extract Text + Metadata", command=self.extract_pdf_data, bg="lightgreen", padx=10).pack(side=tk.LEFT, padx=5)
        tk.Button(button_frame, text="Clear", command=self.clear_output, bg="lightcoral", padx=10).pack(side=tk.LEFT, padx=5)
        
        # Label to show current PDF
        self.pdf_label = tk.Label(self.root, text="No PDF loaded", fg="gray")
        self.pdf_label.pack(pady=5)
        
        # Output text area
        tk.Label(self.root, text="Output:", anchor="w").pack(fill=tk.X, padx=10)
        self.output_text = scrolledtext.ScrolledText(self.root, height=30, width=100)
        self.output_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
    
    def open_pdf(self):
        file_path = filedialog.askopenfilename(
            title="Select a PDF file",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")]
        )
        if file_path:
            self.pdf_path = file_path
            self.pdf_label.config(text=f"Loaded: {file_path}", fg="green")
            self.clear_output()
    
    def save_extracted_data(self, text_content, metadata_content):
        cache_dir = Path("data/cache")
        cache_dir.mkdir(parents=True, exist_ok=True)

        (cache_dir / "pdf_text.txt").write_text(text_content, encoding="utf-8")
        (cache_dir / "pdf_metadata.txt").write_text(metadata_content, encoding="utf-8")

    def save_csv_rows(self, file_name, rows):
        cache_dir = Path("data/cache")
        cache_dir.mkdir(parents=True, exist_ok=True)
        out_path = cache_dir / file_name
        with out_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, delimiter=";")
            for row in rows:
                writer.writerow(row)

    def normalize_row(self, row):
        return [self.clean_table_cell(str(cell)) if cell is not None else "" for cell in row]

    def row_text(self, row):
        return " ".join(cell for cell in row if cell).strip()

    def classify_row(self, row_text):
        lower = row_text.lower()

        if "wärmebehandlung" in lower or "oberflächenbehandlung" in lower:
            return "behandlung"

        partlist_markers = ["pos", "anz", "bezeichnung", "werkstoff", "modell", "norm", "bemerkung"]
        if any(marker in lower for marker in partlist_markers) and re.search(r"\bpos\b|\banz\b", lower):
            return "partlist"
        if re.match(r"^\d+\s+\d+\s+", row_text):
            return "partlist"
        if any(token in lower for token in ["dozerschild", "stahls", "drehlager", "stützrohr", "querrohr", "spickel", "seitenblech", "anlenkplatte", "bodenleiste", "verstärkung", "grundblech", "kegelschmiernippel"]):
            return "partlist"

        header_markers = [
            "das urheberrecht",
            "allgemeintoleranzen",
            "schweisstoleranzen",
            "gezeichnet",
            "kontrolliert",
            "norm",
            "jost ag",
            "speicherort",
            "index änderungen",
            "datum name",
            "kzw",
            "baugrp",
            "modell:",
            "ch-3550",
        ]
        if any(marker in lower for marker in header_markers):
            return "header"

        return None

    def extract_partlist_rows(self, page_text):
        """Extract part list rows by locating the header from bottom and scanning upward.

        Non-position lines are buffered and attached to the next detected position row
        so wrapped content like '(DIN...)' or 'kegeligkurz ...' is preserved.
        """
        main_text = page_text.split("--- TABLES ---", 1)[0]
        lines = main_text.splitlines()

        header_pattern = re.compile(
            r"pos\s+anz\s+bezeichnung\s+werkstoff\s+modell\s+norm\s+bemerkung",
            re.IGNORECASE,
        )
        pos_pattern = re.compile(r".*\b(110|100|90|80|70|60|50|40|30|20|10)\s+(\d+)\s+(.+)$")

        header_index = None
        for idx in range(len(lines) - 1, -1, -1):
            if header_pattern.search(lines[idx]):
                header_index = idx
                break

        if header_index is None:
            return []

        rows_rev = []
        pending_continuation = []
        found_any_pos = False

        for idx in range(header_index - 1, -1, -1):
            raw_line = lines[idx]
            line = raw_line.rstrip()
            if not line.strip():
                continue

            match = pos_pattern.match(line)
            if match:
                found_any_pos = True
                pos = match.group(1)
                anz = match.group(2)
                payload = self.clean_table_cell(match.group(3))

                if pending_continuation:
                    payload = self.clean_table_cell(
                        f"{payload} {' '.join(reversed(pending_continuation))}"
                    )
                    pending_continuation = []

                parsed = self.parse_partlist_payload(pos, anz, payload)
                if parsed:
                    rows_rev.append(parsed)
                continue

            # Buffer non-pos lines and attach them to the next pos row encountered.
            if not found_any_pos:
                pending_continuation.append(self.clean_table_cell(line))
                continue

            lower_line = line.lower().strip()
            is_continuation = (
                lower_line.startswith("(")
                or "kegeligkurz" in lower_line
                or "art.nr" in lower_line
            )
            if is_continuation:
                pending_continuation.append(self.clean_table_cell(line))
                continue

            boundary_markers = [
                "nicht gekennzeichnete",
                "fertigungsschritt",
                "zum schweissen",
            ]
            if any(marker in lower_line for marker in boundary_markers):
                break

            # Ignore short noise lines inside the table area and keep scanning upward.
            continue

        rows = list(reversed(rows_rev))
        seen = set()
        unique_rows = []
        for row in rows:
            if row[0] in seen:
                continue
            seen.add(row[0])
            unique_rows.append(row)

        unique_rows.sort(key=lambda r: int(r[0]), reverse=True)
        if not unique_rows:
            return []

        return [["Pos", "Anz", "Bezeichnung", "Werkstoff", "Modell / Norm", "Bemerkung"]] + unique_rows

    def parse_partlist_payload(self, pos, anz, payload):
        material_start = re.search(r"\b(E\s*\d{3}|S\s*\d{3}|1\.0570|Stahl)\b", payload)
        if material_start:
            bezeichnung = self.clean_table_cell(payload[:material_start.start()])
            material_and_more = self.clean_table_cell(payload[material_start.start():])
        else:
            bezeichnung = self.clean_table_cell(payload)
            material_and_more = ""

        werkstoff, modell_norm, bemerkung = self.split_material_model_bemerkung(material_and_more)
        werkstoff = self.normalize_werkstoff(werkstoff)
        modell_norm = self.normalize_model_norm(modell_norm)
        return [pos, anz, bezeichnung, werkstoff, modell_norm, bemerkung]

    def split_material_model_bemerkung(self, text):
        if not text:
            return "", "", ""

        text = self.clean_table_cell(text)
        text = re.sub(r"\bDIN\s*1629\s*/\s*2448\b", "DIN 1629/2448", text, flags=re.IGNORECASE)

        remark = ""
        remark_match = re.search(r"(\([^()]*\))\s*$", text)
        if remark_match:
            remark = self.clean_table_cell(remark_match.group(1))
            text = self.clean_table_cell(text[:remark_match.start()])

        if remark:
            remark_lower = remark.lower()
            if "kegelig" in remark_lower:
                text = self.clean_table_cell(f"{text} kegelig kurz")
                remark = self.clean_table_cell(remark.replace("kegeligkurz", "").replace("kegelig kurz", ""))
            if "din 1629/2448" in remark_lower:
                text = self.clean_table_cell(f"{text} DIN 1629/2448")
                remark = self.clean_table_cell(remark.replace("DIN16292448", "").replace("DIN 1629/2448", ""))

        if text.lower().startswith("stahl") and " din " in f" {text.lower()} ":
            din_idx = text.lower().find(" din ")
            werkstoff = self.clean_table_cell(text[:din_idx])
            modell_norm = self.clean_table_cell(text[din_idx + 1:])
            return werkstoff, modell_norm, remark

        en_match = re.search(r"\bEN\s*\d", text)
        if en_match:
            werkstoff = self.clean_table_cell(text[:en_match.start()])
            modell_norm = self.clean_table_cell(text[en_match.start():])
            modell_norm = self.trim_model_norm_noise(modell_norm)
            return werkstoff, modell_norm, remark

        part_match = re.search(r"\b\d{6,}\-?\b", text)
        if part_match:
            werkstoff = self.clean_table_cell(text[:part_match.start()])
            modell_norm = self.clean_table_cell(text[part_match.start():])
            modell_norm = self.trim_model_norm_noise(modell_norm)
            return werkstoff, modell_norm, remark

        return self.clean_table_cell(text), "", remark

    def normalize_werkstoff(self, value):
        value = self.clean_table_cell(value)
        if not value:
            return value

        value = re.sub(r"\b1\.\s*0570\b", "1.0570", value)
        value = re.sub(r"\bS\s*355\s*J\s*2\s*G\s*3\s*C\b", "S355J2G3C", value, flags=re.IGNORECASE)
        value = re.sub(r"\bS\s*355\s*J\s*2\s*H\b", "S355J2H", value, flags=re.IGNORECASE)
        value = re.sub(r"\bE\s*355\b", "E355", value, flags=re.IGNORECASE)
        value = re.sub(r"\bDIN\s*1629\s*/\s*2448\b", "DIN 1629/2448", value, flags=re.IGNORECASE)
        value = re.sub(r"\s+", " ", value).strip()
        return value

    def normalize_model_norm(self, value):
        value = self.clean_table_cell(value)
        if not value:
            return value

        value = self.format_part_number(value)
        value = re.sub(r"\s+", " ", value).strip()
        return value

    def format_part_number(self, value):
        def repl(match):
            digits = match.group(1)
            suffix = match.group(2).replace(" ", "") if match.group(2) else ""
            return f"{digits[:3]} {digits[3:7]} {digits[7:]}{suffix}"

        return re.sub(r"\b(\d{9})(\s*-)??\b", repl, value)

    def trim_model_norm_noise(self, value):
        # Keep up to the first part-number token and trailing hyphen, drop stray markers.
        token = re.search(r"(.*?\b\d{6,}(?:\s*-\s*)?)", value)
        if token:
            return self.clean_table_cell(token.group(1))
        return self.clean_table_cell(value)

    def extract_treatment_rows(self, page_text):
        rows = []
        heat_match = re.search(r"Wärmebehandlung\s*:\s*([^\n;]+)", page_text, re.IGNORECASE)
        surface_match = re.search(r"Oberflächenbehandlung\s*:\s*([^\n;]+)", page_text, re.IGNORECASE)

        if heat_match:
            rows.append(["Wärmebehandlung:", self.clean_table_cell(heat_match.group(1))])
        if surface_match:
            rows.append(["Oberflächenbehandlung:", self.clean_table_cell(surface_match.group(1))])

        return rows

    def extract_header_rows(self, page_text):
        rows = []
        patterns = [
            r"Das Urheberrecht.*?zugänglich gemacht werden\.",
            r"Allgemeintoleranzen\s*ISO\s*2768.*?BE",
            r"Schweisstoleranzen\s*EN\s*ISO\s*13920.*?BE",
            r"Datum\s+Name\s+KZW.*?Baugrp.*?Dozerschild\s+geschw",
            r"Gezeichnet\s+\d{2}\.\d{2}\.\d{4}\s+[A-Z]{1,3}",
            r"Kontrolliert",
            r"Norm",
            r"JOST\s+AG.*?Langnau",
            r"Index\s+Änderungen\s+Datum\s+Name\s+Modell:.*?iam",
            r"Speicherort:.*?\.idw\s*DEU",
        ]

        for pattern in patterns:
            match = re.search(pattern, page_text, re.IGNORECASE | re.DOTALL)
            if match:
                rows.append([self.clean_table_cell(match.group(0))])

        return rows

    def format_partlist_row(self, row):
        cleaned = [cell for cell in self.normalize_row(row) if cell]
        if not cleaned:
            return None

        cleaned = [cell for cell in cleaned if cell not in {"Pos", "Anz", "Bezeichnung", "Werkstoff", "Modell", "Norm", "Bemerkung"}]

        if len(cleaned) < 3:
            return None

        if cleaned[0] == "" or cleaned[1] == "":
            return None

        return cleaned

    def clean_table_cell(self, value):
        """Light normalization for OCR-style table cells."""
        text = value.replace("\n", " ").replace("\t", " ").strip()
        text = text.strip('"')
        text = re.sub(r"\s+", " ", text)
        text = re.sub(r"([a-zäöüß])([A-ZÄÖÜ])", r"\1 \2", text)
        text = re.sub(r"([A-Za-zÄÖÜäöüß])EN(?=\d)", r"\1 EN", text)
        text = re.sub(r"([A-Za-zÄÖÜäöüß])(\d)", r"\1 \2", text)
        text = re.sub(r"(\d)([A-Za-zÄÖÜäöüß])", r"\1 \2", text)
        text = re.sub(r",(?=\S)", ", ", text)
        text = re.sub(r"\s*([-+])\s*", r" \1 ", text)
        text = re.sub(r"\s*\(\s*", " (", text)
        text = re.sub(r"\s*\)\s*", ") ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    def build_spaced_page_text(self, page):
        """Reconstruct page text from word positions so spacing is preserved better."""
        try:
            words = page.extract_words(keep_blank_chars=True, use_text_flow=False)
        except TypeError:
            words = page.extract_words()

        if not words:
            return page.extract_text(layout=True, keep_blank_chars=True) or ""

        words = sorted(words, key=lambda w: (w.get("top", 0), w.get("x0", 0)))
        lines = []
        current_line = []
        current_top = None
        line_tolerance = 2.5

        for word in words:
            top = word.get("top", 0)
            if current_top is None or abs(top - current_top) <= line_tolerance:
                current_line.append(word)
                current_top = top if current_top is None else (current_top + top) / 2
            else:
                lines.append(self.render_spaced_line(current_line))
                current_line = [word]
                current_top = top

        if current_line:
            lines.append(self.render_spaced_line(current_line))

        return "\n".join(lines)

    def render_spaced_line(self, words):
        if not words:
            return ""

        words = sorted(words, key=lambda w: w.get("x0", 0))
        first_word = self.clean_table_cell(words[0].get("text", ""))
        if not first_word:
            first_word = ""

        line = first_word
        previous_x1 = words[0].get("x1", words[0].get("x0", 0) + len(first_word))
        char_width = 2.5

        for word in words[1:]:
            text = self.clean_table_cell(word.get("text", ""))
            if not text:
                continue
            gap = word.get("x0", 0) - previous_x1
            spaces = max(1, int(round(gap / char_width)))
            line += " " * spaces + text
            previous_x1 = word.get("x1", word.get("x0", 0) + len(text))

        return line.rstrip()

    def format_table(self, table):
        rows = []
        for row in table:
            cells = [(cell or "").replace("\t", " ") for cell in row]
            rows.append("\t".join(cells))
        return "\n".join(rows)

    def extract_pdf_data(self):
        if not self.pdf_path:
            messagebox.showwarning("Warning", "Please open a PDF file first")
            return
        
        try:
            self.output_text.delete(1.0, tk.END)

            with pdfplumber.open(self.pdf_path) as pdf:
                text_sections = []
                behandlung_rows = []
                partlist_rows = []
                header_rows = []

                for i, page in enumerate(pdf.pages, 1):
                    page_text = self.build_spaced_page_text(page)
                    page_block = [f"--- PAGE {i} ---", page_text]

                    behandlung_rows.extend(self.extract_treatment_rows(page_text))
                    extracted_partlist = self.extract_partlist_rows(page_text)
                    if extracted_partlist:
                        if not partlist_rows:
                            partlist_rows.extend(extracted_partlist)
                        else:
                            partlist_rows.extend(extracted_partlist[1:])
                    header_rows.extend(self.extract_header_rows(page_text))

                    tables = page.extract_tables()
                    if tables:
                        for table_index, table in enumerate(tables, 1):
                            for row in table:
                                normalized_row = self.normalize_row(row)
                                row_text = self.row_text(normalized_row)
                                category = self.classify_row(row_text)
                                if category == "header":
                                    header_rows.append([cell for cell in normalized_row if cell])

                    text_sections.append("\n".join(page_block))

                text_output = "\n".join(text_sections) + "\n"
                metadata = pdf.metadata

                metadata_lines = ["=== METADATA ===", ""]
                if metadata:
                    for key, value in metadata.items():
                        metadata_lines.append(f"{key}: {value}")
                else:
                    metadata_lines.append("No metadata found")

                metadata_lines.extend(["", "=== DOCUMENT INFO ===", f"Total Pages: {len(pdf.pages)}"])
                metadata_output = "\n".join(metadata_lines) + "\n"

                self.save_extracted_data(text_output, metadata_output)

                if behandlung_rows:
                    self.save_csv_rows("behandlung.csv", behandlung_rows)
                if partlist_rows:
                    self.save_csv_rows("partlist.csv", partlist_rows)
                if header_rows:
                    self.save_csv_rows("header.csv", header_rows)

                self.output_text.insert(tk.END, "=== EXTRACTED TEXT ===\n\n")
                self.output_text.insert(tk.END, text_output)
                self.output_text.insert(tk.END, "\n=== METADATA ===\n\n")
                self.output_text.insert(tk.END, metadata_output)

            messagebox.showinfo("Success", "Text and metadata extraction completed")
        except Exception as e:
            messagebox.showerror("Error", f"Error extracting PDF data: {str(e)}")
    
    def clear_output(self):
        self.output_text.delete(1.0, tk.END)


if __name__ == "__main__":
    root = tk.Tk()
    app = PDFReaderApp(root)
    root.mainloop()
