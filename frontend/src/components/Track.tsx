import React from 'react';
import type { TrackData, ClipData } from '../types';
import Clip from './Clip';

interface TrackProps {
  track: TrackData;
  clips: ClipData[];
  onClipMove: (id: string, newStartPx: number) => void;
  onClipResize: (id: string, newWidthPx: number, isLeftEdge: boolean, deltaX: number) => void;
}

export default function Track({ track, clips, onClipMove, onClipResize }: TrackProps) {
  return (
    <div style={{
      height: 'var(--track-height)',
      borderBottom: '1px solid var(--border-subtle)',
      position: 'relative'
    }}>
      {clips.map(clip => (
        <Clip
          key={clip.id}
          clip={clip}
          trackType={track.type}
          onMove={(newStart) => onClipMove(clip.id, newStart)}
          onResize={(newWidth, isLeftEdge, deltaX) => onClipResize(clip.id, newWidth, isLeftEdge, deltaX)}
        />
      ))}
    </div>
  );
}
