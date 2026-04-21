import PyPDF2
import docx
import pandas as pd
from typing import List, Dict, Optional
import io
import re
from fpdf import FPDF
from collections import Counter

class DataProcessor:
    @staticmethod
    def extract_text(file) -> str:
        """
        Extracts text from various file formats.
        """
        file_extension = file.name.split('.')[-1].lower()
        
        if file_extension == 'pdf':
            reader = PyPDF2.PdfReader(file)
            text = ""
            for page in reader.pages:
                text += page.extract_text()
            return text
        elif file_extension == 'docx':
            doc = docx.Document(file)
            text = ""
            for para in doc.paragraphs:
                text += para.text + "\n"
            return text
        elif file_extension == 'txt':
            return file.getvalue().decode('utf-8')
        else:
            raise ValueError(f"Unsupported file format: {file_extension}")

    @staticmethod
    def find_similar_incidents(raw_sop: str, incident_df: pd.DataFrame, user_keywords: str = "") -> List[Dict]:
        if incident_df is None or incident_df.empty:
            return []
        
        # Split by comma OR space if no commas present to be more intuitive
        if ',' in user_keywords:
            u_keywords_list = [kw.strip().lower() for kw in user_keywords.split(',') if kw.strip()]
        else:
            u_keywords_list = [kw.strip().lower() for kw in user_keywords.split() if kw.strip()]
            
        sop_words = set()
        if raw_sop:
            # Match 3+ chars to catch DNS, AD, SSL, etc.
            sop_words = set(re.findall(r'\b\w{3,}\b', raw_sop.lower()))
        
        if not u_keywords_list and not sop_words:
            return []

        # Broaden column search to catch Signals, Steps, and Categories
        look_for = ['desc', 'summar', 'detail', 'issue', 'content', 'root', 'signal', 'diag', 'detect', 'resol', 'fix', 'step', 'cat', 'problem', 'component', 'service']
        search_cols = [col for col in incident_df.columns if any(k in col.lower() for k in look_for)]
        
        # Fallback: scan all string columns if no specific technical columns found
        if not search_cols:
            search_cols = incident_df.select_dtypes(include=['object']).columns.tolist()
        
        def calculate_matches(row):
            combined_text = " ".join([str(row[col]).lower() for col in search_cols if pd.notna(row[col])])
            
            if u_keywords_list:
                matches = set()
                for kw in u_keywords_list:
                    if kw in combined_text:
                        matches.add(kw)
                return matches
            
            # Fallback to SOP keywords
            incident_words = set(re.findall(r'\b\w{3,}\b', combined_text))
            return sop_words.intersection(incident_words)
            
        df_copy = incident_df.copy()
        df_copy['matches'] = df_copy.apply(calculate_matches, axis=1)
        df_copy['score'] = df_copy['matches'].apply(len)
        
        all_matches = df_copy[df_copy['score'] > 0].sort_values(by='score', ascending=False)
        return all_matches.to_dict('records')

    @staticmethod
    def generate_pdf(content: str) -> bytes:
        """
        Converts the generated SOP Markdown content into a simple PDF.
        """
        pdf = FPDF()
        pdf.add_page()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.set_font("Helvetica", size=11)
        
        # Calculate safe width
        safe_width = pdf.w - 2 * pdf.l_margin - 10
        
        # Minimal cleaning
        clean_content = content.replace('**', '').replace('###', '').replace('##', '').replace('#', '')
        
        for line in clean_content.split('\n'):
            if line.strip():
                # Force latin-1 for safety
                safe_line = line.encode('latin-1', 'replace').decode('latin-1')
                pdf.multi_cell(safe_width, 8, txt=safe_line)
            else:
                pdf.ln(4)
            
        return pdf.output(dest='S')

    @staticmethod
    def analyze_keywords(text: str, top_n: int = 15) -> Dict[str, int]:
        """
        Broad technical keyword extraction.
        """
        stopwords = {'the', 'and', 'with', 'this', 'that', 'from', 'user', 'issue', 'error', 'problem', 'please', 'their', 'there'}
        words = re.findall(r'\b[a-zA-Z]{4,}\b', text.lower())
        meaningful_words = [w for w in words if w not in stopwords]
        
        counts = Counter(meaningful_words)
        return dict(counts.most_common(top_n))
