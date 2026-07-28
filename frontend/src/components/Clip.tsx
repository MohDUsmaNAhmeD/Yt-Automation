import React, { useRef } from 'react';
import type { ClipData } from '../types';

interface ClipProps {
  clip: ClipData;
  trackType: 'video' | 'audio';
  onMove: (newStart: number) => void;
  onResize: (newWidth: number, isLeftEdge: boolean, deltaX: number) => void;
}

export default function Clip({ clip, trackType, onMove, onResize }: ClipProps) {
  const bgColor = trackType === 'video' ? 'var(--track-video)' : 'var(--track-audio)';
  const draggingRef = useRef<{ startX: number; initialStartPx: number } | null>(null);
  const resizingRef = useRef<{ startX: number; initialWidthPx: number; isLeftEdge: boolean } | null>(null);

  const handleMouseDown = (e: React.MouseEvent) => {
    e.preventDefault();
    draggingRef.current = { startX: e.clientX, initialStartPx: clip.startPx };

    const onMove_ = (ev: MouseEvent) => {
      if (!draggingRef.current) return;
      onMove(draggingRef.current.initialStartPx + (ev.clientX - draggingRef.current.startX));
    };
    const onUp_ = () => {
      draggingRef.current = null;
      window.removeEventListener('mousemove', onMove_);
      window.removeEventListener('mouseup', onUp_);
    };
    window.addEventListener('mousemove', onMove_);
    window.addEventListener('mouseup', onUp_);
  };

  const handleEdgeMouseDown = (e: React.MouseEvent, isLeftEdge: boolean) => {
    e.stopPropagation();
    e.preventDefault();
    resizingRef.current = { startX: e.clientX, initialWidthPx: clip.widthPx, isLeftEdge };

    const onMove_ = (ev: MouseEvent) => {
      if (!resizingRef.current) return;
      const delta = ev.clientX - resizingRef.current.startX;
      onResize(
        isLeftEdge ? resizingRef.current.initialWidthPx - delta : resizingRef.current.initialWidthPx + delta,
        isLeftEdge,
        delta
      );
    };
    const onUp_ = () => {
      resizingRef.current = null;
      window.removeEventListener('mousemove', onMove_);
      window.removeEventListener('mouseup', onUp_);
    };
    window.addEventListener('mousemove', onMove_);
    window.addEventListener('mouseup', onUp_);
  };

  return (
    <div
      onMouseDown={handleMouseDown}
      style={{
        position: 'absolute',
        top: '5px',
        bottom: '5px',
        left: clip.startPx + 'px',
        width: clip.widthPx + 'px',
        background: bgColor,
        borderRadius: '5px',
        border: '1px solid rgba(255,255,255,0.12)',
        fontSize: '11px',
        overflow: 'hidden',
        whiteSpace: 'nowrap',
        cursor: 'grab',
        boxShadow: '0 2px 6px rgba(0,0,0,0.4)',
        display: 'flex',
        alignItems: 'center',
        transition: 'box-shadow 0.1s',
        userSelect: 'none',
      }}
    >
      <div
        onMouseDown={(e) => handleEdgeMouseDown(e, true)}
        style={{ width: '6px', height: '100%', cursor: 'ew-resize', flexShrink: 0, background: 'rgba(255,255,255,0.08)', borderRight: '1px solid rgba(255,255,255,0.1)' }}
      />
      <div style={{ padding: '0 8px', flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', pointerEvents: 'none', color: 'rgba(255,255,255,0.85)', fontWeight: 500 }}>
        {clip.title}
      </div>
      <div
        onMouseDown={(e) => handleEdgeMouseDown(e, false)}
        style={{ width: '6px', height: '100%', cursor: 'ew-resize', flexShrink: 0, background: 'rgba(255,255,255,0.08)', borderLeft: '1px solid rgba(255,255,255,0.1)' }}
      />
    </div>
  );
}
