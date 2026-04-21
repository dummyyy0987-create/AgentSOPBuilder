import os
import re
import io
import json
import sqlite3
import pandas as pd
import numpy as np
from typing import List, Optional, Dict, Any
from fastapi import FastAPI, Depends, Form, HTTPException, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import shutil

# Optional semantic search embedding
try:
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer('all-MiniLM-L6-v2')
except Exception as e:
    model = None

from utils.data_processor import DataProcessor
from utils.llm_helper import GroqClient
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_SOP_DIR = "base_sop"
AGENT_SOP_DIR = "Agent_SOP"
INCIDENT_DUMP_FILE = "Incident_Dump.csv"
TEMPLATE_FILE = "Agent SOP Template"

# Ensure directories exist
os.makedirs(BASE_SOP_DIR, exist_ok=True)
os.makedirs(AGENT_SOP_DIR, exist_ok=True)

def cosine_sim(a, b):
    try:
        if np.linalg.norm(a) == 0 or np.linalg.norm(b) == 0:
            return 0.0
        return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))
    except:
        return 0.0

def extract_text_from_file(filepath: str) -> str:
    ext = os.path.splitext(filepath)[1].lower()
    try:
        if ext == '.pdf':
            import PyPDF2
            with open(filepath, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                return "\n".join([page.extract_text() for page in reader.pages if page.extract_text()])
        elif ext == '.docx':
            import docx
            doc = docx.Document(filepath)
            return "\n".join([para.text for para in doc.paragraphs])
        else:
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                return f.read()
    except Exception as e:
        print(f"Error reading {filepath}: {e}")
        return ""

def search_folder_for_sop(folder_path: str, query: str, threshold: float = 0.3):
    best_match = None
    best_score = threshold
    
    if not os.path.exists(folder_path):
        return None

    query_emb = model.encode([query])[0] if model else None

    for filename in os.listdir(folder_path):
        filepath = os.path.join(folder_path, filename)
        if not os.path.isfile(filepath):
            continue
            
        content = extract_text_from_file(filepath)
        if not content.strip():
            continue

        # Split content into chunks if it looks like a collection of SOPs
        # Common pattern: "1. Title", "2. Title" or "---" or "SOP:"
        chunks = []
        if ".txt" in filename.lower() or ".md" in filename.lower():
            # Try splitting by common section markers
            # Pattern for "1. ", "2. " at start of line
            section_pattern = r'\n(?=\d+\.\s+[A-Z])' 
            parts = re.split(section_pattern, "\n" + content)
            chunks = [p.strip() for p in parts if p.strip()]
        
        if not chunks:
            chunks = [content]

        for i, chunk in enumerate(chunks):
            score = 0
            if query_emb is not None:
                # Chunk embedding
                chunk_emb = model.encode([chunk[:2000]])[0] 
                
                # If it's a multi-chunk file, use the filename + chunk preview for name_emb
                preview = chunk.split('\n')[0][:100]
                name_emb = model.encode([f"{filename} {preview}"])[0]
                
                score_name = cosine_sim(query_emb, name_emb)
                score_chunk = cosine_sim(query_emb, chunk_emb)
                score = max(score_name, score_chunk)
            else:
                score = 1.0 if query.lower() in filename.lower() or query.lower() in chunk.lower() else 0.0

            if score > best_score:
                best_score = score
                best_match = {
                    "filename": filename,
                    "content": chunk, # Now returning just the relevant chunk!
                    "is_partial": len(chunks) > 1,
                    "score": float(score)
                }
            
    return best_match

def search_incidents_semantically(query: str, incident_df: pd.DataFrame, threshold=0.25):
    if incident_df.empty:
        return []
    
    # Priority columns for issue description
    look_for = ['desc', 'resol', 'cause', 'short description']
    search_cols = [col for col in incident_df.columns if any(k in col.lower() for k in look_for)]
    if not search_cols:
        search_cols = incident_df.select_dtypes(include=['object']).columns.tolist()
        
    matches = []
    
    if model is not None:
        query_emb = model.encode([query])[0]
        for idx, row in incident_df.iterrows():
            combined_text = " ".join([str(row[col]) for col in search_cols if pd.notna(row[col])])
            if not combined_text.strip(): continue
            
            row_emb = model.encode([combined_text])[0]
            score = cosine_sim(query_emb, row_emb)
            
            if score > threshold:
                r_dict = {str(k): str(v) for k, v in row.to_dict().items()}
                r_dict['semantic_score'] = float(score)
                matches.append(r_dict)
    else:
        kw = query.lower().split()
        for idx, row in incident_df.iterrows():
            combined_text = " ".join([str(row[col]) for col in search_cols if pd.notna(row[col])]).lower()
            if any(k in combined_text for k in kw):
                r_dict = {str(k): str(v) for k, v in row.to_dict().items()}
                r_dict['semantic_score'] = 1.0
                matches.append(r_dict)

    matches.sort(key=lambda x: x.get('semantic_score', 0), reverse=True)
    return matches

class AnalyzeRequest(BaseModel):
    query: str

@app.post("/api/analyze")
async def analyze_query(req: AnalyzeRequest):
    try:
        query = req.query
        
        # 1. Look for Agent SOP
        agent_sop = search_folder_for_sop(AGENT_SOP_DIR, query)
        
        # 2. Look for Base SOP
        base_sop = search_folder_for_sop(BASE_SOP_DIR, query)
        
        # 3. Look for Incidents
        incidents = []
        if os.path.exists(INCIDENT_DUMP_FILE):
            df = pd.read_csv(INCIDENT_DUMP_FILE)
            incidents = search_incidents_semantically(query, df)
            
        return {
            "status": "success",
            "agent_sop": agent_sop,
            "base_sop": base_sop,
            "incidents": incidents
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

class GenerateRequest(BaseModel):
    query: str
    selected_incidents: List[Dict[str, Any]]
    agent_sop_content: Optional[str] = None
    base_sop_content: Optional[str] = None

@app.post("/api/generate")
async def generate_sop(req: GenerateRequest):
    try:
        api_key = os.getenv("GROQ_API_KEY", "")
        if not api_key:
            raise HTTPException(status_code=400, detail="GROQ_API_KEY is not set.")
        
        llm = GroqClient(api_key)
        
        # Determine context
        context_base = ""
        context_type = ""
        
        if req.agent_sop_content:
            context_base = req.agent_sop_content
            context_type = "Updating existing Agent SOP based on new incidents."
        elif req.base_sop_content:
            context_base = req.base_sop_content
            context_type = "Creating Agent SOP from Base SOP and incidents."
        else:
            if os.path.exists(TEMPLATE_FILE):
                context_base = extract_text_from_file(TEMPLATE_FILE)
                context_type = "Creating Agent SOP from template and incidents."
            else:
                context_base = "No base SOP or template provided. Generate a standard algorithmic SOP."
                context_type = "Creating new Agent SOP."

        # Since we want editable fields, ask the LLM to output a JSON structure, or just standard Markdown 
        # which our frontend will parse into sections.
        # User specified "every case the middle section will have edit option". 
        # Maybe the easiest is to have the LLM output specific sections in JSON, mapping to textareas in UI!
        # Let's prompt it to return a structured JSON.
        
        prompt = f"""
        You are an expert IT Support Engineer defining an Agent Readable SOP.
        Task: {context_type}
        User Query: {req.query}
        
        Base Context:
        {context_base}
        
        Incidents provided (JSON):
        {json.dumps(req.selected_incidents, indent=2)}
        
        Please output a structured JSON representing the final Agent SOP exactly matching the Agent SOP Template. It MUST match this exact schema:
        {{
            "title": "SOP Title",
            "metadata": "1. SOP Metadata:\\nDocument ID: ...\\nTitle: ...\\nCategory: ...\\nPrimary Intent: ...",
            "problem_identification": "2. Problem Identification & Triggers:\\n[Description]\\n\\nKeywords:\\n- ...\\n\\nInitial Agent Response Template:\\n...",
            "troubleshooting_flow": "3. Troubleshooting Flow (Algorithm Based):\\n\\nPhase 1: ...\\nObjective: ...\\nAlgorithm 1.1:\\n1. ...\\n2. ...\\n3. ...\\n4. ...",
            "remediation_actions": "4. Remediation Actions:\\nRemediation X.X - [Name]\\nUser Prompt: ...\\nTool/Command Executed: ...\\nApproval Required: ...",
            "escalation_paths": "5. Escalation Paths:\\nEscalation Condition: ...\\nAction: ...\\nAssignee Group: ...\\nUser-Facing Message: ..."
        }}
        Do NOT wrap in Markdown codeblocks. ONLY output raw JSON.
        Ensure string formatting is clean and algorithm steps are nicely numbered exactly like the provided Base Context.
        """
        
        from groq import Groq
        client = Groq(api_key=api_key)
        chat_completion = client.chat.completions.create(
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            model="llama-3.3-70b-versatile",
            temperature=0.3,
            response_format={"type": "json_object"}
        )
        
        resp_text = chat_completion.choices[0].message.content.strip()
        
        # Safe extraction of JSON if there's any surrounding text
        import re
        json_match = re.search(r'(\{.*\})', resp_text, re.DOTALL)
        if json_match:
            resp_text = json_match.group(1)
            
        return json.loads(resp_text)
            
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

class SaveSopRequest(BaseModel):
    filename: str
    content: str
    
@app.post("/api/save-sop")
async def save_sop(req: SaveSopRequest):
    try:
        # Save as text format in Agent_SOP directory
        safe_filename = "".join([c for c in req.filename if c.isalpha() or c.isdigit() or c in (' ', '-', '_')]).rstrip()
        safe_filename = safe_filename.replace(" ", "_")
        if not safe_filename.endswith(".md"):
            safe_filename += ".md"
            
        filepath = os.path.join(AGENT_SOP_DIR, safe_filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(req.content)
            
        return {"status": "success", "filepath": filepath}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/upload-sop")
async def upload_sop(file: UploadFile = File(...), type: str = Form(...)):
    try:
        target_dir = BASE_SOP_DIR if type == "base" else AGENT_SOP_DIR
        os.makedirs(target_dir, exist_ok=True)
        
        file_path = os.path.join(target_dir, file.filename)
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        content = extract_text_from_file(file_path)
        
        return {
            "status": "success", 
            "filename": file.filename, 
            "content": content,
            "type": type
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))
