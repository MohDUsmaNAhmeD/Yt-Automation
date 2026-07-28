import React, { useRef, useEffect } from 'react';
import { Play, Pause, SkipBack, SkipForward, Volume2 } from 'lucide-react';
import type { ClipData } from '../types';

interface PlayerProps {
  playheadPos: number;
  clips: ClipData[];
  projectId: string | null;
  isPlaying: boolean;
  onPlayPause: () => void;
  onSkipBack: () => void;
}

export default function Player({ playheadPos, clips, projectId, isPlaying, onPlayPause, onSkipBack }: PlayerProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const totalSecs = playheadPos / 100;
  const mins = Math.floor(totalSecs / 60).toString().padStart(2, '0');
  const secs = Math.floor(totalSecs % 60).toString().padStart(2, '0');

  const currentVideoClip = clips.find(c =>
    c.type === 'video' &&
    playheadPos >= c.startPx &&
    playheadPos <= c.startPx + c.widthPx
  );

  useEffect(() => {
    if (videoRef.current) {
      if (isPlaying) {
        videoRef.current.play().catch(e => console.error("Video playback failed:", e));
      } else {
        videoRef.current.pause();
      }
    }
  }, [isPlaying]);

  // Sync video time when scrubbing (when NOT playing, or if it drifts significantly)
  useEffect(() => {
    if (videoRef.current && !isPlaying) {
      videoRef.current.currentTime = playheadPos / 100;
    }
  }, [playheadPos, isPlaying]);


  return (
    <div style={{
      flex: 1,
      display: 'flex',
      flexDirection: 'column',
      background: 'var(--bg-app)',
      alignItems: 'center',
      justifyContent: 'center',
      padding: '20px',
      gap: '16px'
    }}>
      {/* Monitor */}
      <div style={{
        width: '100%',
        maxWidth: '720px',
        aspectRatio: '16/9',
        background: '#000',
        borderRadius: '8px',
        border: '1px solid var(--border-strong)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        position: 'relative',
        overflow: 'hidden',
        boxShadow: '0 8px 32px rgba(0,0,0,0.6)'
      }}>
        {projectId ? (
          <video
            ref={videoRef}
            id="main-preview-video"
            src={'/api/projects/' + projectId + '/video'}
            style={{ width: '100%', height: '100%', objectFit: 'contain' }}
            controls={false}
          />
        ) : currentVideoClip ? (
          <div style={{ textAlign: 'center', color: 'var(--text-secondary)', fontSize: '13px' }}>
            <div style={{ marginBottom: '6px', opacity: 0.5 }}>▶</div>
            <div>{currentVideoClip.title}</div>
          </div>
        ) : (
          <div style={{ color: 'var(--text-muted)', fontSize: '13px' }}>No media</div>
        )}
      </div>

      {/* Controls row */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
        <button onClick={onSkipBack} style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-secondary)', padding: '6px' }} className="hover-transition">
          <SkipBack size={18} />
        </button>
        <button
          onClick={onPlayPause}
          style={{ background: 'var(--accent-primary)', border: 'none', borderRadius: '50%', padding: '10px 11px', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
          className="button-press"
        >
          {isPlaying ? <Pause size={18} color="white" /> : <Play size={18} color="white" style={{ marginLeft: '2px' }} />}
        </button>
        <button style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-secondary)', padding: '6px' }} className="hover-transition">
          <SkipForward size={18} />
        </button>
        <span style={{ fontFamily: 'monospace', fontSize: '12px', color: 'var(--text-secondary)', marginLeft: '8px' }}>
          {'00:' + mins + ':' + secs}
        </span>
        <Volume2 size={16} color="var(--text-muted)" style={{ marginLeft: '8px' }} />
      </div>
    </div>
  );
}
