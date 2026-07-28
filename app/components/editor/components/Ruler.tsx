import React from 'react';

interface RulerProps {
  onSeek?: (pos: number) => void;
}

export default function Ruler({ onSeek }: RulerProps) {
  // A simple ruler that shows timecode markers.
  // In a real NLE this would dynamically generate ticks based on zoom level.
  const ticks = Array.from({ length: 50 }, (_, i) => i);

  const handleRulerClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!onSeek) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    onSeek(Math.max(0, x));
  };

  return (
    <div 
      onClick={handleRulerClick}
      style={{
      height: '24px',
      borderBottom: '1px solid var(--border-subtle)',
      background: 'var(--bg-track)',
      position: 'relative',
      overflow: 'hidden',
      cursor: 'pointer'
    }}>
      {ticks.map((i) => (
        <div key={i} style={{
          position: 'absolute',
          left: (i * 100) + 'px',
          top: 0,
          bottom: 0,
          width: '1px',
          background: 'var(--border-strong)'
        }}>
          <span style={{
            position: 'absolute',
            top: '2px',
            left: '4px',
            fontSize: '9px',
            color: 'var(--text-muted)'
          }}>
            {'00:00:0' + i}
          </span>
        </div>
      ))}
    </div>
  );
}
