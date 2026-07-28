import React, { useRef } from 'react';

interface PlayheadProps {
  position: number;
  onPositionChange: (newPos: number) => void;
}

export default function Playhead({ position, onPositionChange }: PlayheadProps) {
  const draggingRef = useRef<{ startX: number, initialPos: number } | null>(null);

  const handleMouseDown = (e: React.MouseEvent) => {
    e.preventDefault();
    draggingRef.current = { startX: e.clientX, initialPos: position };

    const handleMouseMove = (moveEvent: MouseEvent) => {
      if (draggingRef.current) {
        const delta = moveEvent.clientX - draggingRef.current.startX;
        onPositionChange(Math.max(0, draggingRef.current.initialPos + delta));
      }
    };

    const handleMouseUp = () => {
      draggingRef.current = null;
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
    };

    window.addEventListener('mousemove', handleMouseMove);
    window.addEventListener('mouseup', handleMouseUp);
  };

  return (
    <div 
      onMouseDown={handleMouseDown}
      style={{ 
        position: 'absolute', top: 0, bottom: 0, left: `${position}px`, 
        width: '2px', background: 'var(--accent-primary)',
        zIndex: 10, cursor: 'ew-resize'
      }}>
      <div style={{ 
        position: 'absolute', top: 0, left: '-5px', width: '12px', height: '12px',
        background: 'var(--accent-primary)', clipPath: 'polygon(0 0, 100% 0, 50% 100%)'
      }} />
    </div>
  );
}
