import tkinter as tk
from tkinter import filedialog, scrolledtext, messagebox
import pdfplumber
import json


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
        tk.Button(button_frame, text="Extract Text", command=self.extract_text, bg="lightgreen", padx=10).pack(side=tk.LEFT, padx=5)
        tk.Button(button_frame, text="Extract Metadata", command=self.extract_metadata, bg="lightyellow", padx=10).pack(side=tk.LEFT, padx=5)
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
    
    def extract_text(self):
        if not self.pdf_path:
            messagebox.showwarning("Warning", "Please open a PDF file first")
            return
        
        try:
            self.output_text.delete(1.0, tk.END)
            self.output_text.insert(tk.END, "Extracting text...\n\n")
            
            with pdfplumber.open(self.pdf_path) as pdf:
                for i, page in enumerate(pdf.pages, 1):
                    text = page.extract_text()
                    self.output_text.insert(tk.END, f"--- PAGE {i} ---\n{text}\n\n")
            
            messagebox.showinfo("Success", "Text extraction completed")
        except Exception as e:
            messagebox.showerror("Error", f"Error extracting text: {str(e)}")
    
    def extract_metadata(self):
        if not self.pdf_path:
            messagebox.showwarning("Warning", "Please open a PDF file first")
            return
        
        try:
            self.output_text.delete(1.0, tk.END)
            
            with pdfplumber.open(self.pdf_path) as pdf:
                metadata = pdf.metadata
                
                self.output_text.insert(tk.END, "=== METADATA ===\n\n")
                if metadata:
                    for key, value in metadata.items():
                        self.output_text.insert(tk.END, f"{key}: {value}\n")
                else:
                    self.output_text.insert(tk.END, "No metadata found\n")
                
                self.output_text.insert(tk.END, f"\n\n=== DOCUMENT INFO ===\n")
                self.output_text.insert(tk.END, f"Total Pages: {len(pdf.pages)}\n")
            
            messagebox.showinfo("Success", "Metadata extraction completed")
        except Exception as e:
            messagebox.showerror("Error", f"Error extracting metadata: {str(e)}")
    
    def clear_output(self):
        self.output_text.delete(1.0, tk.END)


if __name__ == "__main__":
    root = tk.Tk()
    app = PDFReaderApp(root)
    root.mainloop()
