import React, { useState, useEffect } from 'react';

// Default mock fixtures in case connection is not established yet
const INITIAL_NOTES = [
  {
    id: "LOADING...",
    title: "Connecting to SeeWhatSticks API...",
    blurb: "Please ensure your local intake_api server is running at http://localhost:8765",
    body: "",
    lane: "all",
    type: "system",
    workflow_state: "Inbox",
    personal_excitement: null,
    potential_profit: null,
    readiness: null,
    risk_level: null,
    tags: []
  }
];

export default function App() {
  const [token, setToken] = useState(localStorage.getItem("sws_token") || "");
  const [showAuthOverlay, setShowAuthOverlay] = useState(!token);
  const [tempToken, setTempToken] = useState("");
  
  const [notes, setNotes] = useState(INITIAL_NOTES);
  const [selectedNote, setSelectedNote] = useState(null);
  const [selectedLane, setSelectedLane] = useState('all');
  const [logicMode, setLogicMode] = useState(true);
  const [saveFeedback, setSaveFeedback] = useState('');
  
  // Search parameters
  const [searchQuery, setSearchQuery] = useState("");
  const [nodedSearch, setNodedSearch] = useState(true);
  const [alphaVal, setAlphaVal] = useState(0.5);
  const [isSearching, setIsSearching] = useState(false);

  // Triage state variables
  const [excitement, setExcitement] = useState('');
  const [profit, setProfit] = useState('');
  const [readiness, setReadiness] = useState('');
  const [risk, setRisk] = useState('');

  // Fetch API helper
  const apiFetch = async (endpoint, options = {}) => {
    const headers = {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`
    };
    const res = await fetch(endpoint, { ...options, headers });
    if (res.status === 401) {
      setShowAuthOverlay(true);
      throw new Error("Unauthorized token");
    }
    return res.json();
  };

  // Fetch all notes on load
  const loadNotes = async () => {
    if (!token) return;
    try {
      const data = await apiFetch("/api/notes?limit=250");
      if (data && data.notes) {
        setNotes(data.notes);
      }
    } catch (err) {
      console.error("Failed to fetch notes:", err);
    }
  };

  useEffect(() => {
    loadNotes();
  }, [token]);

  // Execute Neural Noded Search
  const handleSearch = async (e) => {
    if (e) e.preventDefault();
    if (!searchQuery.trim()) {
      loadNotes();
      setIsSearching(false);
      return;
    }
    setIsSearching(true);
    try {
      const data = await apiFetch(`/api/search?query=${encodeURIComponent(searchQuery)}&noded=${nodedSearch}&alpha=${alphaVal}&limit=50`);
      if (data && data.results) {
        // Map search results into notes structure
        const mapped = data.results.map(r => ({
          ...r,
          // Fallbacks for missing canonical fields in search summary
          body: r.blurb,
          workflow_state: "SearchHit",
          personal_excitement: r.personal_excitement ?? null,
          potential_profit: r.potential_profit ?? null,
          readiness: r.readiness ?? null,
          risk_level: r.risk_level ?? null,
          search_score: r.score
        }));
        setNotes(mapped);
      }
    } catch (err) {
      console.error("Search failed:", err);
    }
  };

  // Save Token Handler
  const handleSaveToken = (e) => {
    e.preventDefault();
    if (tempToken.trim()) {
      localStorage.setItem("sws_token", tempToken.trim());
      setToken(tempToken.trim());
      setShowAuthOverlay(false);
    }
  };

  // Handle logout / reset token
  const handleLogout = () => {
    localStorage.removeItem("sws_token");
    setToken("");
    setShowAuthOverlay(true);
    setNotes(INITIAL_NOTES);
  };

  // Handle note selection
  const handleSelectNote = (note) => {
    setSelectedNote(note);
    setExcitement(note.personal_excitement ?? '');
    setProfit(note.potential_profit ?? '');
    setReadiness(note.readiness ?? '');
    setRisk(note.risk_level ?? '');
    setSaveFeedback('');
  };

  // Score formula logic: Excitement + Profit
  const getNoteScore = (note) => {
    if (note.personal_excitement === undefined || note.personal_excitement === null || 
        note.potential_profit === undefined || note.potential_profit === null) {
      return 0;
    }
    return note.personal_excitement + note.potential_profit;
  };

  // Determine "HOT" opportunity threshold
  const isHotIdea = (note) => {
    const score = getNoteScore(note);
    return score >= 16;
  };

  // Triage Save handler
  const handleSaveTriage = async () => {
    if (!selectedNote) return;

    const parsedExcitement = excitement === '' ? null : parseInt(excitement);
    const parsedProfit = profit === '' ? null : parseInt(profit);
    const parsedReadiness = readiness === '' ? null : parseInt(readiness);
    const parsedRisk = risk === '' ? null : parseInt(risk);

    const updatePayload = {
      personal_excitement: parsedExcitement,
      potential_profit: parsedProfit,
      readiness: parsedReadiness,
      risk_level: parsedRisk,
    };

    // Auto transition state to Enriched if all ratings exist
    if (parsedExcitement !== null && parsedProfit !== null && parsedReadiness !== null && parsedRisk !== null) {
      updatePayload.workflow_state = "Enriched";
    }

    try {
      const updatedNote = await apiFetch(`/api/notes/${selectedNote.id}`, {
        method: 'PATCH',
        body: JSON.stringify(updatePayload)
      });
      
      // Update local notes array
      setNotes(prev => prev.map(n => n.id === selectedNote.id ? { ...n, ...updatedNote } : n));
      setSelectedNote({ ...selectedNote, ...updatedNote });
      
      setSaveFeedback('✓ SAVED TO SQLITE DATABASE!');
      setTimeout(() => setSaveFeedback(''), 3000);
    } catch (err) {
      console.error("Save triage failed:", err);
      setSaveFeedback('❌ SAVE FAILED');
      setTimeout(() => setSaveFeedback(''), 3000);
    }
  };

  // Plane graduation handler
  const canGraduate = (note) => {
    return (
      note.id &&
      note.title &&
      note.lane &&
      note.personal_excitement !== null &&
      note.potential_profit !== null
    );
  };

  const handleGraduate = async () => {
    if (!selectedNote || !canGraduate(selectedNote)) return;

    try {
      const updatedNote = await apiFetch(`/api/notes/${selectedNote.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          workflow_state: "Promoted"
        })
      });
      
      setNotes(prev => prev.map(n => n.id === selectedNote.id ? { ...n, ...updatedNote } : n));
      setSelectedNote({ ...selectedNote, ...updatedNote });
      
      setSaveFeedback('🚀 GRADUATED TO DOWNSTREAM INTEGRATION!');
      setTimeout(() => setSaveFeedback(''), 4000);
    } catch (err) {
      console.error("Graduation failed:", err);
      setSaveFeedback('❌ GRADUATION FAILED');
      setTimeout(() => setSaveFeedback(''), 3000);
    }
  };

  // Filter notes based on lane selector
  const filteredNotes = notes.filter(n => {
    if (selectedLane === 'all') return true;
    return n.lane === selectedLane;
  });

  // Unique lanes in database
  const lanesList = Array.from(new Set(notes.map(n => n.lane).filter(Boolean)));

  return (
    <div className="app-container">
      {/* Auth Token Overlay */}
      {showAuthOverlay && (
        <div className="auth-overlay">
          <div className="auth-card">
            <h2>🔑 Enter SWS Authentication Token</h2>
            <p>Accessing the secure multi-tenant SQLite idea processing core requires a token.</p>
            <form onSubmit={handleSaveToken}>
              <input 
                type="password" 
                placeholder="Paste Bearer Token" 
                value={tempToken} 
                onChange={e => setTempToken(e.target.value)} 
                required 
              />
              <button type="submit" className="btn btn-primary">Connect Vault</button>
            </form>
          </div>
        </div>
      )}

      {/* Header */}
      <header className="header">
        <div className="header-left">
          <h1>SeeWhatSticks</h1>
          <span className="api-badge">API Core: Active</span>
        </div>
        
        {/* Live Search Form */}
        <form onSubmit={handleSearch} className="search-bar">
          <input 
            type="text" 
            placeholder="Search ideas semantically..." 
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
          />
          <div className="search-options">
            <label>
              <input 
                type="checkbox" 
                checked={nodedSearch} 
                onChange={e => setNodedSearch(e.target.checked)}
              />
              Neural Noded
            </label>
            {nodedSearch && (
              <div className="alpha-slider">
                <span>α: {alphaVal}</span>
                <input 
                  type="range" 
                  min="0" 
                  max="1" 
                  step="0.1" 
                  value={alphaVal}
                  onChange={e => setAlphaVal(parseFloat(e.target.value))}
                />
              </div>
            )}
          </div>
          <button type="submit" className="btn btn-primary">Query</button>
        </form>

        <div className="header-right">
          <button 
            className={`logic-toggle ${logicMode ? 'active' : ''}`}
            onClick={() => setLogicMode(!logicMode)}
          >
            {logicMode ? '💡 LOGIC MODE: ON' : '💡 LOGIC MODE: OFF'}
          </button>
          <button onClick={handleLogout} className="logout-btn">Reset</button>
        </div>
      </header>

      {/* Main Grid split */}
      <div className="main-content">
        {/* Sidebar */}
        <aside className="sidebar">
          <div className="sidebar-section">
            <h3>PRODUCT LANES</h3>
            <button 
              className={`filter-btn ${selectedLane === 'all' ? 'active' : ''}`}
              onClick={() => setSelectedLane('all')}
            >
              <span>All Lanes</span>
              <span>{notes.length}</span>
            </button>
            {lanesList.map(lane => (
              <button 
                key={lane}
                className={`filter-btn ${selectedLane === lane ? 'active' : ''}`}
                onClick={() => setSelectedLane(lane)}
              >
                <span style={{textTransform: 'capitalize'}}>{lane}</span>
                <span>{notes.filter(n => n.lane === lane).length}</span>
              </button>
            ))}
          </div>
          
          <div className="sidebar-section">
            <h3>MOBILE ACCESS</h3>
            <div style={{fontSize: '0.8rem', color: 'var(--text-secondary)', lineHeight: '1.4', padding: '0 0.8rem'}}>
              Live SQLite database synced via Litestream. Check and review your opportunities anywhere in the world on summer camp.
            </div>
          </div>
        </aside>

        {/* Notes Grid Feed */}
        <main className="notes-feed">
          {/* Aggregate Dashboard Banner */}
          <div className="aggregate-dashboard" style={{marginBottom: '2rem', padding: '1.5rem', background: 'rgba(255, 255, 255, 0.03)', borderRadius: '12px', border: 'var(--glass-border)', display: 'flex', gap: '2rem'}}>
            <div className="stat-card">
              <span style={{fontSize: '0.8rem', color: 'var(--text-secondary)'}}>{isSearching ? 'Search Matches' : 'Total Loaded'}</span>
              <div style={{fontSize: '2rem', fontWeight: '700', color: 'var(--text-primary)'}}>{filteredNotes.length}</div>
            </div>
            <div className="stat-card">
              <span style={{fontSize: '0.8rem', color: 'var(--text-secondary)'}}>Awaiting Triage</span>
              <div style={{fontSize: '2rem', fontWeight: '700', color: 'var(--neon-purple)'}}>{filteredNotes.filter(n => n.personal_excitement === null).length}</div>
            </div>
            <div className="stat-card">
              <span style={{fontSize: '0.8rem', color: 'var(--text-secondary)'}}>Hot Opportunities</span>
              <div style={{fontSize: '2rem', fontWeight: '700', color: 'var(--neon-cyan)'}}>{filteredNotes.filter(n => isHotIdea(n)).length}</div>
            </div>
            <div className="stat-card">
              <span style={{fontSize: '0.8rem', color: 'var(--text-secondary)'}}>Workflow State</span>
              <div style={{fontSize: '1.2rem', fontWeight: '700', color: 'var(--neon-green)', marginTop: '0.4rem'}}>
                {isSearching ? 'Active Search' : 'Live Sync'}
              </div>
            </div>
          </div>

          <div className="notes-grid">
            {filteredNotes.map(note => {
              const isHot = isHotIdea(note);
              const isNeedsReview = note.personal_excitement === null;
              const score = getNoteScore(note);

              return (
                <div 
                  key={note.id} 
                  className={`note-card ${isHot ? 'hot' : ''}`}
                  onClick={() => handleSelectNote(note)}
                >
                  <div className="card-header">
                    <span className="note-id">{note.id}</span>
                    {note.search_score !== undefined && (
                      <span className="note-badge search-score">Score: {note.search_score.toFixed(4)}</span>
                    )}
                    {isHot && <span className="note-badge hot">HOT</span>}
                    {isNeedsReview && <span className="note-badge needs">NEEDS TRIAGE</span>}
                  </div>
                  
                  <h2>{note.title}</h2>
                  <p>{note.blurb}</p>
                  
                  <div className="card-footer">
                    <span>{note.lane || 'unassigned'}</span>
                    {logicMode ? (
                      <span className="score-badge logic">
                        Score: {score > 0 ? `${score} (Ex:${note.personal_excitement} + Pr:${note.potential_profit})` : 'UNASSAYED'}
                      </span>
                    ) : (
                      score > 0 && <span className="score-badge">Rating: {score}/20</span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </main>
      </div>

      {/* Sliding Preview Drawer */}
      <div className={`detail-drawer ${selectedNote ? 'open' : ''}`}>
        {selectedNote && (
          <>
            <button className="close-btn" onClick={() => setSelectedNote(null)}>×</button>
            
            <div style={{marginTop: '1rem'}}>
              <span className="note-id" style={{fontSize: '0.9rem'}}>{selectedNote.id}</span>
              <h2 style={{fontSize: '1.6rem', color: 'var(--text-primary)', marginTop: '0.5rem'}}>{selectedNote.title}</h2>
            </div>
            
            <div className="drawer-body" style={{fontSize: '0.95rem', color: 'var(--text-secondary)', lineHeight: '1.5', margin: '1rem 0', maxHeight: '300px', overflowY: 'auto'}}>
              {selectedNote.body || selectedNote.blurb}
            </div>
            
            {/* Visual Description tag if present */}
            {selectedNote.domain_data?.vision_description && (
               <div style={{fontSize: '0.85rem', padding: '0.8rem', background: 'rgba(0, 255, 255, 0.05)', borderRadius: '6px', marginBottom: '1rem', color: 'var(--text-secondary)'}}>
                 <strong style={{color: 'var(--neon-cyan)'}}>🖼️ Image Visual Details:</strong> {selectedNote.domain_data.vision_description}
               </div>
            )}
            
            {/* Explainability Feature */}
            {logicMode && getNoteScore(selectedNote) > 0 && (
               <div style={{fontSize: '0.85rem', padding: '0.8rem', background: 'rgba(255, 255, 255, 0.02)', border: '1px dashed rgba(255,255,255,0.1)', borderRadius: '6px', marginBottom: '1rem'}}>
                 <strong style={{color: 'var(--text-primary)'}}>🧠 Opportunity Assessment:</strong><br/>
                 This idea scored <strong>{getNoteScore(selectedNote)}/20</strong>. 
                 {isHotIdea(selectedNote) ? " This crosses the 'Hot' threshold (>=16), signaling immediate viability." : " It is below the 'Hot' threshold, meaning it remains safely parked in the backlog."}
               </div>
            )}

            {/* Metadata Triage Panel */}
            <div className="triage-section">
              <span className="triage-title">🛠️ METADATA TRIAGE VALUES</span>
              
              <div className="triage-grid">
                <div className="triage-input">
                  <label>Personal Excitement (1-10)</label>
                  <input 
                    type="number" 
                    min="1" 
                    max="10" 
                    value={excitement} 
                    onChange={e => setExcitement(e.target.value)}
                  />
                </div>
                
                <div className="triage-input">
                  <label>Potential Profit (1-10)</label>
                  <input 
                    type="number" 
                    min="1" 
                    max="10" 
                    value={profit} 
                    onChange={e => setProfit(e.target.value)}
                  />
                </div>
                
                <div className="triage-input">
                  <label>Execution Readiness (1-10)</label>
                  <input 
                    type="number" 
                    min="1" 
                    max="10" 
                    value={readiness} 
                    onChange={e => setReadiness(e.target.value)}
                  />
                </div>
                
                <div className="triage-input">
                  <label>Risk Level (1-10)</label>
                  <input 
                    type="number" 
                    min="1" 
                    max="10" 
                    value={risk} 
                    onChange={e => setRisk(e.target.value)}
                  />
                </div>
              </div>

              {saveFeedback && <div className="feedback-indicator">{saveFeedback}</div>}

              <div className="btn-container">
                <button className="btn btn-primary" onClick={handleSaveTriage}>SAVE TRIAGE</button>
                <button className="btn btn-secondary" onClick={() => setSelectedNote(null)}>CANCEL</button>
              </div>
            </div>

            {/* Graduation trigger contract check */}
            <div style={{borderTop: 'var(--glass-border)', paddingTop: '1.5rem', marginTop: '0.5rem'}}>
              <span className="fidelity-title">🎓 DOWNSTREAM GRADUATION</span>
              
              {selectedNote.workflow_state === "Promoted" ? (
                <div style={{marginTop: '1rem', padding: '1rem', background: 'rgba(0, 255, 140, 0.08)', border: '1px solid var(--neon-green)', borderRadius: '8px', fontSize: '0.9rem'}}>
                  🟢 **Graduated Successfully!**  
                </div>
              ) : (
                <button 
                  className="btn-promote" 
                  disabled={!canGraduate(selectedNote)}
                  onClick={handleGraduate}
                >
                  {canGraduate(selectedNote) ? 'GRADUATE / PROMOTE 🚀' : 'PROMOTION BLOCKED (MISSING METRICS)'}
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
