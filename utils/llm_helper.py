import groq
from typing import Optional, List, Dict

class GroqClient:
    def __init__(self, api_key: str):
        self.client = groq.Groq(api_key=api_key)

    def generate_sop(self, raw_sop: str, incident_data: Optional[List[Dict]] = None, user_keywords: Optional[str] = None):
        """
        Generates a non-ambiguous, algorithmic agent-readable SOP.
        Strictly enforces If-Then-Else logic and clear next-steps.
        """

        keyword_context = ""
        if user_keywords and user_keywords.strip():
            keyword_context = f"### USER SEARCH CONTEXT:\n{user_keywords}\n"

        def get_val(d, keys):
            for k, v in d.items():
                if any(x in k.lower() for x in keys):
                    return v
            return "N/A"

        incident_context = "No related incidents provided."
        if incident_data:
            incident_context = "\n".join([
                f"- [INCIDENT {i+1}] Category: {get_val(inc, ['cat', 'issue'])}, Diagnostic: {get_val(inc, ['signal', 'diag', 'detect', 'detail'])}, Root Cause: {get_val(inc, ['root', 'cause'])}, Resolution: {get_val(inc, ['resol', 'fix', 'step', 'solut'])}"
                for i, inc in enumerate(incident_data)
            ])

        prompt = f"""
        YOU ARE A PRECISION SYSTEMS ENGINEER. Your task is to convert a raw SOP into a STRICT ALGORITHMIC AGENT SOP.
        
        ### CRITICAL REQUIREMENTS:
        1. NO AMBIGUITY: Every diagnostic must have a clear "If Pass" and "If Fail" next step.
        2. DECISION TREE LOGIC: Use a phase-based algorithm (Phase -> Step -> Algorithm).
        3. INCIDENT ENRICHMENT: Identify gaps in the Base SOP by comparing it to the provided Incident History. Add new root causes as distinct Algorithm phases.
        
        ---
        
        ### INPUT DATA:
        {keyword_context}
        
        ### BASE SOP TEXT:
        {raw_sop}
        
        ### INCIDENT HISTORY (Used for gap discovery):
        {incident_context}
        
        ---
        
        ### OUTPUT STRUCTURE (STRICTLY FOLLOW THIS TEMPLATE):
        
        # [SOP TITLE]
        
        ## 1. SOP Metadata
        Document ID: [Generated UUID]
        Title: [Formal Title]
        Category: [Selected Category]
        Primary Intent: [Strict Goal]
        
        ## 2. Problem Identification & Triggers
        [Description of the problem]
        
        Keywords / User Triggers (Case Insensitive):
        - [Keyword 1]
        - [Keyword 2]
        
        Initial Agent Response Template:
        "Hello {{user.name}}, I understand you're experiencing an issue with ____. Let me run diagnostics to identify the cause."
        
        ## 3. Troubleshooting Flow (Algorithm Based)
        **SYSTEM INSTRUCTION:** Organize troubleshooting into distinct PHASES. Every diagnostic step must be an ALGORITHM block following this EXACT numbering.
        
        ### Phase 1: [Phase Name]
        Objective: [Context-specific goal]
        
        ### Algorithm 1.1 – [Step Name]:
        1. Description: [Description of action]
        2. Query: [What the agent must query - APIs, Shell, or Logs]
        3. Logic: [Strict If-Then-Else logic for interpreting results]
        4. Next Step: [Transition to Algorithm 1.2 OR Remediation X]
        
        ### Algorithm 1.2 – [Step Name]:
        ...
        
        ### 🚨 NEW ROOT CAUSES (Extracted from Incident Gaps)
        [Incorporate discovered incidents here as additional PHASES using the same Phase/Algorithm format as above.]
        
        ## 4. Remediation Actions
        [List each remediation clearly]
        
        Remediation X.X – [Name]
        User Prompt: "[Instructions to user]"
        Tool/Command Executed: [Command if applicable]
        Approval Required: [Yes/No]
        
        ## 5. Escalation Paths
        Escalation Condition: [Condition for failure]
        Action: [Ticket/Notify/Workflow]
        Assignee Group: [Support Team]
        User-Facing Message: "[Final message to user]"
        
        ---
        
        ### DO NOT:
        - Use vague words like "Maybe", "Consult", or "Check if needed".
        - Use paragraph-style instructions.
        - Mention the document itself.
        """

        chat_completion = self.client.chat.completions.create(
            messages=[
                {
                    "role": "system",
                    "content": "You are a specialized Logic Engineer. You convert technical manuals into strict, non-ambiguous If-Then-Else algorithmic decision trees for AI agents.",
                },
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            model="llama-3.3-70b-versatile",
            temperature=0.1, # Lowest temperature for maximum structural logic
        )
        return chat_completion.choices[0].message.content
