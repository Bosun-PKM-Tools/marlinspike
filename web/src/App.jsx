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

  // Visual Crop OCR state variables
  const [dragStart, setDragStart] = useState(null);
  const [dragBox, setDragBox] = useState(null);
  const [activeAttachment, setActiveAttachment] = useState(null);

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

  // Visual drag-crop OCR handler
  const handleImageCropStart = (e, filename, md5) => {
    e.preventDefault();
    const imgEl = e.target;
    const rect = imgEl.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    setDragStart({ x, y, rect });
    setActiveAttachment({ filename, md5 });
    
    // Initialize empty drag box
    setDragBox({ left: x, top: y, width: 0, height: 0 });
    
    const handleMouseMove = (mvEvent) => {
      const curX = mvEvent.clientX - rect.left;
      const curY = mvEvent.clientY - rect.top;
      
      // Clamp inside image client bounds
      const boundedX = Math.max(0, Math.min(curX, rect.width));
      const boundedY = Math.max(0, Math.min(curY, rect.height));
      
      const left = Math.min(x, boundedX);
      const top = Math.min(y, boundedY);
      const width = Math.abs(x - boundedX);
      const height = Math.abs(y - boundedY);
      
      setDragBox({ left, top, width, height });
    };
    
    const handleMouseUp = async (upEvent) => {
      document.removeEventListener('mousemove', handleMouseMove);
      document.removeEventListener('mouseup', handleMouseUp);
      
      if (!dragBox || dragBox.width < 5 || dragBox.height < 5) {
        setDragBox(null);
        return;
      }
      
      // Compute bounding box coordinates relative to the image natural dimensions
      const scaleX = imgEl.naturalWidth / rect.width;
      const scaleY = imgEl.naturalHeight / rect.height;
      
      const finalBox = [
        Math.round(dragBox.left * scaleX),
        Math.round(dragBox.top * scaleY),
        Math.round(dragBox.width * scaleX),
        Math.round(dragBox.height * scaleY)
      ];
      
      setSaveFeedback('⏳ Running Visual OCR Crop...');
      try {
        const res = await apiFetch("/api/ocr/crop", {
          method: 'POST',
          body: JSON.stringify({
            file_path: filename,
            box: finalBox
          })
        });
        
        if (res && res.text) {
          // Append OCR text directly to the note body stage!
          const newBody = selectedNote.body ? `${selectedNote.body}\n\n[OCR Crop]:\n${res.text}` : res.text;
          
          // Save back to SQLite staging database
          const updatedNote = await apiFetch(`/api/notes/${selectedNote.id}`, {
            method: 'PATCH',
            body: JSON.stringify({ body: newBody })
          });
          
          setSelectedNote(prev => ({ ...prev, body: newBody }));
          setNotes(prev => prev.map(n => n.id === selectedNote.id ? { ...n, body: newBody } : n));
          setSaveFeedback('✓ OCR Text Extracted & Saved!');
        } else {
          setSaveFeedback('⚠ OCR returned no text');
        }
      } catch (err) {
        console.error("OCR Crop failed:", err);
        setSaveFeedback('❌ OCR Crop Failed');
      }
      setTimeout(() => setSaveFeedback(''), 4000);
      setDragBox(null);
    };
    
    document.addEventListener('mousemove', handleMouseMove);
    document.addEventListener('mouseup', handleMouseUp);
  };

  const handlePdfCrop = async (filename) => {
    const pageStr = prompt("Enter page number to run OCR on (0-indexed):", "0");
    if (pageStr === null) return;
    const pageNum = parseInt(pageStr) || 0;
    
    const boxStr = prompt("Enter crop box coordinate (x y w h in PDF points):", "50 50 300 200");
    if (!boxStr) return;
    const boxParts = boxStr.split(/\s+/).map(Number);
    if (boxParts.length !== 4 || boxParts.some(isNaN)) {
      alert("Invalid box format. Must be four numbers: 'x y w h'");
      return;
    }
    
    setSaveFeedback('⏳ Running Visual PDF Crop...');
    try {
      const res = await apiFetch("/api/ocr/crop", {
        method: 'POST',
        body: JSON.stringify({
          file_path: filename,
          page_num: pageNum,
          box: boxParts
        })
      });
      
      if (res && res.text) {
        const newBody = selectedNote.body ? `${selectedNote.body}\n\n[PDF Page ${pageNum} OCR Crop]:\n${res.text}` : res.text;
        
        await apiFetch(`/api/notes/${selectedNote.id}`, {
          method: 'PATCH',
          body: JSON.stringify({ body: newBody })
        });
        
        setSelectedNote(prev => ({ ...prev, body: newBody }));
        setNotes(prev => prev.map(n => n.id === selectedNote.id ? { ...n, body: newBody } : n));
        setSaveFeedback('✓ PDF OCR Text Saved!');
      } else {
        setSaveFeedback('⚠ OCR returned no text');
      }
    } catch (err) {
      console.error("PDF Crop failed:", err);
      setSaveFeedback('❌ PDF Crop Failed');
    }
    setTimeout(() => setSaveFeedback(''), 4000);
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
          {/* Active Rope display */}
          <div className="sidebar-section">
            <h3>ACTIVE ROPE (VAULT)</h3>
            <div style={{
              background: '#090616',
              border: '1px solid #3b2885',
              padding: '0.6rem 0.8rem',
              fontSize: '0.85rem',
              fontWeight: 800,
              color: 'var(--neon-cyan)',
              display: 'flex',
              alignItems: 'center',
              gap: '0.5rem',
              clipPath: 'polygon(5px 0%, 100% 0%, 100% calc(100% - 5px), calc(100% - 5px) 100%, 0% 100%, 0% 5px)'
            }}>
              🪢 ideas.db (Main Rope)
            </div>
          </div>

          <div className="sidebar-section">
            <h3>STRAND YARNS (LANES)</h3>
            <button 
              className={`filter-btn ${selectedLane === 'all' ? 'active' : ''}`}
              onClick={() => setSelectedLane('all')}
            >
              <span>🧵 All Yarns</span>
              <span>{notes.length}</span>
            </button>
            {lanesList.map(lane => (
              <button 
                key={lane}
                className={`filter-btn ${selectedLane === lane ? 'active' : ''}`}
                onClick={() => setSelectedLane(lane)}
              >
                <span style={{textTransform: 'capitalize'}}>🧶 {lane}</span>
                <span>{notes.filter(n => n.lane === lane).length}</span>
              </button>
            ))}
          </div>
          
          <div className="sidebar-section">
            <h3>SUPPORT KIKR 💜</h3>
            <div style={{
              background: '#090616',
              border: '1px solid #3b2885',
              padding: '0.8rem',
              fontSize: '0.8rem',
              color: 'var(--text-secondary)',
              lineHeight: '1.4',
              display: 'flex',
              flexDirection: 'column',
              gap: '0.6rem',
              clipPath: 'polygon(6px 0%, 100% 0%, 100% calc(100% - 6px), calc(100% - 6px) 100%, 0% 100%, 0% 6px)'
            }}>
              <button 
                onClick={async () => {
                  if (window.webln) {
                    try {
                      await window.webln.enable();
                      const invoice = "lnbc10u1p..."; // mock invoice
                      await window.webln.sendPayment(invoice);
                      alert("⚡ Thank you! Lightning Support Preimage Settled!");
                    } catch (e) {
                      alert("Lightning payment aborted.");
                    }
                  } else {
                    alert("Alby/WebLN wallet not detected. Copying Bitcoin address: bc1q...");
                    navigator.clipboard.writeText("bc1q...");
                  }
                }}
                className="btn btn-primary" 
                style={{padding: '0.4rem', fontSize: '0.75rem', width: '100%', marginBottom: '4px'}}
              >
                ⚡ ZAP SUPPORT (ALBY)
              </button>
              <div style={{display: 'flex', justifyContent: 'space-between', borderTop: '1px solid #231952', paddingTop: '4px'}}>
                <span>💸 CashApp:</span>
                <strong style={{color: '#f8fafc'}}>$kikrhq</strong>
              </div>
              <div style={{display: 'flex', justifyContent: 'space-between'}}>
                <span>💳 PayPal:</span>
                <strong style={{color: '#f8fafc'}}>paypal.me/kikr</strong>
              </div>
              <div style={{display: 'flex', justifyContent: 'space-between'}}>
                <span>🏦 Zelle:</span>
                <strong style={{color: '#f8fafc'}}>zelle@kikr.co</strong>
              </div>
              <div style={{display: 'flex', justifyContent: 'space-between'}}>
                <span>🪙 On-Chain BTC:</span>
                <span 
                  style={{color: 'var(--neon-cyan)', cursor: 'pointer', fontWeight: 'bold'}}
                  onClick={() => {
                    navigator.clipboard.writeText("bc1qf08c3ff7fb99137bf130741ad73877f553f07daa3501b18e2");
                    alert("On-chain Bitcoin address copied!");
                  }}
                >
                  [COPY ADR]
                </span>
              </div>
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
                    <span>🧶 {note.lane || 'unassigned'}</span>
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

            {/* Staging attachments list with Crop OCR capability */}
            {selectedNote.attachments && selectedNote.attachments.length > 0 && (
              <div className="attachments-section" style={{marginTop: '1.5rem', borderTop: 'var(--glass-border)', paddingTop: '1rem', marginBottom: '1.5rem'}}>
                <strong style={{color: 'var(--text-primary)', display: 'block', marginBottom: '0.8rem', fontSize: '0.85rem'}}>📎 ATTACHMENTS (Drag select over images to Crop OCR)</strong>
                <div style={{display: 'flex', flexDirection: 'column', gap: '0.8rem'}}>
                  {selectedNote.attachments.map(att => {
                    const isImage = att.mime_type?.startsWith("image/") || att.filename.match(/\.(jpg|jpeg|png|webp|gif)$/i);
                    const isPdf = att.mime_type === "application/pdf" || att.filename.endsWith(".pdf");
                    const fileUrl = `/attachments/${att.filename}`;
                    return (
                      <div key={att.md5} className="attachment-item" style={{background: 'rgba(255,255,255,0.02)', border: 'var(--glass-border)', borderRadius: '8px', padding: '0.8rem'}}>
                        <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.4rem'}}>
                          <span style={{fontSize: '0.8rem', color: 'var(--text-secondary)', wordBreak: 'break-all'}}>{att.filename}</span>
                          <span style={{fontSize: '0.7rem', color: 'rgba(255,255,255,0.4)', padding: '0.2rem 0.4rem', background: 'rgba(0,0,0,0.2)', borderRadius: '4px'}}>{att.mime_type || "binary"}</span>
                        </div>
                        {isImage && (
                          <div className="img-preview-container" style={{position: 'relative', display: 'inline-block', width: '100%'}}>
                            <img 
                              src={fileUrl} 
                              alt={att.filename} 
                              id={`att-img-${att.md5}`}
                              style={{maxWidth: '100%', maxHeight: '200px', borderRadius: '4px', cursor: 'crosshair', display: 'block'}}
                              onMouseDown={(e) => handleImageCropStart(e, att.filename, att.md5)}
                            />
                            {dragBox && activeAttachment?.md5 === att.md5 && (
                              <div 
                                style={{
                                  position: 'absolute',
                                  border: '2px dashed var(--neon-cyan)',
                                  background: 'rgba(0, 255, 255, 0.15)',
                                  pointerEvents: 'none',
                                  left: `${dragBox.left}px`,
                                  top: `${dragBox.top}px`,
                                  width: `${dragBox.width}px`,
                                  height: `${dragBox.height}px`
                                }}
                              />
                            )}
                          </div>
                        )}
                        {isPdf && (
                          <div style={{fontSize: '0.8rem', display: 'flex', gap: '0.5rem'}}>
                            <button className="btn btn-secondary" style={{padding: '0.3rem 0.6rem', fontSize: '0.75rem'}} onClick={() => handlePdfCrop(att.filename)}>Visual Crop OCR</button>
                            <a href={fileUrl} target="_blank" rel="noreferrer" className="btn btn-secondary" style={{textDecoration: 'none', padding: '0.3rem 0.6rem', fontSize: '0.75rem'}}>View PDF</a>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
            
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
