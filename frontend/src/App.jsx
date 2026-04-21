import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { Search, Loader, FileText, Check, Save, Download, RefreshCw, Zap, Upload } from 'lucide-react';
import './App.css';

const API_BASE = 'http://localhost:8000/api';

function App() {
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [analysisResult, setAnalysisResult] = useState(null);
  
  // Right panel - selected incidents
  const [selectedIncidentIds, setSelectedIncidentIds] = useState([]);
  const [expandedIncidentId, setExpandedIncidentId] = useState(null);
  
  // Middle panel - editable SOP fields
  const [sopForm, setSopForm] = useState(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  const toggleExpand = (e, id) => {
    e.stopPropagation();
    setExpandedIncidentId(expandedIncidentId === id ? null : id);
  };

  const handleFileUpload = async (event, type) => {
    const file = event.target.files[0];
    if (!file) return;

    const formData = new FormData();
    formData.append('file', file);
    formData.append('type', type);

    setLoading(true);
    try {
      const response = await axios.post(`${API_BASE}/upload-sop`, formData, {
        headers: {
          'Content-Type': 'multipart/form-data'
        }
      });
      
      // Update analysis result with the newly uploaded SOP
      setAnalysisResult(prev => ({
        ...prev,
        [type === 'base' ? 'base_sop' : 'agent_sop']: {
          filename: response.data.filename,
          content: response.data.content
        }
      }));
      alert(`${type === 'base' ? 'Base' : 'Agent'} SOP uploaded and selected!`);
    } catch (err) {
      alert("Upload Failed: " + (err.response?.data?.detail || err.message));
    } finally {
      setLoading(false);
    }
  };

  const handleAnalyze = async (e) => {
    if (e) e.preventDefault();
    if (!query) return;
    
    setLoading(true);
    try {
      const response = await axios.post(`${API_BASE}/analyze`, { query });
      setAnalysisResult(response.data);
      // Auto-select all incidents initially
      if (response.data.incidents) {
        setSelectedIncidentIds(response.data.incidents.map(inc => inc.Number || inc.ID || inc.Incident_ID || JSON.stringify(inc)));
      }
      setSopForm(null); // Reset middle panel
    } catch (err) {
      alert("Analysis Failed: " + (err.response?.data?.detail || err.message));
    } finally {
      setLoading(false);
    }
  };

  const toggleIncident = (id) => {
    if (selectedIncidentIds.includes(id)) {
      setSelectedIncidentIds(selectedIncidentIds.filter(i => i !== id));
    } else {
      setSelectedIncidentIds([...selectedIncidentIds, id]);
    }
  };

  const handleGenerateSop = async () => {
    if (!analysisResult) return;
    
    setIsGenerating(true);
    try {
      const selectedIncidentsData = analysisResult.incidents.filter(inc => {
        const id = inc.Number || inc.ID || inc.Incident_ID || JSON.stringify(inc);
        return selectedIncidentIds.includes(id);
      });

      const payload = {
        query,
        selected_incidents: selectedIncidentsData,
        agent_sop_content: analysisResult.agent_sop?.content,
        base_sop_content: analysisResult.base_sop?.content
      };

      const response = await axios.post(`${API_BASE}/generate`, payload);
      setSopForm(response.data);
    } catch (err) {
      alert("Generation Failed: " + (err.response?.data?.detail || err.message));
    } finally {
      setIsGenerating(false);
    }
  };

  const handleFieldChange = (field, value) => {
    setSopForm(prev => ({ ...prev, [field]: value }));
  };

  const getMarkdownContent = () => {
    if (!sopForm) return "";
    return `# ${sopForm.title || 'Agent SOP'}

${sopForm.metadata || ''}

${sopForm.problem_identification || ''}

${sopForm.troubleshooting_flow || ''}

${sopForm.remediation_actions || ''}

${sopForm.escalation_paths || ''}
`;
  };

  const handleDownload = () => {
    const md = getMarkdownContent();
    const blob = new Blob([md], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${sopForm.title ? sopForm.title.replace(/\s+/g, '_') : 'Agent_SOP'}.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handleSave = async () => {
    if (!sopForm) return;
    setIsSaving(true);
    try {
      const md = getMarkdownContent();
      const filename = sopForm.title || "Agent_SOP";
      await axios.post(`${API_BASE}/save-sop`, { filename, content: md });
      alert("SOP Saved to Agent_SOP folder successfully!");
    } catch (err) {
      alert("Save Failed: " + (err.response?.data?.detail || err.message));
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="app-container">
      <header className="main-header">
        <h1>Agent SOP Builder</h1>
      </header>

      <div className="three-column-layout">
        
        {/* Left Section: Analysis & File Status */}
        <div className="column panel-left">
          <div className="panel-header">
            <h3><Search size={18}/> Discover & Plan</h3>
          </div>
          
          <div className="panel-body">
            <form onSubmit={handleAnalyze} className="search-form">
              <label>Issue Description / Keyword</label>
              <textarea 
                value={query} 
                onChange={e => setQuery(e.target.value)} 
                placeholder="e.g. 'VPN Authentication failed' or 'Token expiry'"
                rows={3}
              />
              <div className="hint" style={{textAlign: 'left', marginBottom: '8px'}}>Describe the problem to find related SOPs and incidents automatically.</div>
              <button disabled={loading || !query} className="btn-primary" type="submit">
                {loading ? <Loader className="spin" size={16}/> : 'Analyze Data Context'}
              </button>
            </form>

            {analysisResult && (
              <div className="status-results">
                <div className={`status-card ${analysisResult.agent_sop ? 'found' : 'not-found'}`}>
                  <h4>Agent Readable SOP</h4>
                  {analysisResult.agent_sop ? (
                    <>
                      <p className="success-text" title="An algorithmic SOP already exists. We can update it with new gaps."><Check size={14}/> {analysisResult.agent_sop.filename}</p>
                      <div className="upload-btn-wrapper">
                        <button className="btn-upload"><Upload size={12}/> Override</button>
                        <input type="file" onChange={(e) => handleFileUpload(e, 'agent')} accept=".md,.txt,.pdf,.docx" />
                      </div>
                    </>
                  ) : (
                    <>
                      <p className="error-text" title="No existing Agent SOP found. We'll mint a new one.">None Detected</p>
                      <div className="upload-btn-wrapper">
                        <button className="btn-upload"><Upload size={12}/> Upload Agent SOP</button>
                        <input type="file" onChange={(e) => handleFileUpload(e, 'agent')} accept=".md,.txt,.pdf,.docx" />
                      </div>
                    </>
                  )}
                </div>

                <div className={`status-card ${analysisResult.base_sop ? 'found' : 'not-found'}`}>
                  <h4>Base Documentation</h4>
                  {analysisResult.base_sop ? (
                    <>
                      <p className="success-text" title="Found manual documentation. We'll use this as the foundation.">
                        <Check size={14}/> Relevant document found: {analysisResult.base_sop.filename}
                      </p>
                      
                      <div className="upload-btn-wrapper">
                        <button className="btn-upload"><Upload size={12}/> Override</button>
                        <input type="file" onChange={(e) => handleFileUpload(e, 'base')} accept=".md,.txt,.pdf,.docx" />
                      </div>
                    </>
                  ) : (
                    <>
                      <p className="error-text" title="No manual SOP found. We'll use the Base Template.">None Detected</p>
                      <div className="upload-btn-wrapper">
                        <button className="btn-upload"><Upload size={12}/> Upload Base SOP</button>
                        <input type="file" onChange={(e) => handleFileUpload(e, 'base')} accept=".md,.txt,.pdf,.docx" />
                      </div>
                    </>
                  )}
                </div>

                <div className="generate-action">
                  <button onClick={handleGenerateSop} disabled={isGenerating || selectedIncidentIds.length === 0} className="btn-action pulse">
                    {isGenerating ? (
                      <><Loader className="spin" size={16}/> Writing SOP...</>
                    ) : (
                      <><Zap size={16}/> {analysisResult.agent_sop ? 'Update Agent SOP' : 'Generate Agent SOP'}</>
                    )}
                  </button>
                  {selectedIncidentIds.length === 0 ? (
                    <p className="hint" style={{color: 'var(--danger)'}}>Please select at least 1 incident from the right panel.</p>
                  ) : (
                    <p className="hint">The AI will combine the base context with the selected incidents.</p>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Middle Section: Editable SOP Form */}
        <div className="column panel-middle">
          <div className="panel-header">
            <h3><FileText size={18}/> Draft & Polish</h3>
          </div>
          <div className="panel-body">
            {!sopForm ? (
              <div className="empty-state">
                <div style={{opacity: 0.2, marginBottom: '20px'}}><FileText size={64}/></div>
                <p>Your Agent SOP will appear here.</p>
                <div className="sub-text">1. Search for an issue in the Left Panel.<br/>2. Select relevant incidents in the Right Panel.<br/>3. Click <strong>Generate Agent SOP</strong>.</div>
              </div>
            ) : (
              <div className="form-fields">
                <div className="field-group">
                  <label>Title</label>
                  <input value={sopForm.title || ''} onChange={e => handleFieldChange('title', e.target.value)} />
                </div>
                <div className="field-group">
                  <label>1. SOP Metadata</label>
                  <textarea value={sopForm.metadata || ''} onChange={e => handleFieldChange('metadata', e.target.value)} rows={4} className="large-text" />
                </div>
                <div className="field-group">
                  <label>2. Problem Identification & Triggers</label>
                  <textarea value={sopForm.problem_identification || ''} onChange={e => handleFieldChange('problem_identification', e.target.value)} rows={6} className="large-text" />
                </div>
                <div className="field-group">
                  <label>3. Troubleshooting Flow (Algorithm Based)</label>
                  <textarea value={sopForm.troubleshooting_flow || ''} onChange={e => handleFieldChange('troubleshooting_flow', e.target.value)} rows={12} className="large-text" />
                </div>
                <div className="field-group">
                  <label>4. Remediation Actions</label>
                  <textarea value={sopForm.remediation_actions || ''} onChange={e => handleFieldChange('remediation_actions', e.target.value)} rows={5} className="large-text" />
                </div>
                <div className="field-group">
                  <label>5. Escalation Paths</label>
                  <textarea value={sopForm.escalation_paths || ''} onChange={e => handleFieldChange('escalation_paths', e.target.value)} rows={4} className="large-text" />
                </div>

                <div className="form-actions">
                  <button onClick={handleSave} disabled={isSaving} className="btn-success">
                    {isSaving ? <Loader className="spin" size={16}/> : <Save size={16}/>} Save SOP
                  </button>
                  <button onClick={handleDownload} className="btn-secondary">
                    <Download size={16}/> Download (.md)
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right Section: Incident Selection */}
        <div className="column panel-right">
          <div className="panel-header">
            <h3><RefreshCw size={18}/> Relevant Incidents</h3>
          </div>
          <div className="panel-body">
            {!analysisResult ? (
              <div className="empty-state">
                <p>Awaiting analysis...</p>
              </div>
            ) : analysisResult.incidents?.length === 0 ? (
              <div className="empty-state">
                <p>No semantic matches found in Incident_Dump.csv</p>
              </div>
            ) : (
              <div className="incident-list">
                {analysisResult.incidents.map((inc, i) => {
                  const id = inc.Number || inc.ID || inc.Incident_ID || JSON.stringify(inc);
                  const isChecked = selectedIncidentIds.includes(id);
                  const desc = inc.Short_description || inc.Description || inc.desc || 'No description';
                  
                  return (
                    <div key={i} className={`incident-card ${isChecked ? 'selected' : ''}`} onClick={() => toggleIncident(id)}>
                      <div className="check-area">
                        <input type="checkbox" checked={isChecked} readOnly />
                      </div>
                      <div className="inc-content" style={{width: '100%'}}>
                        <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
                            <strong>{id}</strong>
                            <button className="btn-secondary" style={{padding: '2px 8px', fontSize: '0.7rem', width: 'auto'}} onClick={(e) => toggleExpand(e, id)}>
                              {expandedIncidentId === id ? 'Hide' : 'Details'}
                            </button>
                        </div>
                        <p className="desc">{desc.substring(0, 80)}...</p>
                        <span className="score">Match: {(inc.semantic_score * 100).toFixed(0)}%</span>
                        
                        {expandedIncidentId === id && (
                          <div className="incident-details" style={{marginTop: '12px', paddingTop: '12px', borderTop: '1px solid rgba(255,255,255,0.1)', fontSize: '0.8rem', display: 'flex', flexDirection: 'column', gap: '6px'}} onClick={e => e.stopPropagation()}>
                            {Object.entries(inc).map(([key, value]) => {
                              if (['semantic_score'].includes(key) || !value || value === 'nan') return null;
                              return (
                                <div key={key} style={{background: 'rgba(0,0,0,0.2)', padding: '6px 8px', borderRadius: '4px'}}>
                                  <span style={{color: 'var(--primary)', fontWeight: '600', marginRight: '6px'}}>{key}:</span>
                                  <span style={{color: 'var(--text-main)', wordBreak: 'break-word'}}>{String(value)}</span>
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export default App;
