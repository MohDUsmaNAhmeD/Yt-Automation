import React, { useState } from 'react';
import type { ClipData } from '../types';
import { RefreshCw, Music, AlertCircle } from 'lucide-react';

interface MediaPoolProps {
  clips: ClipData[];
  projectId: string | null;
  onReplaceClip?: (beatId: string) => void;
}

// Source badge colour mapping
const SOURCE_COLORS: Record<string, { bg: string; text: string; label: string }> = {
  pexels:           { bg: '#00b364', text: '#fff', label: 'Pexels' },
  pixabay:          { bg: '#2ec4b6', text: '#fff', label: 'Pixabay' },
  youtube:          { bg: '#ff0000', text: '#fff', label: 'YouTube' },
  wikimedia:        { bg: '#3366cc', text: '#fff', label: 'Wiki' },
  internet_archive: { bg: '#8b5cf6', text: '#fff', label: 'Archive' },
};

function getResolutionLabel(width?: number, height?: number): string | null {
  const h = height ?? 0;
  const w = width ?? 0;
  if (w >= 3840 || h >= 2160) return '4K';
  if (w >= 1920 || h >= 1080) return '1080p';
  if (w >= 1280 || h >= 720)  return '720p';
  if (w > 0 || h > 0)         return `${h}p`;
  return null;
}

function formatDuration(seconds: number): string {
  const m = Math.floor(seconds / 60).toString().padStart(2, '0');
  const s = Math.floor(seconds % 60).toString().padStart(2, '0');
  return `${m}:${s}`;
}

interface CardProps {
  clip: ClipData;
  projectId: string | null;
  onReplaceClip?: (beatId: string) => void;
}

function ClipCard({ clip, projectId, onReplaceClip }: CardProps) {
  const [thumbErr, setThumbErr] = useState(false);
  const [replacing, setReplacing] = useState(false);

  const source = SOURCE_COLORS[clip.source_name ?? ''];
  const resLabel = getResolutionLabel(clip.width, clip.height);
  const durationSec = clip.duration_seconds ?? clip.widthPx / 100;

  const thumbUrl = projectId ? `/api/thumbnails/${clip.id}` : null;

  const handleReplace = async () => {
    if (!onReplaceClip) return;
    setReplacing(true);
    onReplaceClip(clip.id);
    // Reset after 5 s regardless of outcome — the parent will re-poll status
    setTimeout(() => setReplacing(false), 5000);
  };

  return (
    <div
      className="media-card"
      style={{
        position: 'relative',
        background: 'var(--bg-panel)',
        border: '1px solid var(--border-subtle)',
        borderRadius: '10px',
        overflow: 'hidden',
        cursor: 'default',
        transition: 'border-color 0.15s, box-shadow 0.15s',
      }}
      onMouseEnter={e => {
        (e.currentTarget as HTMLDivElement).style.borderColor = 'var(--accent-primary)';
        (e.currentTarget as HTMLDivElement).style.boxShadow = '0 0 0 1px var(--accent-primary)';
      }}
      onMouseLeave={e => {
        (e.currentTarget as HTMLDivElement).style.borderColor = 'var(--border-subtle)';
        (e.currentTarget as HTMLDivElement).style.boxShadow = 'none';
      }}
    >
      {/* Thumbnail area */}
      <div style={{
        width: '100%',
        aspectRatio: '16/9',
        background: 'var(--bg-app)',
        position: 'relative',
        overflow: 'hidden',
      }}>
        {clip.type === 'video' ? (
          thumbUrl && !thumbErr ? (
            <img
              src={thumbUrl}
              alt={clip.title}
              onError={() => setThumbErr(true)}
              style={{ width: '100%', height: '100%', objectFit: 'cover', display: 'block' }}
            />
          ) : (
            // Fallback placeholder — reserved for future hover-preview support
            <div style={{
              width: '100%', height: '100%',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              background: 'linear-gradient(135deg,rgba(99,102,241,0.15),rgba(236,72,153,0.12))',
            }}>
              <AlertCircle size={22} color="rgba(255,255,255,0.25)" />
            </div>
          )
        ) : (
          <div style={{
            width: '100%', height: '100%',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            background: 'linear-gradient(135deg,rgba(34,197,94,0.15),rgba(59,130,246,0.1))',
          }}>
            <Music size={22} color="rgba(255,255,255,0.4)" />
          </div>
        )}

        {/* Duration badge – bottom-left */}
        <span style={{
          position: 'absolute', bottom: '5px', left: '6px',
          background: 'rgba(0,0,0,0.72)', color: '#fff',
          fontSize: '10px', fontWeight: 600, padding: '2px 5px',
          borderRadius: '4px', fontVariantNumeric: 'tabular-nums',
        }}>
          {formatDuration(durationSec)}
        </span>

        {/* Resolution badge – bottom-right */}
        {resLabel && (
          <span style={{
            position: 'absolute', bottom: '5px', right: '6px',
            background: 'rgba(0,0,0,0.72)', color: '#b3c6ff',
            fontSize: '10px', fontWeight: 600, padding: '2px 5px',
            borderRadius: '4px',
          }}>
            {resLabel}
          </span>
        )}
      </div>

      {/* Info row */}
      <div style={{ padding: '8px 9px 9px' }}>
        <div style={{
          fontSize: '11px', fontWeight: 500, color: 'var(--text-primary)',
          overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
          marginBottom: '6px',
        }}>
          {clip.title || 'Untitled Clip'}
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '5px', justifyContent: 'space-between' }}>
          {/* Source badge */}
          {source ? (
            <span style={{
              background: source.bg, color: source.text,
              fontSize: '9px', fontWeight: 700, padding: '2px 6px',
              borderRadius: '20px', letterSpacing: '0.03em',
              textTransform: 'uppercase',
            }}>
              {source.label}
            </span>
          ) : (
            <span style={{
              background: 'var(--bg-app)', color: 'var(--text-muted)',
              fontSize: '9px', fontWeight: 600, padding: '2px 6px',
              borderRadius: '20px', letterSpacing: '0.03em',
              border: '1px solid var(--border-subtle)',
            }}>
              {clip.source_name ?? clip.type}
            </span>
          )}

          {/* Replace button */}
          {clip.type === 'video' && onReplaceClip && (
            <button
              onClick={handleReplace}
              disabled={replacing}
              title="Ask AI to find a better version"
              style={{
                display: 'flex', alignItems: 'center', gap: '4px',
                background: replacing ? 'var(--bg-app)' : 'transparent',
                border: '1px solid var(--border-strong)',
                borderRadius: '5px', padding: '3px 7px',
                fontSize: '10px', cursor: replacing ? 'not-allowed' : 'pointer',
                color: replacing ? 'var(--text-muted)' : 'var(--text-secondary)',
                transition: 'background 0.12s, color 0.12s',
              }}
              onMouseEnter={e => {
                if (!replacing) {
                  const b = e.currentTarget;
                  b.style.background = 'var(--accent-primary)';
                  b.style.color = '#fff';
                  b.style.borderColor = 'var(--accent-primary)';
                }
              }}
              onMouseLeave={e => {
                const b = e.currentTarget;
                b.style.background = 'transparent';
                b.style.color = 'var(--text-secondary)';
                b.style.borderColor = 'var(--border-strong)';
              }}
            >
              <RefreshCw size={9} style={{ animation: replacing ? 'spin 1s linear infinite' : 'none' }} />
              {replacing ? 'Finding…' : 'Replace'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

export default function MediaPool({ clips, projectId, onReplaceClip }: MediaPoolProps) {
  if (clips.length === 0) {
    return (
      <div style={{
        padding: '32px 16px', textAlign: 'center',
        color: 'var(--text-muted)', fontSize: '13px', lineHeight: '1.6',
      }}>
        <Film size={28} color="rgba(255,255,255,0.12)" style={{ marginBottom: '10px', display: 'block', margin: '0 auto 10px' }} />
        No clips yet.<br />Run the AI Director to populate the timeline.
      </div>
    );
  }

  return (
    <div style={{ padding: '10px' }}>
      {/* Header */}
      <div style={{
        fontSize: '10px', fontWeight: 700, textTransform: 'uppercase',
        letterSpacing: '0.06em', color: 'var(--text-muted)',
        marginBottom: '10px', padding: '0 2px',
      }}>
        Assets — {clips.length} clip{clips.length !== 1 ? 's' : ''}
      </div>

      {/* Responsive 2-column grid */}
      <div style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fill, minmax(130px, 1fr))',
        gap: '8px',
      }}>
        {clips.map(clip => (
          <ClipCard
            key={clip.id}
            clip={clip}
            projectId={projectId}
            onReplaceClip={onReplaceClip}
          />
        ))}
      </div>

      {/* Inject spin keyframe */}
      <style>{`
        @keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
        .media-card:hover { border-color: var(--accent-primary) !important; }
      `}</style>
    </div>
  );
}

// Named import alias for empty-state icon
function Film({ size, color, style }: { size: number; color: string; style?: React.CSSProperties }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color}
      strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" style={style}>
      <rect x="2" y="2" width="20" height="20" rx="2.18" ry="2.18"/>
      <line x1="7" y1="2" x2="7" y2="22"/><line x1="17" y1="2" x2="17" y2="22"/>
      <line x1="2" y1="12" x2="22" y2="12"/>
      <line x1="2" y1="7" x2="7" y2="7"/><line x1="17" y1="7" x2="22" y2="7"/>
      <line x1="17" y1="17" x2="22" y2="17"/><line x1="2" y1="17" x2="7" y2="17"/>
    </svg>
  );
}
