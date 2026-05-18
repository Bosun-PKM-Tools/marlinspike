import React, { useState } from 'react';

// Real-world high-fidelity note fixtures representing the 17-field STAX Canonical Schema
const INITIAL_NOTES = [
  {
    id: "ID0000001",
    title: "PDF Bates Pagination Stamper",
    blurb: "A high-fidelity Bates stamper tool designed for autonomous solopreneur legal operations.",
    body: "### Concept\nAutomates Bates numbering for legal disclosures without heavy SaaS subscription packages.\n\n### Key Features\n- Frosted UI overlay\n- Local PDF merge-and-stamp routines\n- Thread-safe caching and export",
    lane: "access-paralegal",
    type: "micro-utility",
    workflow_state: "Inbox",
    tree_stage: "Seedling",
    star_stage: "Nebula",
    source: "evernote",
    created_at: "2026-05-18T05:00:00Z",
    updated_at: "2026-05-18T05:00:00Z",
    personal_excitement: 9,
    potential_profit: 8,
    readiness: 7,
    risk_level: 3,
    plane_sync_status: "NOT_ELIGIBLE",
    plane_issue_id: null,
    tags: ["paralegal", "pdf", "triage-review"],
    fidelity: {
      score: 95,
      structure: 100,
      metadata: 100,
      assets: 80, // 1 large image compressed
      links: 100
    }
  },
  {
    id: "ID0000002",
    title: "Podcast Audio Harvester",
    blurb: "Real-time telemetry and audio assayer logging for Value-for-Value podcast channels.",
    body: "### Concept\nHarvests audio telemetry and processes real-time satoshi micro-payment telemetry logs.\n\n### Features\n- WebGL opportunity graphs\n- Zero latency websocket telemetry ingest",
    lane: "podcasting",
    type: "sandbox",
    workflow_state: "Triage",
    tree_stage: "Sapling",
    star_stage: "Protostar",
    source: "obsidian",
    created_at: "2026-05-17T12:00:00Z",
    updated_at: "2026-05-18T01:00:00Z",
    personal_excitement: 8,
    potential_profit: 9,
    readiness: 5,
    risk_level: 6,
    plane_sync_status: "NOT_ELIGIBLE",
    plane_issue_id: null,
    tags: ["podcast", "telemetry", "v4v"],
    fidelity: {
      score: 100,
      structure: 100,
      metadata: 100,
      assets: 100,
      links: 100
    }
  },
  {
    id: "ID0000003",
    title: "SVG Vector XML Compressor",
    blurb: "Strips legacy style layers out of XML files and extracts clean inline vector assets.",
    body: "### Concept\nAn offline-first utility that cleans SVG metadata and outputs standard GFM inline vectors.",
    lane: "see-what-sticks",
    type: "micro-utility",
    workflow_state: "Inbox",
    tree_stage: "Seedling",
    star_stage: "Nebula",
    source: "evernote",
    created_at: "2026-05-16T08:30:00Z",
    updated_at: "2026-05-16T09:00:00Z",
    personal_excitement: null, // Triggers needs-review state
    potential_profit: null,
    readiness: null,
    risk_level: null,
    plane_sync_status: "NOT_ELIGIBLE",
    plane_issue_id: null,
    tags: ["svg", "xml", "needs-review"],
    fidelity: {
      score: 85,
      structure: 90,
      metadata: 80,
      assets: 70, // Stripped legacy illustrator tags
      links: 100
    }
  }
];

export default function App() {
  const [notes, setNotes] = useState(INITIAL_NOTES);
  const [selectedNote, setSelectedNote] = useState(null);
  const [selectedLane, setSelectedLane] = useState('all');
  const [logicMode, setLogicMode] = useState(true);
  const [saveFeedback, setSaveFeedback] = useState('');
  
  // Triage state variables
  const [excitement, setExcitement] = useState('');
  const [profit, setProfit] = useState('');
  const [readiness, setReadiness] = useState('');
  const [risk, setRisk] = useState('');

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
    if (note.personal_excitement === null || note.potential_profit === null) {
      return 0;
    }
    return note.personal_excitement + note.potential_profit;
  };

  // Determine "HOT" cutoffs (Dynamic 20% / top tier sorting)
  const isHotIdea = (note) => {
    const score = getNoteScore(note);
    return score >= 16; // Threshold matching our access rates
  };

  // Triage Save handler
  const handleSaveTriage = () => {
    if (!selectedNote) return;

    const parsedExcitement = excitement === '' ? null : parseInt(excitement);
    const parsedProfit = profit === '' ? null : parseInt(profit);
    const parsedReadiness = readiness === '' ? null : parseInt(readiness);
    const parsedRisk = risk === '' ? null : parseInt(risk);

    const updatedNotes = notes.map(n => {
      if (n.id === selectedNote.id) {
        const updated = {
          ...n,
          personal_excitement: parsedExcitement,
          potential_profit: parsedProfit,
          readiness: parsedReadiness,
          risk_level: parsedRisk,
          // Auto transition state to Enriched if all ratings exist
          workflow_state: (parsedExcitement !== null && parsedProfit !== null && parsedReadiness !== null && parsedRisk !== null) ? "Enriched" : n.workflow_state
        };
        
        // Remove needs-review tag if all ratings are completed
        if (parsedExcitement !== null && parsedProfit !== null && parsedReadiness !== null && parsedRisk !== null) {
          updated.tags = updated.tags.filter(t => t !== "needs-review");
        }
        
        return updated;
      }
      return n;
    });

    setNotes(updatedNotes);
    const updatedNote = updatedNotes.find(n => n.id === selectedNote.id);
    setSelectedNote(updatedNote);
    
    // Trigger visual green feedback indicator
    setSaveFeedback('✓ SAVED SUCCESSFULLY!');
    setTimeout(() => setSaveFeedback(''), 3000);
  };

  // Plane graduation handler: checks validation contract first
  const canGraduate = (note) => {
    return (
      note.id &&
      note.title &&
      note.blurb &&
      note.lane &&
      note.type &&
      note.personal_excitement !== null &&
      note.potential_profit !== null
    );
  };

  const handleGraduate = () => {
    if (!selectedNote || !canGraduate(selectedNote)) return;

    const updatedNotes = notes.map(n => {
      if (n.id === selectedNote.id) {
        return {
          ...n,
          workflow_state: "Promoted",
          plane_sync_status: "SYNCED",
          plane_issue_id: "PLN-" + Math.floor(1000 + Math.random() * 9000)
        };
      }
      return n;
    });

    setNotes(updatedNotes);
    setSelectedNote(updatedNotes.find(n => n.id === selectedNote.id));
    setSaveFeedback('⚡ GRADUATED TO PLANE SYNC ENGINE!');
    setTimeout(() => setSaveFeedback(''), 4000);
  };

  // Filter notes
  const filteredNotes = notes.filter(n => {
    if (selectedLane === 'all') return true;
    return n.lane === selectedLane;
  });

  return (
    <div className="app-container">
      {/* Header */}
      <header className="header">
        <h1>STAX PKM MULTITOOL</h1>
        <button 
          className={`logic-toggle ${logicMode ? 'active' : ''}`}
          onClick={() => setLogicMode(!logicMode)}
        >
          {logicMode ? '💡 LOGIC MODE: ON' : '💡 LOGIC MODE: OFF'}
        </button>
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
            <button 
              className={`filter-btn ${selectedLane === 'access-paralegal' ? 'active' : ''}`}
              onClick={() => setSelectedLane('access-paralegal')}
            >
              <span>Access Paralegal</span>
              <span>{notes.filter(n => n.lane === 'access-paralegal').length}</span>
            </button>
            <button 
              className={`filter-btn ${selectedLane === 'see-what-sticks' ? 'active' : ''}`}
              onClick={() => setSelectedLane('see-what-sticks')}
            >
              <span>See What Sticks</span>
              <span>{notes.filter(n => n.lane === 'see-what-sticks').length}</span>
            </button>
            <button 
              className={`filter-btn ${selectedLane === 'podcasting' ? 'active' : ''}`}
              onClick={() => setSelectedLane('podcasting')}
            >
              <span>Podcasting</span>
              <span>{notes.filter(n => n.lane === 'podcasting').length}</span>
            </button>
          </div>
          
          <div className="sidebar-section">
            <h3>SOLOPRENEUR SOUL</h3>
            <div style={{fontSize: '0.8rem', color: 'var(--text-secondary)', lineHeight: '1.4', padding: '0 0.8rem'}}>
              No servers. No cloud subscriptions. Zero latency local-first PKM vault operations.
            </div>
          </div>
        </aside>

        {/* Notes Grid Feed */}
        <main className="notes-feed">
          {/* Aggregate Dashboard Banner */}
          <div className="aggregate-dashboard" style={{marginBottom: '2rem', padding: '1.5rem', background: 'rgba(255, 255, 255, 0.03)', borderRadius: '12px', border: 'var(--glass-border)', display: 'flex', gap: '2rem'}}>
            <div className="stat-card">
              <span style={{fontSize: '0.8rem', color: 'var(--text-secondary)'}}>Total Imported</span>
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
              <span style={{fontSize: '0.8rem', color: 'var(--text-secondary)'}}>Avg Fidelity Score</span>
              <div style={{fontSize: '2rem', fontWeight: '700', color: 'var(--neon-green)'}}>
                {filteredNotes.length > 0 ? Math.round(filteredNotes.reduce((acc, n) => acc + (n.fidelity?.score || 0), 0) / filteredNotes.length) : 0}%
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
                    {isHot && <span className="note-badge hot">HOT OPPORTUNITY</span>}
                    {isNeedsReview && <span className="note-badge needs">NEEDS TRIAGE</span>}
                  </div>
                  
                  <h2>{note.title}</h2>
                  <p>{note.blurb}</p>
                  
                  <div className="card-footer">
                    <span>{note.lane}</span>
                    {note.fidelity?.assets < 100 && <span style={{fontSize: '0.7rem', color: 'var(--neon-cyan)'}}>🖼️ Compressed Assets</span>}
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
            
            <p style={{fontSize: '0.95rem', color: 'var(--text-secondary)', lineHeight: '1.5'}}>
              {selectedNote.blurb}
            </p>
            
            {/* Asset handling visibility */}
            {selectedNote.fidelity?.assets < 100 && (
               <div style={{fontSize: '0.8rem', padding: '0.5rem', background: 'rgba(0, 255, 255, 0.05)', borderRadius: '6px', marginBottom: '1rem', color: 'var(--text-secondary)'}}>
                 <strong style={{color: 'var(--neon-cyan)'}}>🖼️ Asset Handling:</strong> Large images or complex SVGs were detected and successfully downscaled or cleaned to maintain local vault performance.
               </div>
            )}
            
            {/* Explainability Feature */}
            {logicMode && getNoteScore(selectedNote) > 0 && (
               <div style={{fontSize: '0.85rem', padding: '0.8rem', background: 'rgba(255, 255, 255, 0.02)', border: '1px dashed rgba(255,255,255,0.1)', borderRadius: '6px', marginBottom: '1rem'}}>
                 <strong style={{color: 'var(--text-primary)'}}>🧠 Why this score?</strong><br/>
                 This idea scored <strong>{getNoteScore(selectedNote)}</strong> because it has a Personal Excitement of <em>{selectedNote.personal_excitement}</em> and Potential Profit of <em>{selectedNote.potential_profit}</em>. 
                 {isHotIdea(selectedNote) ? " This crosses the 'Hot' threshold (>=16), signaling immediate viability." : " It is below the 'Hot' threshold, meaning it remains safely parked in the backlog."}
               </div>
            )}

            {/* Fidelity Breakdown Meter */}
            <div className="fidelity-card">
              <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
                <span className="fidelity-title">CONVERSION FIDELITY REPORT</span>
                <span className="fidelity-score">{selectedNote.fidelity?.score}%</span>
              </div>
              
              <div className="fidelity-bar-container">
                <div className="fidelity-bar-row">
                  <span>Structure Compliance</span>
                  <span>{selectedNote.fidelity?.structure}%</span>
                </div>
                <div className="fidelity-bar">
                  <div className="fidelity-fill" style={{width: `${selectedNote.fidelity?.structure}%`}}></div>
                </div>
              </div>
              
              <div className="fidelity-bar-container">
                <div className="fidelity-bar-row">
                  <span>Metadata Integrity</span>
                  <span>{selectedNote.fidelity?.metadata}%</span>
                </div>
                <div className="fidelity-bar">
                  <div className="fidelity-fill" style={{width: `${selectedNote.fidelity?.metadata}%`}}></div>
                </div>
              </div>
              
              <div className="fidelity-bar-container">
                <div className="fidelity-bar-row">
                  <span>Asset downscaling (1500px)</span>
                  <span>{selectedNote.fidelity?.assets}%</span>
                </div>
                <div className="fidelity-bar">
                  <div className="fidelity-fill" style={{width: `${selectedNote.fidelity?.assets}%`}}></div>
                </div>
              </div>
            </div>

            {/* Metadata Triage Panel */}
            <div className="triage-section">
              <span className="triage-title">🛠️ METADATA TRIAGE SLIDERS</span>
              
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
              <span className="fidelity-title">🎓 DOWNSTREAM INTEGRATION</span>
              
              {selectedNote.plane_sync_status === "SYNCED" ? (
                <div style={{marginTop: '1rem', padding: '1rem', background: 'rgba(0, 255, 140, 0.08)', border: '1px solid var(--neon-green)', borderRadius: '8px', fontSize: '0.9rem'}}>
                  🟢 **Synced to Plane Successfully!**  
                  *Plane Issue ID:* `{selectedNote.plane_issue_id}`
                </div>
              ) : (
                <button 
                  className="btn-promote" 
                  disabled={!canGraduate(selectedNote)}
                  onClick={handleGraduate}
                >
                  {canGraduate(selectedNote) ? 'GRADUATE TO PLANE 🚀' : 'PROMOTION BLOCKED (MISSING METRICS)'}
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
