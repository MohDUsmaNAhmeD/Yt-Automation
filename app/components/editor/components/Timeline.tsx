import React from 'react';
import type { ClipData, TrackData } from '../types';
import Track from './Track';
import Playhead from './Playhead';
import Ruler from './Ruler';

export interface TimelineProps {
  playheadPos: number;
  setPlayheadPos: (pos: number) => void;
  clips: ClipData[];
  setClips: React.Dispatch<React.SetStateAction<ClipData[]>>;
}

export default function Timeline({ playheadPos, setPlayheadPos, clips, setClips }: TimelineProps) {

  const tracks: TrackData[] = [
    { id: 'v1', type: 'video', name: 'V1' },
    { id: 'a1', type: 'audio', name: 'A1' },
  ];

  const handleClipMove = (id: string, newStartPx: number) => {
    setClips(prev => prev.map(c => c.id === id ? { ...c, startPx: Math.max(0, newStartPx) } : c));
  };

  const handleClipResize = (id: string, newWidthPx: number, isLeftEdge: boolean, deltaX: number) => {
    setClips(prev => prev.map(c => {
      if (c.id === id) {
        if (isLeftEdge) {
          const newStart = Math.max(0, c.startPx + deltaX);
          const newWidth = Math.max(20, c.widthPx - deltaX);
          return { ...c, startPx: newStart, widthPx: newWidth };
        } else {
          return { ...c, widthPx: Math.max(20, newWidthPx) };
        }
      }
      return c;
    }));
  };

  // Timecode from playhead position (assume 100px = 1s)
  const totalSecs = Math.floor(playheadPos / 100);
  const mins = Math.floor(totalSecs / 60).toString().padStart(2, '0');
  const secs = (totalSecs % 60).toString().padStart(2, '0');
  const timecode = '00:' + mins + ':' + secs + ':00';

  return (
    <div style={{
      height: '35vh',
      minHeight: '240px',
      borderTop: '1px solid var(--border-subtle)',
      background: 'var(--bg-panel)',
      display: 'flex',
      flexDirection: 'column'
    }}>
      {/* Header */}
      <div style={{
        height: 'var(--timeline-header-height)',
        borderBottom: '1px solid var(--border-subtle)',
        display: 'flex',
        alignItems: 'center',
        padding: '0 16px',
        background: 'var(--bg-panel-hover)',
        gap: '24px'
      }}>
        <span style={{ fontSize: '12px', color: 'var(--text-secondary)', fontFamily: 'monospace' }}>{timecode}</span>
        <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>100px = 1s</span>
      </div>

      <div style={{ flex: 1, display: 'flex', overflow: 'hidden' }}>
        {/* Track Headers */}
        <div style={{
          width: 'var(--track-header-width)',
          borderRight: '1px solid var(--border-subtle)',
          background: 'var(--bg-panel)',
          display: 'flex',
          flexDirection: 'column',
          flexShrink: 0
        }}>
          <div style={{ height: '24px', borderBottom: '1px solid var(--border-subtle)' }} />
          {tracks.map(t => (
            <div key={t.id} style={{
              height: 'var(--track-height)',
              borderBottom: '1px solid var(--border-subtle)',
              display: 'flex',
              alignItems: 'center',
              padding: '0 12px',
              gap: '8px'
            }}>
              <div style={{
                width: '8px', height: '8px', borderRadius: '2px',
                background: t.type === 'video' ? 'var(--track-video)' : 'var(--track-audio)',
                border: '1px solid rgba(255,255,255,0.2)'
              }} />
              <span style={{ fontSize: '12px', color: 'var(--text-secondary)', fontWeight: 500 }}>{t.name}</span>
            </div>
          ))}
        </div>

        {/* Track Canvas */}
        <div style={{
          flex: 1,
          position: 'relative',
          overflowX: 'auto',
          overflowY: 'hidden',
          background: 'var(--bg-track)'
        }}>
          <Ruler onSeek={setPlayheadPos} />
          <Playhead position={playheadPos} onPositionChange={setPlayheadPos} />
          <div style={{ position: 'relative', minWidth: '3000px', height: 'calc(100% - 24px)' }}>
            {tracks.map(t => (
              <Track
                key={t.id}
                track={t}
                clips={clips.filter(c => c.trackId === t.id)}
                onClipMove={handleClipMove}
                onClipResize={handleClipResize}
              />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
