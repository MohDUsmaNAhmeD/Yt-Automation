'use client';

import React, { useState, useRef, useCallback, useEffect } from 'react';
import { FileVideo, LayoutDashboard, Wand2, Upload, Mic, ChevronRight, CheckCircle, AlertCircle, Loader, Search, Film, Music, Type, Sparkles, Layers, Settings, HelpCircle, ChevronDown, Download, Undo2, Redo2, Scissors, Trash2, Clock, Volume2, Play, Pause, SkipBack, SkipForward, SlidersHorizontal } from 'lucide-react';
import './index.css';
import type { ClipData, PipelineStatus, ProjectStatusResponse, DownloadFileProgress } from './types';
import Ruler from './components/Ruler';
import Playhead from './components/Playhead';
import Track from './components/Track';
import Onboarding from './components/Onboarding';

// ─── API helpers ──────────────────────────────────────────────────────────────
async function apiStartProject(script: string, audioFile?: File): Promise<{ project_id: string }> {
  const fd = new FormData();
  fd.append('script', script);
  if (audioFile) fd.append('audio', audioFile);
  const res = await fetch('/api/projects/start', { method: 'POST', body: fd });
  if (!res.ok) throw new Error('Server error ' + res.status);
  return res.json();
}

async function apiStatus(id: string): Promise<ProjectStatusResponse> {
  const res = await fetch('/api/projects/' + id + '/status');
  if (!res.ok) throw new Error('Server error ' + res.status);
  return res.json();
}

async function apiCheckAudio(filename: string): Promise<{ found: boolean; project_id?: string; status?: string; data?: any }> {
  const res = await fetch('/api/projects/check-audio?filename=' + encodeURIComponent(filename));
  if (!res.ok) return { found: false };
  return res.json();
}

// ─── Pipeline phase definitions ───────────────────────────────────────────────
type Phase = { key: PipelineStatus | PipelineStatus[]; label: string; desc: string; pct: number };
const PHASES: Phase[] = [
  { key: ['initialized', 'initializing'], label: 'Project initialized', desc: 'Setting up project & understanding your content...', pct: 8 },
  { key: 'transcribing_audio',            label: 'Transcribing audio', desc: 'Converting your audio into text...', pct: 14 },
  { key: 'analyzing',                     label: 'Analyzing story structure', desc: 'Understanding the flow and key moments...', pct: 22 },
  { key: 'planning',                      label: 'Director Agent planning shots', desc: 'Planning the best shots for your video...', pct: 35 },
  { key: ['aligning_audio', 'phase_1_completed', 'audio_uploaded'], label: 'Aligning script to audio', desc: 'Synchronizing script with audio timing...', pct: 48 },
  { key: 'searching',                     label: 'Researching & retrieving clips', desc: 'Finding the most relevant B-roll footage...', pct: 62 },
  { key: 'downloading',                   label: 'Downloading clips', desc: 'Fetching high-quality clips for your video...', pct: 80 },
  { key: 'clips_trimmed',                 label: 'Clips ready', desc: 'All clips are ready for assembling...', pct: 90 },
  { key: ['timeline_built', 'rendering'], label: 'Rendering final video', desc: 'Assembling and rendering your final video...', pct: 96 },
  { key: 'completed',                     label: 'Complete!', desc: 'Your video is ready.', pct: 100 },
];

function getPhaseInfo(status: PipelineStatus): { label: string; pct: number } | null {
  for (const p of PHASES) {
    const keys = Array.isArray(p.key) ? p.key : [p.key];
    if (keys.includes(status)) return { label: p.label, pct: p.pct };
  }
  return null;
}

// ─── Main App ─────────────────────────────────────────────────────────────────
type AppState = 'setup' | 'processing' | 'editor';

export default function App() {
  // Global app state
  const [appState, setAppState] = useState<AppState>('setup');
  const [sidebarTab, setSidebarTab] = useState<'media' | 'ai'>('ai');
  const [showOnboarding, setShowOnboarding] = useState(() => !localStorage.getItem('directorai_onboarded'));

  // Setup form
  const [script, setScript] = useState('');
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Project / pipeline
  const [projectId, setProjectId] = useState<string | null>(null);
  const [pipelineStatus, setPipelineStatus] = useState<PipelineStatus>('idle');
  const [pipelineData, setPipelineData] = useState<ProjectStatusResponse['data']>(undefined);
  const [pipelineError, setPipelineError] = useState<string | null>(null);
  const pollRef = useRef<number | null>(null);
  const defaultTitle = useRef(document.title);

  // Resume session
  const [resumeCandidate, setResumeCandidate] = useState<{ project_id: string; status: string; data: any } | null>(null);
  const [showResumeModal, setShowResumeModal] = useState(false);

  // Editor
  const [playheadPos, setPlayheadPos] = useState(0);
  const [clips, setClips] = useState<ClipData[]>([]);
  const [isPlaying, setIsPlaying] = useState(false);
  const playIntervalRef = useRef<number | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const [videoDuration, setVideoDuration] = useState(0);
  const [currentSubtitle, setCurrentSubtitle] = useState('');
  const [srtEntries, setSrtEntries] = useState<{ start: number; end: number; text: string }[]>([]);
  const isSeekingRef = useRef(false);

  // Editor helpers
  const SOURCE_COLORS: Record<string, { bg: string; text: string; label: string }> = {
    pexels: { bg: '#00b364', text: '#fff', label: 'Pexels' },
    pixabay: { bg: '#2ec4b6', text: '#fff', label: 'Pixabay' },
    youtube: { bg: '#ff0000', text: '#fff', label: 'YouTube' },
    wikimedia: { bg: '#3366cc', text: '#fff', label: 'Wiki' },
    internet_archive: { bg: '#8b5cf6', text: '#fff', label: 'Archive' },
  };

  function formatDuration(seconds: number): string {
    const m = Math.floor(seconds / 60).toString().padStart(2, '0');
    const s = Math.floor(seconds % 60).toString().padStart(2, '0');
    return `${m}:${s}`;
  }

  function getResolutionLabel(width?: number, height?: number): string | null {
    const h = height ?? 0;
    const w = width ?? 0;
    if (w >= 3840 || h >= 2160) return '4K';
    if (w >= 1920 || h >= 1080) return '1080p';
    if (w >= 1280 || h >= 720) return '720p';
    if (w > 0 || h > 0) return `${h}p`;
    return null;
  }

  // Playback timecode
  const currentTimeSecs = videoDuration > 0 ? (playheadPos / 100) * videoDuration : playheadPos / 100;
  const mins = Math.floor(currentTimeSecs / 60).toString().padStart(2, '0');
  const secs = Math.floor(currentTimeSecs % 60).toString().padStart(2, '0');
  const totalMins = Math.floor(videoDuration / 60).toString().padStart(2, '0');
  const totalSecs2 = Math.floor(videoDuration % 60).toString().padStart(2, '0');

  // ── Polling ──────────────────────────────────────────────────────────────
  const stopPolling = useCallback(() => {
    if (pollRef.current !== null) { clearInterval(pollRef.current); pollRef.current = null; }
  }, []);

  const startPolling = useCallback((id: string) => {
    stopPolling();
    let networkErrorCount = 0;
    pollRef.current = window.setInterval(async () => {
      try {
        const res = await apiStatus(id);
        networkErrorCount = 0;
        setPipelineStatus(res.status);
        setPipelineData(res.data);

        const pi = getPhaseInfo(res.status);
        if (pi && res.status !== 'completed' && res.status !== 'failed') {
          document.title = `${pi.pct}% — ${pi.label}`;
        }

        if (res.status === 'completed') {
          document.title = '100% — Complete!';
          stopPolling();

          // Send browser notification
          if ('Notification' in window && Notification.permission === 'granted') {
            new Notification('DirectorAI — Video Ready!', {
              body: 'Your video has been generated and is ready to view.',
              icon: '/favicon.svg',
            });
          }

          setTimeout(() => { document.title = defaultTitle.current; }, 2000);
          const projectData = res.data;
          const tClips: ClipData[] = [];
          let currentPx = 0;
          
          if (projectData?.beats) {
            projectData.beats.forEach((b: any, index: number) => {
              const durationSec = (b.end_time && b.start_time) ? (b.end_time - b.start_time) : 3.0;
              const widthPx = durationSec * 100;
              
              const selectedClip = projectData.selected_clips?.[b.id];
              const title = selectedClip?.title || b.narrative_text || b.visual_concept || 'Video Clip';
              
              tClips.push({
                id: selectedClip?.id || b.id || `beat-${index}`,
                trackId: 'v1',
                startPx: currentPx,
                widthPx: widthPx,
                title: title,
                type: 'video',
                source_name: selectedClip?.source_name,
                width: selectedClip?.width,
                height: selectedClip?.height,
                duration_seconds: selectedClip?.duration_seconds ?? durationSec,
              });
              currentPx += widthPx;
            });
            if (projectData.beats) {
              tClips.push({ id: 'a1', trackId: 'a1', startPx: 0, widthPx: currentPx, title: audioFile?.name ?? 'Voiceover', type: 'audio' });
            }
          } else {
            tClips.push({ id: 'v1-output', trackId: 'v1', startPx: 0, widthPx: 300, title: 'Output Video', type: 'video' });
          }
          setClips(tClips);
          setTimeout(() => setAppState('editor'), 600);
        } else if (res.status === 'failed') {
          document.title = 'Failed — DirectorAI';
          stopPolling();
          setTimeout(() => { document.title = defaultTitle.current; }, 3000);
          setPipelineError(res.data?.error ?? 'Unknown error');
        }
      } catch (err: any) {
        networkErrorCount++;
        if (networkErrorCount <= 2) console.error('Poll error:', err.message ?? err);
      }
    }, 2000);
  }, [stopPolling, audioFile]);

  useEffect(() => () => { stopPolling(); }, [stopPolling]);

  // ── SRT Parser ──────────────────────────────────────────────────────────
  const parseSrt = useCallback((srt: string) => {
    const entries: { start: number; end: number; text: string }[] = [];
    const blocks = srt.trim().split(/\n\s*\n/);
    for (const block of blocks) {
      const lines = block.trim().split('\n');
      if (lines.length < 2) continue;
      const timeMatch = lines[1]?.match(/(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})/);
      if (!timeMatch) continue;
      const start = +timeMatch[1] * 3600 + +timeMatch[2] * 60 + +timeMatch[3] + +timeMatch[4] / 1000;
      const end = +timeMatch[5] * 3600 + +timeMatch[6] * 60 + +timeMatch[7] + +timeMatch[8] / 1000;
      const text = lines.slice(2).join(' ').trim();
      if (text) entries.push({ start, end, text });
    }
    return entries;
  }, []);

  // ── Video Sync ──────────────────────────────────────────────────────────
  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;

    const onLoaded = () => setVideoDuration(v.duration);
    const onTimeUpdate = () => {
      if (isSeekingRef.current) return;
      const t = v.currentTime;
      const totalPx = videoDuration * 100;
      setPlayheadPos(totalPx > 0 ? (t / videoDuration) * 100 : 0);
      // Find current subtitle
      if (srtEntries.length > 0) {
        const entry = srtEntries.find(e => t >= e.start && t <= e.end);
        setCurrentSubtitle(entry?.text ?? '');
      }
    };

    v.addEventListener('loadedmetadata', onLoaded);
    v.addEventListener('timeupdate', onTimeUpdate);
    return () => {
      v.removeEventListener('loadedmetadata', onLoaded);
      v.removeEventListener('timeupdate', onTimeUpdate);
    };
  }, [videoDuration, srtEntries]);

  // Sync playhead to video when seeking via timeline
  useEffect(() => {
    const v = videoRef.current;
    if (!v || videoDuration <= 0) return;
    const targetTime = (playheadPos / 100) * videoDuration;
    if (Math.abs(v.currentTime - targetTime) > 0.5) {
      isSeekingRef.current = true;
      v.currentTime = targetTime;
      isSeekingRef.current = false;
      // Update subtitle on seek
      if (srtEntries.length > 0) {
        const entry = srtEntries.find(e => targetTime >= e.start && targetTime <= e.end);
        setCurrentSubtitle(entry?.text ?? '');
      }
    }
  }, [playheadPos, videoDuration, srtEntries]);

  // Fetch SRT on editor mount
  useEffect(() => {
    if (appState !== 'editor' || !projectId) return;
    fetch('/api/projects/' + projectId + '/srt')
      .then(r => r.ok ? r.text() : '')
      .then(srt => { if (srt) setSrtEntries(parseSrt(srt)); })
      .catch(() => {});
  }, [appState, projectId, parseSrt]);

  // ── Playback ─────────────────────────────────────────────────────────────
  const handlePlayPause = () => {
    const v = videoRef.current;
    if (isPlaying) {
      if (playIntervalRef.current !== null) clearInterval(playIntervalRef.current);
      playIntervalRef.current = null;
      setIsPlaying(false);
      v?.pause();
    } else {
      setIsPlaying(true);
      v?.play().catch(() => {});
    }
  };

  const _handleSkipBack = () => {
    setPlayheadPos(0);
    if (videoRef.current) videoRef.current.currentTime = 0;
  };

  // ── Submit ────────────────────────────────────────────────────────────────
  const handleSubmit = async () => {
    if (!script.trim() && !audioFile) {
      setFormError('Please provide a script or an audio file.');
      return;
    }
    setFormError(null);
    setAppState('processing');
    setPipelineStatus('initializing');
    setPipelineError(null);
    document.title = 'Starting — DirectorAI';

    // Request notification permission on first run
    if ('Notification' in window && Notification.permission === 'default') {
      Notification.requestPermission();
    }

    try {
      const { project_id } = await apiStartProject(script, audioFile ?? undefined);
      setProjectId(project_id);
      startPolling(project_id);
    } catch (err: any) {
      setPipelineError(err.message);
      setPipelineStatus('failed');
    }
  };

  const handleReset = () => {
    stopPolling();
    setAppState('setup');
    setProjectId(null);
    setPipelineStatus('idle');
    setPipelineData(undefined);
    setPipelineError(null);
    setClips([]);
    setPlayheadPos(0);
    setIsPlaying(false);
    setScript('');
    setAudioFile(null);
    setResumeCandidate(null);
    setShowResumeModal(false);
    document.title = defaultTitle.current;
  };

  // ── Audio file pick with resume check ────────────────────────────────────────
  const handleAudioFileChange = async (file: File | null) => {
    setAudioFile(file);
    if (!file) return;
    try {
      const result = await apiCheckAudio(file.name);
      if (result.found && result.project_id && result.status && result.data) {
        setResumeCandidate({ project_id: result.project_id, status: result.status, data: result.data });
        setShowResumeModal(true);
      }
    } catch {
      // Silently ignore — if the check fails just proceed normally
    }
  };

  // ── Continue previous session ─────────────────────────────────────────────────
  const handleContinueSession = () => {
    if (!resumeCandidate) return;
    setShowResumeModal(false);
    const { project_id, status, data } = resumeCandidate;
    setProjectId(project_id);
    setFormError(null);
    setPipelineError(null);

    // Restore script from stored data
    if (data?.script?.raw_text) {
      setScript(data.script.raw_text);
    }

    if (status === 'completed') {
      // Rebuild clip list from stored data and go straight to editor
      const tClips: ClipData[] = [];
      let currentPx = 0;
      if (data?.beats) {
        data.beats.forEach((b: any, index: number) => {
          const durationSec = (b.end_time && b.start_time) ? (b.end_time - b.start_time) : 3.0;
          const widthPx = durationSec * 100;
          const selectedClip = data.selected_clips?.[b.id];
          const title = selectedClip?.title || b.narrative_text || b.visual_concept || 'Video Clip';
          tClips.push({
            id: selectedClip?.id || b.id || `beat-${index}`,
            trackId: 'v1',
            startPx: currentPx,
            widthPx,
            title,
            type: 'video',
            source_name: selectedClip?.source_name,
            width: selectedClip?.width,
            height: selectedClip?.height,
            duration_seconds: selectedClip?.duration_seconds ?? durationSec,
          });
          currentPx += widthPx;
        });
        tClips.push({ id: 'a1', trackId: 'a1', startPx: 0, widthPx: currentPx, title: audioFile?.name ?? 'Voiceover', type: 'audio' });
      } else {
        tClips.push({ id: 'v1-output', trackId: 'v1', startPx: 0, widthPx: 300, title: 'Output Video', type: 'video' });
      }
      setPipelineStatus('completed');
      setPipelineData(data);
      setClips(tClips);
      setAppState('editor');
    } else {
      // Still processing — resume polling
      setPipelineStatus(status as PipelineStatus);
      setPipelineData(data);
      setAppState('processing');
      startPolling(project_id);
    }
  };

  // ── Dismiss modal, keep audio file, start fresh ───────────────────────────────
  const handleStartFresh = () => {
    setResumeCandidate(null);
    setShowResumeModal(false);
    // audioFile stays selected — user can now click Run Director AI normally
  };

  const _handleReplaceClip = async (beatId: string) => {
    if (!projectId) return;
    try {
      setPipelineStatus('searching');
      setAppState('processing');
      setPipelineError(null);
      const res = await fetch(`/api/projects/${projectId}/clips/${beatId}/replace`, { method: 'POST' });
      if (!res.ok) throw new Error('Failed to replace clip');
      startPolling(projectId);
    } catch (err: any) {
      setPipelineError(err.message);
      setAppState('editor');
    }
  };

  const handleReplaceAllMissing = async () => {
    if (!projectId) return;
    try {
      setPipelineStatus('searching');
      setAppState('processing');
      setPipelineError(null);
      const missing = pipelineData?.missing_clips ?? [];
      if (missing.length > 0) {
        await Promise.all(missing.map((m: any) =>
          fetch(`/api/projects/${projectId}/clips/${m.beat_id || m.id}/replace`, { method: 'POST' })
        ));
      }
      startPolling(projectId);
    } catch (err: any) {
      setPipelineError(err.message);
      setAppState('editor');
    }
  };

  // ── Derived ───────────────────────────────────────────────────────────────
  const phaseInfo = getPhaseInfo(pipelineStatus);
  const progressPct = pipelineStatus === 'failed' ? 0 : (phaseInfo?.pct ?? 0);
  const progressLabel = pipelineStatus === 'failed'
    ? 'Failed'
    : (phaseInfo?.label ?? pipelineStatus);

  const downloadFiles: DownloadFileProgress[] = (pipelineData?.download_progress ?? []).filter(
    f => f.status !== 'complete' && f.status !== 'cached'
  );

  // ─────────────────────────────────────────────────────────────────────────────
  // RENDER — ONBOARDING
  // ─────────────────────────────────────────────────────────────────────────────
  if (showOnboarding) {
    return (
      <Onboarding
        onComplete={() => { localStorage.setItem('directorai_onboarded', '1'); setShowOnboarding(false); }}
        onSkip={() => { localStorage.setItem('directorai_onboarded', '1'); setShowOnboarding(false); }}
      />
    );
  }

  // ─────────────────────────────────────────────────────────────────────────────
  // RENDER — SETUP SCREEN
  // ─────────────────────────────────────────────────────────────────────────────
  if (appState === 'setup') {
    return (
      <div style={{ display: 'flex', height: '100vh', width: '100vw', background: 'var(--bg-app)' }}>

        {/* ── Left Sidebar ─────────────────────────────────────────────── */}
        <div style={{
          width: '240px', flexShrink: 0, background: 'var(--bg-panel)',
          borderRight: '1px solid var(--border-subtle)',
          display: 'flex', flexDirection: 'column', padding: '20px 0',
          overflowY: 'auto',
        }}>
          {/* Logo */}
          <div style={{ padding: '0 20px', marginBottom: '28px', display: 'flex', alignItems: 'center', gap: '10px' }}>
            <div style={{
              width: '32px', height: '32px', borderRadius: '8px',
              background: 'linear-gradient(135deg, var(--accent-primary), #8b5cf6)',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
              <FileVideo size={16} color="white" />
            </div>
            <div>
              <div style={{ fontSize: '15px', fontWeight: 700, color: 'var(--text-primary)', lineHeight: 1.2 }}>DirectorAI</div>
              <div style={{ fontSize: '10px', color: 'var(--text-muted)', letterSpacing: '0.3px' }}>Documentary Automation</div>
            </div>
          </div>

          {/* Nav Items */}
          <nav style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: '2px', padding: '0 10px' }}>
            {[
              { icon: <LayoutDashboard size={16} />, label: 'New Project', active: true },
              { icon: <FileVideo size={16} />, label: 'Projects' },
              { icon: <Wand2 size={16} />, label: 'Templates' },
            ].map(item => (
              <div key={item.label} style={{
                display: 'flex', alignItems: 'center', gap: '10px',
                padding: '9px 12px', borderRadius: '8px', cursor: 'pointer',
                fontSize: '13px', fontWeight: item.active ? 600 : 400,
                color: item.active ? '#fff' : 'var(--text-secondary)',
                background: item.active ? 'linear-gradient(135deg, var(--accent-primary), #8b5cf6)' : 'transparent',
                border: item.active ? 'none' : '1px solid transparent',
                transition: 'all 0.12s',
              }}
              onMouseEnter={e => { if (!item.active) e.currentTarget.style.background = 'var(--bg-panel-hover)'; }}
              onMouseLeave={e => { if (!item.active) e.currentTarget.style.background = 'transparent'; }}
              >
                {item.icon}
                {item.label}
              </div>
            ))}
          </nav>

          {/* Bottom Card */}
          <div style={{
            margin: '0 12px', padding: '14px', borderRadius: '10px',
            background: 'var(--bg-app)', border: '1px solid var(--border-subtle)',
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px' }}>
              <Wand2 size={12} color="var(--accent-primary)" />
              <span style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-primary)' }}>Pro Plan</span>
            </div>
            <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>Unlimited projects & clips</div>
          </div>
        </div>

        {/* ── Main Content ─────────────────────────────────────────────── */}
        <div style={{ flex: 1, overflowY: 'auto', display: 'flex', flexDirection: 'column' }}>

          {/* Top Bar */}
          <div style={{
            height: '56px', borderBottom: '1px solid var(--border-subtle)',
            display: 'flex', alignItems: 'center', justifyContent: 'flex-end',
            padding: '0 28px', gap: '12px', flexShrink: 0,
          }}>
            <div style={{
              width: '34px', height: '34px', borderRadius: '50%',
              background: 'linear-gradient(135deg, var(--accent-primary), #8b5cf6)',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              fontSize: '13px', fontWeight: 700, color: 'white',
            }}>DA</div>
          </div>

          {/* Content Area */}
          <div style={{ flex: 1, padding: '36px 44px', maxWidth: '960px', margin: '0 auto', width: '100%' }}>

            {/* Hero Header */}
            <div style={{ marginBottom: '32px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '6px' }}>
                <Wand2 size={22} color="var(--accent-primary)" />
                <h1 style={{ fontSize: '26px', fontWeight: 700, color: 'var(--text-primary)' }}>Create New Project</h1>
              </div>
              <p style={{ fontSize: '14px', color: 'var(--text-secondary)', lineHeight: 1.6, maxWidth: '520px' }}>
                Let AI handle the planning, searching, and assembling so you can focus on creating amazing content.
              </p>
            </div>

            {/* Two-Column Input Area */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '20px', marginBottom: '24px' }}>

              {/* Left: Script / Narration */}
              <div style={{
                background: 'var(--bg-panel)', border: '1px solid var(--border-subtle)',
                borderRadius: '12px', padding: '20px', display: 'flex', flexDirection: 'column',
              }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px' }}>
                  <div style={{
                    width: '22px', height: '22px', borderRadius: '50%',
                    background: 'var(--accent-primary)', color: 'white',
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    fontSize: '11px', fontWeight: 700, flexShrink: 0,
                  }}>1</div>
                  <span style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text-primary)' }}>Script / Narration</span>
                </div>
                <p style={{ fontSize: '12px', color: 'var(--text-muted)', margin: '0 0 12px 30px', lineHeight: 1.5 }}>
                  Paste your script or narration. The AI will break it into scenes and find the best matching B-roll footage.
                </p>
                <textarea
                  value={script}
                  onChange={e => setScript(e.target.value)}
                  placeholder="Start typing or paste your script here..."
                  style={{
                    flex: 1, minHeight: '160px', background: 'var(--bg-app)',
                    border: '1px solid var(--border-subtle)', borderRadius: '8px',
                    padding: '12px', color: 'var(--text-primary)', resize: 'none',
                    fontFamily: 'inherit', fontSize: '13px', lineHeight: '1.6',
                    outline: 'none', boxSizing: 'border-box',
                    transition: 'border-color 0.15s',
                  }}
                  onFocus={e => { e.target.style.borderColor = 'var(--accent-primary)'; }}
                  onBlur={e => { e.target.style.borderColor = 'var(--border-subtle)'; }}
                />
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '8px' }}>
                  <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>{script.length} / 50,000</span>
                </div>
              </div>

              {/* Right: Voiceover Audio */}
              <div style={{
                background: 'var(--bg-panel)', border: '1px solid var(--border-subtle)',
                borderRadius: '12px', padding: '20px', display: 'flex', flexDirection: 'column',
              }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px' }}>
                  <div style={{
                    width: '22px', height: '22px', borderRadius: '50%',
                    background: 'var(--bg-panel-hover)', color: 'var(--text-secondary)',
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    fontSize: '11px', fontWeight: 700, flexShrink: 0,
                  }}>2</div>
                  <span style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text-primary)' }}>Voiceover Audio</span>
                  <span style={{ fontSize: '11px', color: 'var(--text-muted)', fontWeight: 400 }}>(Optional)</span>
                </div>
                <p style={{ fontSize: '12px', color: 'var(--text-muted)', margin: '0 0 12px 30px', lineHeight: 1.5 }}>
                  Upload your voiceover to sync with the video.
                </p>

                <input ref={fileInputRef} type="file" accept="audio/*" style={{ display: 'none' }}
                  onChange={e => handleAudioFileChange(e.target.files?.[0] ?? null)} />
                <div
                  onClick={() => fileInputRef.current?.click()}
                  style={{
                    flex: 1, minHeight: '160px',
                    border: '2px dashed ' + (audioFile ? 'var(--accent-primary)' : 'var(--border-strong)'),
                    borderRadius: '8px', display: 'flex', flexDirection: 'column',
                    alignItems: 'center', justifyContent: 'center', gap: '8px',
                    cursor: 'pointer', transition: 'all 0.15s',
                    background: audioFile ? 'rgba(59,130,246,0.06)' : 'transparent',
                  }}
                >
                  {audioFile ? (
                    <>
                      <Mic size={24} color="var(--accent-primary)" />
                      <span style={{ fontSize: '13px', color: 'var(--text-primary)', fontWeight: 500, textAlign: 'center', padding: '0 12px' }}>
                        {audioFile.name}
                      </span>
                      <button onClick={e => { e.stopPropagation(); setAudioFile(null); }}
                        style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-muted)', padding: '4px', fontSize: '11px' }}>
                        Remove
                      </button>
                    </>
                  ) : (
                    <>
                      <Upload size={24} color="var(--text-muted)" />
                      <span style={{ fontSize: '13px', color: 'var(--text-secondary)', fontWeight: 500 }}>Drag & drop your audio file here</span>
                      <span style={{ fontSize: '12px', color: 'var(--accent-primary)' }}>or click to browse</span>
                      <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>Supports: WAV, MP3, M4A, MP4</span>
                    </>
                  )}
                </div>
              </div>
            </div>

            {/* Error */}
            {formError && (
              <div style={{
                display: 'flex', alignItems: 'center', gap: '8px',
                color: 'var(--accent-danger)', fontSize: '13px',
                padding: '10px 14px', borderRadius: '8px',
                background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.2)',
                marginBottom: '16px',
              }}>
                <AlertCircle size={14} /> {formError}
              </div>
            )}

            {/* Bottom Action Bar */}
            <div style={{
              display: 'flex', alignItems: 'center', justifyContent: 'space-between',
              padding: '14px 20px', borderRadius: '12px',
              background: 'var(--bg-panel)', border: '1px solid var(--border-subtle)',
            }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                <Wand2 size={14} color="var(--accent-primary)" />
                <span style={{ fontSize: '12px', color: 'var(--text-secondary)', marginRight: '4px' }}>AI will automatically:</span>
                {['Analyze script', 'Create scenes', 'Find footage', 'Assemble video'].map(f => (
                  <span key={f} style={{
                    fontSize: '11px', color: 'var(--accent-success)',
                    display: 'flex', alignItems: 'center', gap: '4px',
                  }}>
                    <CheckCircle size={11} /> {f}
                  </span>
                ))}
              </div>
              <button
                onClick={handleSubmit}
                style={{
                  background: 'linear-gradient(135deg, var(--accent-primary), #8b5cf6)', color: 'white', border: 'none',
                  borderRadius: '8px', padding: '10px 22px', fontWeight: 600, fontSize: '13px',
                  cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '7px',
                  flexShrink: 0,
                }}
                className="button-press hover-transition"
              >
                <Wand2 size={14} />
                Create Project
                <ChevronRight size={14} />
              </button>
            </div>
          </div>
        </div>

        {/* ── Resume Modal ──────────────────────────────────────────────── */}
        {showResumeModal && resumeCandidate && (
          <div style={{
            position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.65)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            zIndex: 1000, backdropFilter: 'blur(4px)'
          }}>
            <div style={{
              width: '100%', maxWidth: '480px', margin: '0 24px',
              background: 'var(--bg-panel)', border: '1px solid var(--border-subtle)',
              borderRadius: '16px', overflow: 'hidden',
              boxShadow: '0 32px 96px rgba(0,0,0,0.6)'
            }}>
              {/* Modal header */}
              <div style={{ padding: '24px 28px 0', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '18px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '6px' }}>
                  <div style={{
                    width: '36px', height: '36px', borderRadius: '10px',
                    background: 'linear-gradient(135deg, rgba(59,130,246,0.2), rgba(99,102,241,0.2))',
                    border: '1px solid rgba(59,130,246,0.3)',
                    display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0
                  }}>
                    <Mic size={16} color="var(--accent-primary)" />
                  </div>
                  <h2 style={{ fontSize: '16px', fontWeight: 600, margin: 0 }}>Previous Session Found</h2>
                </div>
                <p style={{ fontSize: '13px', color: 'var(--text-secondary)', margin: 0, lineHeight: 1.6 }}>
                  We found a previous project that used&nbsp;
                  <span style={{ color: 'var(--text-primary)', fontWeight: 500 }}>"{audioFile?.name}"</span>.
                  Would you like to continue where you left off?
                </p>
              </div>

              {/* Session info */}
              <div style={{ padding: '16px 28px' }}>
                <div style={{
                  background: 'var(--bg-app)', borderRadius: '8px', padding: '12px 14px',
                  display: 'flex', alignItems: 'center', gap: '10px',
                  border: '1px solid var(--border-subtle)'
                }}>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: '11px', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.5px', marginBottom: '3px' }}>Last Status</div>
                    <div style={{
                      fontSize: '13px', fontWeight: 500,
                      color: resumeCandidate.status === 'completed' ? 'var(--accent-success)' : 'var(--accent-primary)',
                      display: 'flex', alignItems: 'center', gap: '6px'
                    }}>
                      {resumeCandidate.status === 'completed'
                        ? <><CheckCircle size={12} /> Completed — ready to view</>  
                        : <><Loader size={12} className="spin" /> {resumeCandidate.status}</>}
                    </div>
                  </div>
                  <div style={{ fontSize: '10px', color: 'var(--text-muted)', fontFamily: 'monospace', flexShrink: 0 }}>
                    {resumeCandidate.project_id.slice(0, 8)}
                  </div>
                </div>
              </div>

              {/* Actions */}
              <div style={{ padding: '0 28px 24px', display: 'flex', gap: '10px' }}>
                <button
                  onClick={handleStartFresh}
                  style={{
                    flex: 1, background: 'var(--bg-app)', border: '1px solid var(--border-strong)',
                    color: 'var(--text-secondary)', borderRadius: '8px', padding: '11px',
                    fontSize: '13px', fontWeight: 500, cursor: 'pointer'
                  }}
                  className="button-press hover-transition"
                >
                  Start Fresh
                </button>
                <button
                  onClick={handleContinueSession}
                  style={{
                    flex: 1, background: 'var(--accent-primary)', border: 'none',
                    color: 'white', borderRadius: '8px', padding: '11px',
                    fontSize: '13px', fontWeight: 600, cursor: 'pointer',
                    display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '7px'
                  }}
                  className="button-press hover-transition"
                >
                  <ChevronRight size={14} />
                  Continue Session
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    );
  }

  // ─────────────────────────────────────────────────────────────────────────────
  // RENDER — PROCESSING SCREEN
  // ───��─────────────────────────────────────────────────────────────────────────
  if (appState === 'processing') {
    const failed = pipelineStatus === 'failed';

    return (
      <div style={{ display: 'flex', height: '100vh', width: '100vw', background: 'var(--bg-app)' }}>

        {/* ── Left Panel: Progress + Downloads ─────────────────────────── */}
        <div style={{
          flex: 1, display: 'flex', flexDirection: 'column',
          borderRight: '1px solid var(--border-subtle)', overflow: 'hidden',
        }}>
          {/* Top Bar */}
          <div style={{
            height: '56px', borderBottom: '1px solid var(--border-subtle)',
            display: 'flex', alignItems: 'center', padding: '0 28px', gap: '12px', flexShrink: 0,
          }}>
            <div style={{
              width: '28px', height: '28px', borderRadius: '7px',
              background: 'linear-gradient(135deg, var(--accent-primary), #8b5cf6)',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
              <Wand2 size={14} color="white" />
            </div>
            <span style={{ fontSize: '15px', fontWeight: 600 }}>DirectorAI</span>
            <div style={{ marginLeft: 'auto' }}>
              <button onClick={handleReset} style={{
                background: 'none', border: '1px solid var(--border-strong)',
                color: 'var(--text-secondary)', borderRadius: '6px', padding: '5px 14px',
                fontSize: '12px', cursor: 'pointer',
              }} className="hover-transition">
                Cancel
              </button>
            </div>
          </div>

          {/* Content */}
          <div style={{ flex: 1, overflowY: 'auto', padding: '32px 36px' }}>
            {/* Header */}
            <div style={{ display: 'flex', alignItems: 'center', gap: '14px', marginBottom: '6px' }}>
              <div style={{
                width: '40px', height: '40px', borderRadius: '12px',
                background: 'linear-gradient(135deg, var(--accent-primary), #8b5cf6)',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
              }}>
                {failed
                  ? <AlertCircle size={18} color="var(--accent-danger)" />
                  : <Wand2 size={18} color="var(--accent-primary)" />
                }
              </div>
              <div>
                <h2 style={{ fontSize: '18px', fontWeight: 600 }}>
                  {failed ? 'Pipeline Failed' : 'AI Director is working...'}
                </h2>
                <p style={{ fontSize: '12px', color: 'var(--text-muted)', margin: 0 }}>
                  Please don't close this window. We'll notify you when it's done.
                </p>
              </div>
            </div>

            {/* Main Progress */}
            <div style={{ marginTop: '28px', marginBottom: '8px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
                <span style={{ fontSize: '14px', fontWeight: 600, color: failed ? 'var(--accent-danger)' : 'var(--text-primary)' }}>
                  {progressLabel}
                </span>
                <span style={{ fontSize: '14px', fontFamily: 'monospace', fontWeight: 600, color: failed ? 'var(--accent-danger)' : 'var(--accent-primary)' }}>
                  {progressPct}%
                </span>
              </div>
              <div style={{ height: '8px', background: 'var(--border-strong)', borderRadius: '4px', overflow: 'hidden' }}>
                <div style={{
                  height: '100%', width: progressPct + '%',
                  background: failed ? 'var(--accent-danger)' : 'linear-gradient(90deg, var(--accent-primary), #8b5cf6)',
                  borderRadius: '4px', transition: 'width 0.5s ease',
                }} />
              </div>
            </div>

            {/* Download file list */}
            {downloadFiles.length > 0 && (
              <div style={{ marginTop: '24px', display: 'flex', flexDirection: 'column', gap: '10px' }}>
                {downloadFiles.map(f => {
                  const pct = f.percent ?? 0;
                  const statusColors: Record<string, string> = {
                    downloading: 'var(--accent-primary)', complete: 'var(--accent-success)',
                    cached: 'var(--accent-success)', failed: 'var(--accent-danger)',
                    merging: '#d29922', pending: 'var(--text-muted)',
                  };
                  const color = statusColors[f.status] ?? 'var(--text-muted)';
                  return (
                    <div key={f.candidate_id} style={{
                      background: 'var(--bg-panel)', borderRadius: '10px',
                      border: '1px solid var(--border-subtle)', padding: '12px 14px',
                    }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '8px' }}>
                        {/* Thumbnail placeholder */}
                        <div style={{
                          width: '56px', height: '36px', borderRadius: '4px', flexShrink: 0,
                          background: 'linear-gradient(135deg, rgba(99,102,241,0.2), rgba(236,72,153,0.15))',
                          display: 'flex', alignItems: 'center', justifyContent: 'center',
                        }}>
                          <FileVideo size={14} color="rgba(255,255,255,0.3)" />
                        </div>
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2px' }}>
                            <span style={{
                              fontSize: '12px', fontWeight: 500, color: 'var(--text-primary)',
                              overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                            }}>
                              {(f.title ?? 'Clip').slice(0, 40)}
                            </span>
                            <span style={{
                              fontSize: '10px', fontWeight: 600, color,
                              background: color + '18', padding: '2px 8px', borderRadius: '10px',
                            }}>
                              {f.status}
                            </span>
                          </div>
                          <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                            {f.total_mb ? `${(f.total_mb * pct / 100).toFixed(1)} MB / ${f.total_mb.toFixed(1)} MB` : ''}
                          </div>
                        </div>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <div style={{ flex: 1, height: '4px', background: 'var(--border-strong)', borderRadius: '2px', overflow: 'hidden' }}>
                          <div style={{ width: pct + '%', height: '100%', background: color, borderRadius: '2px', transition: 'width 0.4s' }} />
                        </div>
                        <span style={{ fontSize: '11px', fontFamily: 'monospace', color: 'var(--text-secondary)', fontWeight: 500 }}>
                          {Math.round(pct)}%
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {/* Error */}
            {pipelineError && (
              <div style={{
                marginTop: '16px', background: 'rgba(239,68,68,0.08)',
                border: '1px solid rgba(239,68,68,0.2)', borderRadius: '8px',
                padding: '12px', fontSize: '13px', color: 'var(--accent-danger)',
              }}>
                {pipelineError}
              </div>
            )}

            {/* Missing clips re-search */}
            {!failed && (pipelineData?.missing_clips ?? []).length > 0 && (() => {
              const missing = pipelineData!.missing_clips!;
              return (
              <div style={{
                marginTop: '16px', background: 'rgba(251,191,36,0.08)',
                border: '1px solid rgba(251,191,36,0.2)', borderRadius: '8px',
                padding: '14px',
              }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '8px' }}>
                  <AlertCircle size={14} color="#fbbf24" />
                  <span style={{ fontSize: '13px', fontWeight: 500, color: 'var(--text-primary)' }}>
                    {missing.length} clip(s) could not be downloaded
                  </span>
                </div>
                <div style={{ fontSize: '11px', color: 'var(--text-muted)', marginBottom: '10px' }}>
                  {missing.slice(0, 3).map((m: any) => m.visual_concept || m.title || 'Unknown').join(', ')}
                  {missing.length > 3 && ` +${missing.length - 3} more`}
                </div>
                <button onClick={handleReplaceAllMissing} style={{
                  background: 'linear-gradient(135deg, #fbbf24, #f59e0b)', color: '#000', border: 'none',
                  borderRadius: '6px', padding: '8px 16px', fontSize: '12px', fontWeight: 600,
                  cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '6px',
                }} className="button-press hover-transition">
                  <Search size={13} />
                  Re-search for Missing Clips
                </button>
              </div>
              );
            })()}

            {failed && (
              <button onClick={handleReset} style={{
                marginTop: '16px', width: '100%',
                background: 'var(--bg-panel-hover)', border: '1px solid var(--border-strong)',
                color: 'var(--text-primary)', borderRadius: '8px', padding: '10px',
                fontWeight: 500, cursor: 'pointer', fontSize: '13px',
              }} className="button-press">
                ← Start Over
              </button>
            )}
          </div>
        </div>

        {/* ── Right Panel: Phase Timeline ──────────────────────────────── */}
        <div style={{
          width: '340px', flexShrink: 0, overflowY: 'auto',
          padding: '28px 24px', background: 'var(--bg-panel)',
        }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0' }}>
            {PHASES.filter(p => p.key !== 'completed').map((p, idx) => {
              const keys = Array.isArray(p.key) ? p.key : [p.key];
              const done = progressPct > p.pct || (progressPct === p.pct && !keys.includes(pipelineStatus as PipelineStatus));
              const active = keys.includes(pipelineStatus as PipelineStatus);
              const isLast = idx === PHASES.filter(pp => pp.key !== 'completed').length - 1;

              return (
                <div key={p.label} style={{ display: 'flex', gap: '12px' }}>
                  {/* Timeline line + dot */}
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', width: '20px', flexShrink: 0 }}>
                    <div style={{
                      width: '18px', height: '18px', borderRadius: '50%', flexShrink: 0,
                      display: 'flex', alignItems: 'center', justifyContent: 'center',
                      background: done ? 'linear-gradient(135deg, var(--accent-primary), #8b5cf6)' : active ? 'var(--bg-app)' : 'transparent',
                      border: done ? 'none' : active ? '2px solid var(--accent-primary)' : '2px solid var(--border-strong)',
                    }}>
                      {done && <CheckCircle size={10} color="white" />}
                      {active && <div style={{ width: '6px', height: '6px', borderRadius: '50%', background: 'var(--accent-primary)' }} />}
                    </div>
                    {!isLast && (
                      <div style={{
                        width: '2px', flex: 1, minHeight: '20px',
                        background: done ? 'var(--accent-primary)' : 'var(--border-strong)',
                        opacity: done ? 0.4 : 0.3,
                      }} />
                    )}
                  </div>

                  {/* Content */}
                  <div style={{ paddingBottom: isLast ? 0 : '16px', flex: 1 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: '2px' }}>
                      <span style={{
                        fontSize: '13px', fontWeight: active ? 600 : 500,
                        color: done || active ? 'var(--text-primary)' : 'var(--text-muted)',
                      }}>
                        {p.label}
                      </span>
                      <span style={{
                        fontSize: '11px', fontFamily: 'monospace',
                        color: active ? 'var(--accent-primary)' : done ? 'var(--accent-success)' : 'var(--text-muted)',
                        fontWeight: active ? 600 : 400,
                      }}>
                        {active ? `${progressPct}%` : done ? '✓' : 'Pending'}
                      </span>
                    </div>
                    <p style={{
                      fontSize: '11px', color: 'var(--text-muted)', margin: 0, lineHeight: 1.4,
                      opacity: done || active ? 1 : 0.5,
                    }}>
                      {p.desc}
                    </p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    );
  }

  // ─────────────────────────────────────────────────────────────────────────────
  // RENDER — EDITOR
  // ─────────────────────────────────────────────────────────────────────────────
  const videoClips = clips.filter(c => c.type === 'video');
  const audioClips = clips.filter(c => c.type === 'audio');

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', width: '100vw', overflow: 'hidden', background: '#0a0a0c' }}>

      {/* ── Top Bar ──────────────────────────────────────────────────── */}
      <div style={{
        height: '48px', borderBottom: '1px solid var(--border-subtle)',
        display: 'flex', alignItems: 'center', padding: '0 16px',
        justifyContent: 'space-between', flexShrink: 0, background: 'var(--bg-panel)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <div style={{
            width: '28px', height: '28px', borderRadius: '7px',
            background: 'linear-gradient(135deg, var(--accent-primary), #8b5cf6)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}>
            <FileVideo size={14} color="white" />
          </div>
          <span style={{ fontSize: '14px', fontWeight: 700 }}>DirectorAI</span>
          {projectId && (
            <>
              <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Project:</span>
              <span style={{ fontSize: '12px', color: 'var(--text-secondary)', fontWeight: 500 }}>Ocean Documentary</span>
              <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>Autosaved 2m ago</span>
            </>
          )}
        </div>
        <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
          <button style={{ background: 'none', border: 'none', color: 'var(--text-secondary)', padding: '6px', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '4px', fontSize: '12px' }} className="hover-transition">
            <Undo2 size={14} /> Undo
          </button>
          <button style={{ background: 'none', border: 'none', color: 'var(--text-secondary)', padding: '6px', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '4px', fontSize: '12px' }} className="hover-transition">
            <Redo2 size={14} /> Redo
          </button>
          <div style={{ width: '1px', height: '20px', background: 'var(--border-strong)', margin: '0 4px' }} />
          <button style={{ background: 'none', border: 'none', color: 'var(--text-secondary)', padding: '6px', cursor: 'pointer' }} className="hover-transition">
            <HelpCircle size={16} />
          </button>
          <button onClick={handleReset} style={{
            background: 'var(--bg-app)', border: '1px solid var(--border-strong)',
            padding: '6px 14px', borderRadius: '6px', color: 'var(--text-secondary)',
            fontSize: '12px', cursor: 'pointer', fontWeight: 500,
          }} className="hover-transition">
            New Project
          </button>
          {projectId && (
            <a href={'/api/projects/' + projectId + '/video'} download style={{ textDecoration: 'none' }}>
              <button style={{
                background: 'linear-gradient(135deg, var(--accent-primary), #8b5cf6)', color: 'white', border: 'none',
                padding: '6px 16px', borderRadius: '6px', fontWeight: 600, fontSize: '12px',
                cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '6px',
              }} className="button-press hover-transition">
                <Download size={13} />
                Export Video
                <ChevronDown size={12} />
              </button>
            </a>
          )}
        </div>
      </div>

      {/* ── Main Workspace ───────────────────────────────────────────── */}
      <div style={{ display: 'flex', flex: 1, overflow: 'hidden' }}>

        {/* ── Icon Sidebar ──────────────────────────────────────────── */}
        <div style={{
          width: '56px', flexShrink: 0, background: 'var(--bg-panel)',
          borderRight: '1px solid var(--border-subtle)',
          display: 'flex', flexDirection: 'column', alignItems: 'center',
          padding: '12px 0', gap: '4px',
        }}>
          {[
            { icon: <LayoutDashboard size={18} />, label: 'Media Pool', key: 'media' },
            { icon: <FileVideo size={18} />, label: 'Script', key: 'script' },
            { icon: <Wand2 size={18} />, label: 'AI Director', key: 'ai' },
            { icon: <Music size={18} />, label: 'Audio', key: 'audio' },
            { icon: <Type size={18} />, label: 'Text', key: 'text' },
            { icon: <Layers size={18} />, label: 'Transitions', key: 'transitions' },
            { icon: <Sparkles size={18} />, label: 'Effects', key: 'effects' },
            { icon: <Film size={18} />, label: 'Brand Kit', key: 'brand' },
            { icon: <Settings size={18} />, label: 'Settings', key: 'settings' },
          ].map(item => (
            <div key={item.key} onClick={() => setSidebarTab(item.key as any)} title={item.label} style={{
              width: '40px', height: '40px', borderRadius: '8px',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              cursor: 'pointer', color: sidebarTab === item.key ? '#fff' : 'var(--text-muted)',
              background: sidebarTab === item.key ? 'linear-gradient(135deg, var(--accent-primary), #8b5cf6)' : 'transparent',
              transition: 'all 0.12s',
            }}
            onMouseEnter={e => { if (sidebarTab !== item.key) e.currentTarget.style.color = 'var(--text-secondary)'; }}
            onMouseLeave={e => { if (sidebarTab !== item.key) e.currentTarget.style.color = 'var(--text-muted)'; }}
            >
              {item.icon}
            </div>
          ))}
          <div style={{ flex: 1 }} />
          <div title="Help" style={{
            width: '40px', height: '40px', borderRadius: '8px',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            cursor: 'pointer', color: 'var(--text-muted)',
          }}>
            <HelpCircle size={18} />
          </div>
        </div>

        {/* ── Content Panel (Media Pool) ─────────────────────────────── */}
        <div style={{
          width: '320px', flexShrink: 0, background: 'var(--bg-panel)',
          borderRight: '1px solid var(--border-subtle)',
          display: 'flex', flexDirection: 'column', overflow: 'hidden',
        }}>
          {/* Panel Header */}
          <div style={{ padding: '14px 16px 0' }}>
            <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text-primary)', marginBottom: '12px' }}>Media Pool</div>
            {/* Search */}
            <div style={{
              display: 'flex', alignItems: 'center', gap: '8px',
              background: 'var(--bg-app)', border: '1px solid var(--border-subtle)',
              borderRadius: '8px', padding: '8px 10px', marginBottom: '12px',
            }}>
              <Search size={14} color="var(--text-muted)" />
              <input
                type="text" placeholder="Search clips..."
                style={{
                  flex: 1, background: 'none', border: 'none', outline: 'none',
                  color: 'var(--text-primary)', fontSize: '12px', fontFamily: 'inherit',
                }}
              />
            </div>
            {/* Filter Tabs */}
            <div style={{ display: 'flex', gap: '4px', marginBottom: '12px' }}>
              {['All', 'Video', 'Audio', 'Images'].map(tab => (
                <button key={tab} style={{
                  padding: '5px 12px', borderRadius: '6px', fontSize: '11px', fontWeight: 500,
                  border: 'none', cursor: 'pointer',
                  background: tab === 'All' ? 'var(--accent-primary)' : 'var(--bg-app)',
                  color: tab === 'All' ? 'white' : 'var(--text-secondary)',
                }} className="hover-transition">
                  {tab}
                </button>
              ))}
            </div>
          </div>

          {/* Clips Grid */}
          <div style={{ flex: 1, overflowY: 'auto', padding: '0 12px 12px' }}>
            {videoClips.length > 0 && (
              <div style={{ marginBottom: '16px' }}>
                <div style={{
                  fontSize: '10px', fontWeight: 700, textTransform: 'uppercase',
                  letterSpacing: '0.06em', color: 'var(--text-muted)',
                  marginBottom: '8px', display: 'flex', justifyContent: 'space-between',
                }}>
                  <span>VIDEOS ({videoClips.length})</span>
                  <span style={{ cursor: 'pointer' }}>▾</span>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '6px' }}>
                  {videoClips.map(clip => (
                    <div key={clip.id} style={{
                      background: 'var(--bg-app)', borderRadius: '6px', overflow: 'hidden',
                      border: '1px solid var(--border-subtle)', cursor: 'pointer',
                      transition: 'border-color 0.12s',
                    }}
                    onMouseEnter={e => e.currentTarget.style.borderColor = 'var(--accent-primary)'}
                    onMouseLeave={e => e.currentTarget.style.borderColor = 'var(--border-subtle)'}
                    >
                      <div style={{ aspectRatio: '16/9', background: 'var(--bg-track)', position: 'relative' }}>
                        <div style={{
                          position: 'absolute', bottom: '4px', left: '4px',
                          background: 'rgba(0,0,0,0.7)', color: '#fff',
                          fontSize: '9px', fontWeight: 600, padding: '1px 4px', borderRadius: '3px',
                        }}>
                          {formatDuration(clip.duration_seconds ?? clip.widthPx / 100)}
                        </div>
                        <div style={{
                          position: 'absolute', bottom: '4px', right: '4px',
                          background: 'rgba(0,0,0,0.7)', color: '#b3c6ff',
                          fontSize: '9px', fontWeight: 600, padding: '1px 4px', borderRadius: '3px',
                        }}>
                          {getResolutionLabel(clip.width, clip.height)}
                        </div>
                      </div>
                      <div style={{ padding: '5px 6px' }}>
                        <div style={{ fontSize: '10px', color: 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', marginBottom: '3px' }}>
                          {clip.title?.slice(0, 24) || 'Untitled'}
                        </div>
                        <div style={{
                          fontSize: '8px', fontWeight: 700, color: '#fff',
                          background: SOURCE_COLORS[clip.source_name ?? '']?.bg ?? 'var(--bg-track)',
                          padding: '1px 5px', borderRadius: '8px', display: 'inline-block',
                          textTransform: 'uppercase', letterSpacing: '0.03em',
                        }}>
                          {SOURCE_COLORS[clip.source_name ?? '']?.label ?? clip.source_name ?? 'Unknown'}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {audioClips.length > 0 && (
              <div>
                <div style={{
                  fontSize: '10px', fontWeight: 700, textTransform: 'uppercase',
                  letterSpacing: '0.06em', color: 'var(--text-muted)',
                  marginBottom: '8px', display: 'flex', justifyContent: 'space-between',
                }}>
                  <span>AUDIOS ({audioClips.length})</span>
                  <span style={{ cursor: 'pointer' }}>▾</span>
                </div>
                {audioClips.map(clip => (
                  <div key={clip.id} style={{
                    display: 'flex', alignItems: 'center', gap: '10px',
                    background: 'var(--bg-app)', borderRadius: '6px', padding: '8px 10px',
                    border: '1px solid var(--border-subtle)', marginBottom: '4px',
                  }}>
                    <div style={{
                      width: '28px', height: '28px', borderRadius: '6px',
                      background: 'linear-gradient(135deg, rgba(34,197,94,0.2), rgba(59,130,246,0.15))',
                      display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
                    }}>
                      <Music size={12} color="var(--accent-success)" />
                    </div>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: '11px', color: 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {clip.title || 'Audio'}
                      </div>
                      <div style={{ fontSize: '10px', color: 'var(--text-muted)' }}>
                        {formatDuration(clip.duration_seconds ?? clip.widthPx / 100)}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {clips.length === 0 && (
              <div style={{ padding: '32px 16px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '12px' }}>
                No clips yet.<br />Run the AI Director to populate.
              </div>
            )}
          </div>
        </div>

        {/* ── Player Area ────────────────────────────────────────────── */}
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
          {/* Video Monitor */}
          <div style={{
            flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center',
            background: '#000', position: 'relative', minHeight: 0,
          }}>
            {projectId ? (
              <video
                ref={videoRef}
                src={'/api/projects/' + projectId + '/video'}
                style={{ width: '100%', height: '100%', objectFit: 'contain' }}
                controls={false}
              />
            ) : (
              <div style={{ color: 'var(--text-muted)', fontSize: '14px' }}>No media loaded</div>
            )}
            {/* Subtitle overlay */}
            {currentSubtitle && (
              <div style={{
                position: 'absolute', bottom: '40px', left: '50%', transform: 'translateX(-50%)',
                background: 'rgba(0,0,0,0.75)', color: 'white', padding: '6px 16px',
                borderRadius: '6px', fontSize: '14px', fontWeight: 500,
                pointerEvents: 'none', maxWidth: '80%', textAlign: 'center',
                lineHeight: 1.4, letterSpacing: '0.2px',
              }}>
                {currentSubtitle}
              </div>
            )}
          </div>

          {/* Player Controls Bar */}
          <div style={{
            height: '48px', background: 'var(--bg-panel)',
            borderTop: '1px solid var(--border-subtle)',
            display: 'flex', alignItems: 'center', padding: '0 16px', gap: '12px',
          }}>
            <SkipBack size={16} color="var(--text-secondary)" style={{ cursor: 'pointer' }}
              onClick={() => { setPlayheadPos(0); if (videoRef.current) videoRef.current.currentTime = 0; }}
            />
            <div style={{ width: '80px', height: '3px', background: 'var(--border-strong)', borderRadius: '2px', position: 'relative' }}>
              <div style={{ width: '45%', height: '100%', background: 'var(--accent-primary)', borderRadius: '2px' }} />
            </div>
            <span style={{ fontSize: '10px', color: 'var(--text-muted)', fontFamily: 'monospace' }}>0:06</span>
            <div style={{ width: '1px', height: '16px', background: 'var(--border-strong)', margin: '0 4px' }} />
            <button onClick={handlePlayPause} style={{
              background: 'linear-gradient(135deg, var(--accent-primary), #8b5cf6)', border: 'none', borderRadius: '50%',
              width: '32px', height: '32px', cursor: 'pointer',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }} className="button-press">
              {isPlaying ? <Pause size={14} color="white" /> : <Play size={14} color="white" style={{ marginLeft: '2px' }} />}
            </button>
            <SkipForward size={16} color="var(--text-secondary)" style={{ cursor: 'pointer' }}
              onClick={() => { const end = 100; setPlayheadPos(end); if (videoRef.current) videoRef.current.currentTime = videoDuration; }}
            />
            <span style={{ fontSize: '11px', color: 'var(--text-secondary)', fontFamily: 'monospace', marginLeft: '4px' }}>
              {`00:${mins}:${secs}`} / {videoDuration > 0 ? `00:${totalMins}:${totalSecs2}` : '--:--'}
            </span>
            <div style={{ flex: 1 }} />
            <Volume2 size={14} color="var(--text-muted)" />
            <div style={{ width: '60px', height: '3px', background: 'var(--border-strong)', borderRadius: '2px' }}>
              <div style={{ width: '70%', height: '100%', background: 'var(--accent-primary)', borderRadius: '2px' }} />
            </div>
            <Settings size={14} color="var(--text-muted)" style={{ cursor: 'pointer' }} />
          </div>
        </div>
      </div>

      {/* ── Timeline ─────────────────────────────────────────────────── */}
      <div style={{
        borderTop: '1px solid var(--border-subtle)',
        background: 'var(--bg-panel)', display: 'flex', flexDirection: 'column',
        height: '280px', flexShrink: 0,
      }}>
        {/* Timeline Toolbar */}
        <div style={{
          height: '36px', borderBottom: '1px solid var(--border-subtle)',
          display: 'flex', alignItems: 'center', padding: '0 16px', gap: '16px',
          background: 'var(--bg-panel-hover)',
        }}>
          <span style={{ fontSize: '12px', fontFamily: 'monospace', color: 'var(--text-secondary)', fontWeight: 500 }}>
            {'00:' + mins + ':' + secs + ':00'}
          </span>
          <div style={{ width: '1px', height: '14px', background: 'var(--border-strong)' }} />
          {[
            { icon: <Scissors size={13} />, label: 'Split' },
            { icon: <Trash2 size={13} />, label: 'Delete' },
            { icon: <Clock size={13} />, label: 'Trim' },
            { icon: <SlidersHorizontal size={13} />, label: 'Speed' },
          ].map(btn => (
            <button key={btn.label} style={{
              display: 'flex', alignItems: 'center', gap: '4px',
              background: 'none', border: 'none', color: 'var(--text-muted)',
              fontSize: '11px', cursor: 'pointer', padding: '4px 6px', borderRadius: '4px',
            }} className="hover-transition">
              {btn.icon} {btn.label}
            </button>
          ))}
          <div style={{ flex: 1 }} />
          <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>Zoom</span>
          <div style={{ width: '80px', height: '3px', background: 'var(--border-strong)', borderRadius: '2px' }}>
            <div style={{ width: '50%', height: '100%', background: 'var(--accent-primary)', borderRadius: '2px' }} />
          </div>
        </div>

        {/* Timeline Tracks */}
        <div style={{ flex: 1, display: 'flex', overflow: 'hidden' }}>
          {/* Track Headers */}
          <div style={{
            width: '100px', flexShrink: 0, borderRight: '1px solid var(--border-subtle)',
            display: 'flex', flexDirection: 'column',
          }}>
            <div style={{ height: '24px', borderBottom: '1px solid var(--border-subtle)' }} />
            <div style={{
              height: '80px', borderBottom: '1px solid var(--border-subtle)',
              display: 'flex', alignItems: 'center', padding: '0 10px', gap: '8px',
            }}>
              <div style={{ width: '8px', height: '8px', borderRadius: '2px', background: 'var(--track-video)' }} />
              <div>
                <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-secondary)' }}>V1</div>
                <div style={{ fontSize: '9px', color: 'var(--text-muted)' }}>Video Track</div>
              </div>
            </div>
            <div style={{
              height: '60px', display: 'flex', alignItems: 'center', padding: '0 10px', gap: '8px',
            }}>
              <div style={{ width: '8px', height: '8px', borderRadius: '2px', background: 'var(--track-audio)' }} />
              <div>
                <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-secondary)' }}>A1</div>
                <div style={{ fontSize: '9px', color: 'var(--text-muted)' }}>Audio Track</div>
              </div>
            </div>
          </div>

          {/* Track Canvas */}
          <div style={{ flex: 1, position: 'relative', overflowX: 'auto', overflowY: 'hidden', background: 'var(--bg-track)' }}>
            <Ruler onSeek={setPlayheadPos} />
            <Playhead position={playheadPos} onPositionChange={setPlayheadPos} />
            <div style={{ position: 'relative', minWidth: '3000px', height: 'calc(100% - 24px)' }}>
              <Track track={{ id: 'v1', type: 'video', name: 'V1' }} clips={videoClips} onClipMove={(id, px) => setClips(prev => prev.map(c => c.id === id ? { ...c, startPx: Math.max(0, px) } : c))} onClipResize={(id, w, left, dx) => setClips(prev => prev.map(c => c.id === id ? { ...c, ...(left ? { startPx: Math.max(0, c.startPx + dx), widthPx: Math.max(20, c.widthPx - dx) } : { widthPx: Math.max(20, w) }) } : c))} />
              <Track track={{ id: 'a1', type: 'audio', name: 'A1' }} clips={audioClips} onClipMove={(id, px) => setClips(prev => prev.map(c => c.id === id ? { ...c, startPx: Math.max(0, px) } : c))} onClipResize={(id, w, left, dx) => setClips(prev => prev.map(c => c.id === id ? { ...c, ...(left ? { startPx: Math.max(0, c.startPx + dx), widthPx: Math.max(20, c.widthPx - dx) } : { widthPx: Math.max(20, w) }) } : c))} />
            </div>
          </div>
        </div>

        {/* Notes Bar */}
        <div style={{
          height: '32px', borderTop: '1px solid var(--border-subtle)',
          display: 'flex', alignItems: 'center', padding: '0 16px', gap: '8px',
        }}>
          <FileVideo size={12} color="var(--text-muted)" />
          <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>Notes</span>
        </div>
      </div>

      <style>{`
        @keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
        .media-card:hover { border-color: var(--accent-primary) !important; }
      `}</style>
    </div>
  );
}
