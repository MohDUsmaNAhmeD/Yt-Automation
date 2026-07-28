import React, { useState, useEffect } from 'react';
import { startProject, checkStatus } from '../api';

export default function AIPanel() {
  const [script, setScript] = useState('');
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [projectId, setProjectId] = useState<string | null>(null);
  const [status, setStatus] = useState<string>('Idle');
  const [error, setError] = useState<string | null>(null);
  const [progressData, setProgressData] = useState<any>(null);

  useEffect(() => {
    let interval: number;
    if (projectId && status !== 'completed' && status !== 'failed') {
      interval = window.setInterval(async () => {
        try {
          const res = await checkStatus(projectId);
          setStatus(res.status);
          setProgressData(res.data);
          if (res.status === 'completed' || res.status === 'failed') {
            clearInterval(interval);
          }
        } catch (err: any) {
          setError(err.message);
          clearInterval(interval);
        }
      }, 2000);
    }
    return () => clearInterval(interval);
  }, [projectId, status]);

  const handleStart = async () => {
    if (!script && !audioFile) {
      setError('Please provide a script or audio file.');
      return;
    }
    setError(null);
    setStatus('initializing');
    
    try {
      const res = await startProject(script, audioFile || undefined);
      setProjectId(res.project_id);
    } catch (err: any) {
      setError(err.message);
      setStatus('failed');
    }
  };

  return (
    <div style={{ padding: '16px', display: 'flex', flexDirection: 'column', gap: '16px' }}>
      <h3 style={{ fontSize: '12px', textTransform: 'uppercase', color: 'var(--text-muted)' }}>AI Director Setup</h3>
      
      <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
        <label style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>Documentary Script</label>
        <textarea 
          value={script}
          onChange={(e) => setScript(e.target.value)}
          placeholder="Paste your script here..."
          style={{ 
            background: 'var(--bg-app)', border: '1px solid var(--border-subtle)', 
            borderRadius: '6px', padding: '10px', color: 'var(--text-primary)', 
            minHeight: '100px', resize: 'vertical', fontFamily: 'inherit', fontSize: '13px'
          }}
        />
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
        <label style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>Voiceover Audio (Optional)</label>
        <input 
          type="file" 
          accept="audio/*"
          onChange={(e) => setAudioFile(e.target.files?.[0] || null)}
          style={{ fontSize: '12px', color: 'var(--text-secondary)' }}
        />
      </div>

      <button 
        onClick={handleStart}
        disabled={status !== 'Idle' && status !== 'failed' && status !== 'completed'}
        style={{
          background: 'var(--accent-primary)', color: 'white', border: 'none',
          padding: '10px', borderRadius: '6px', fontWeight: 600, cursor: 'pointer',
          opacity: (status !== 'Idle' && status !== 'failed' && status !== 'completed') ? 0.5 : 1
        }}
        className="button-press hover-transition"
      >
        Run Pipeline
      </button>

      {error && (
        <div style={{ color: 'var(--accent-danger)', fontSize: '13px' }}>{error}</div>
      )}

      {projectId && (
        <div style={{ background: 'var(--bg-app)', border: '1px solid var(--border-subtle)', borderRadius: '6px', padding: '12px', marginTop: '16px' }}>
          <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginBottom: '8px' }}>Pipeline Status</div>
          <div style={{ fontSize: '14px', fontWeight: 500, color: 'var(--text-primary)' }}>{status}</div>
          
          {progressData && status === 'downloading' && (
            <div style={{ marginTop: '12px' }}>
              <div style={{ fontSize: '12px', color: 'var(--text-secondary)', marginBottom: '4px' }}>Downloading clips...</div>
              {/* Very simplistic progress rendering for demo */}
              <div style={{ height: '4px', background: 'var(--border-strong)', borderRadius: '2px' }}>
                <div style={{ width: '50%', height: '100%', background: 'var(--accent-primary)', borderRadius: '2px' }} />
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
