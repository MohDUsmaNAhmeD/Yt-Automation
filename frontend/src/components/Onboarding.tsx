import React, { useState } from 'react';
import { Wand2, ChevronRight, ChevronLeft, Check, Play, FileVideo, Music, Type, Sparkles, Layers, Download, Globe } from 'lucide-react';

interface OnboardingProps {
  onComplete: () => void;
  onSkip: () => void;
}

const STEPS = [
  {
    num: 1,
    title: 'DirectorAI',
    subtitle: 'Create Videos.\n10x Faster with AI.',
    desc: 'From script to YouTube-ready video — AI handles the planning, searching, and editing. You stay creative.',
    showSkip: true,
  },
  {
    num: 2,
    title: 'AI Plans Everything',
    desc: 'Our AI Director analyzes your script, understands the story, and creates a detailed shot plan.',
    showBack: true,
  },
  {
    num: 3,
    title: 'Find the Perfect Clips',
    desc: 'DirectorAI searches top sources to find the most relevant, high-quality clips for every scene.',
    showBack: true,
  },
  {
    num: 4,
    title: 'Auto Assemble & Sync',
    desc: 'Clips are automatically arranged and synced with your audio for a seamless flow.',
    showBack: true,
  },
  {
    num: 5,
    title: 'Edit Your Way',
    desc: 'Fine-tune everything in the built-in editor. Add text, transitions, effects, and more.',
    showBack: true,
  },
  {
    num: 6,
    title: 'Export & Publish',
    desc: 'Export in 4K and publish directly to YouTube with optimized settings.',
    showBack: true,
    isLast: true,
  },
];

function StepIllustration({ step }: { step: number }) {
  if (step === 1) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '16px', padding: '20px 0' }}>
        <div style={{
          width: '64px', height: '64px', borderRadius: '16px',
          background: 'linear-gradient(135deg, var(--accent-primary), #8b5cf6)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          <Wand2 size={32} color="white" />
        </div>
        <h1 style={{ fontSize: '32px', fontWeight: 700, color: 'var(--text-primary)', textAlign: 'center', lineHeight: 1.1 }}>
          Create Videos.<br />10x Faster with AI.
        </h1>
        <p style={{ fontSize: '14px', color: 'var(--text-secondary)', textAlign: 'center', maxWidth: '360px', lineHeight: 1.6 }}>
          From script to YouTube-ready video — AI handles the planning, searching, and editing. You stay creative.
        </p>
      </div>
    );
  }

  if (step === 2) {
    return (
      <div style={{ padding: '16px', display: 'flex', gap: '16px' }}>
        {/* Left: AI Director workflow */}
        <div style={{ flex: 1, background: 'var(--bg-app)', borderRadius: '10px', padding: '14px', border: '1px solid var(--border-subtle)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '12px' }}>
            <Wand2 size={14} color="var(--accent-primary)" />
            <span style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-primary)' }}>AI Director</span>
          </div>
          {['Analyzing script', 'Breaking into beats', 'Planning shots', 'Finding best clips', 'Assembling video'].map((item, i) => (
            <div key={item} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '6px 0' }}>
              <div style={{
                width: '18px', height: '18px', borderRadius: '50%', flexShrink: 0,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                background: i < 2 ? 'var(--accent-primary)' : i === 2 ? 'var(--bg-panel)' : 'transparent',
                border: i === 2 ? '2px solid var(--accent-primary)' : i > 2 ? '2px solid var(--border-strong)' : 'none',
              }}>
                {i < 2 && <Check size={10} color="white" />}
                {i === 2 && <div style={{ width: '6px', height: '6px', borderRadius: '50%', background: 'var(--accent-primary)' }} />}
              </div>
              <span style={{ fontSize: '11px', color: i <= 2 ? 'var(--text-primary)' : 'var(--text-muted)' }}>{item}</span>
            </div>
          ))}
        </div>
        {/* Right: Shot Plan Preview */}
        <div style={{ flex: 1, background: 'var(--bg-app)', borderRadius: '10px', padding: '14px', border: '1px solid var(--border-subtle)' }}>
          <div style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-primary)', marginBottom: '12px' }}>Shot Plan Preview</div>
          {[1, 2, 3].map(i => (
            <div key={i} style={{ display: 'flex', gap: '8px', marginBottom: '8px' }}>
              <div style={{ width: '48px', height: '32px', borderRadius: '4px', background: 'var(--bg-panel)', flexShrink: 0 }} />
              <div style={{ flex: 1 }}>
                <div style={{ height: '6px', background: 'var(--border-strong)', borderRadius: '3px', marginBottom: '4px', width: `${80 - i * 15}%` }} />
                <div style={{ height: '4px', background: 'var(--border-strong)', borderRadius: '2px', width: `${60 - i * 10}%` }} />
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (step === 3) {
    return (
      <div style={{ padding: '16px' }}>
        <div style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-primary)', marginBottom: '12px', textAlign: 'center' }}>Searching & Matching Clips</div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '8px', marginBottom: '12px' }}>
          {[
            { name: 'Pexels', color: '#00b364' },
            { name: 'Pixabay', color: '#2ec4b6' },
            { name: 'Mixkit', color: '#ff6b6b' },
            { name: 'YouTube', color: '#ff0000' },
          ].map(s => (
            <div key={s.name} style={{
              background: 'var(--bg-app)', borderRadius: '8px', padding: '10px',
              border: '1px solid var(--border-subtle)', textAlign: 'center',
            }}>
              <div style={{
                width: '28px', height: '28px', borderRadius: '6px', margin: '0 auto 6px',
                background: s.color + '20', display: 'flex', alignItems: 'center', justifyContent: 'center',
                fontSize: '12px', fontWeight: 700, color: s.color,
              }}>
                {s.name[0]}
              </div>
              <div style={{ fontSize: '9px', color: 'var(--text-muted)' }}>{s.name}</div>
            </div>
          ))}
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '8px' }}>
          {[
            { name: 'Internet Archive', icon: <Globe size={14} /> },
            { name: 'Wikimedia', icon: <Globe size={14} /> },
            { name: 'More Sources', icon: <span style={{ fontSize: '14px' }}>···</span> },
          ].map(s => (
            <div key={s.name} style={{
              background: 'var(--bg-app)', borderRadius: '8px', padding: '10px',
              border: '1px solid var(--border-subtle)', textAlign: 'center',
            }}>
              <div style={{
                width: '28px', height: '28px', borderRadius: '6px', margin: '0 auto 6px',
                background: 'var(--bg-panel)', display: 'flex', alignItems: 'center', justifyContent: 'center',
                color: 'var(--text-muted)',
              }}>
                {s.icon}
              </div>
              <div style={{ fontSize: '9px', color: 'var(--text-muted)' }}>{s.name}</div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (step === 4) {
    return (
      <div style={{ padding: '16px' }}>
        <div style={{ textAlign: 'center', fontSize: '11px', color: 'var(--text-muted)', fontFamily: 'monospace', marginBottom: '8px' }}>00:00:15</div>
        <div style={{ background: 'var(--bg-app)', borderRadius: '10px', border: '1px solid var(--border-subtle)', overflow: 'hidden' }}>
          {/* Video track */}
          <div style={{ display: 'flex', borderBottom: '1px solid var(--border-subtle)' }}>
            <div style={{ width: '60px', padding: '8px', display: 'flex', alignItems: 'center', gap: '6px', borderRight: '1px solid var(--border-subtle)' }}>
              <FileVideo size={12} color="var(--text-muted)" />
              <span style={{ fontSize: '10px', color: 'var(--text-muted)' }}>Video</span>
            </div>
            <div style={{ flex: 1, display: 'flex', gap: '2px', padding: '6px' }}>
              {[0.3, 0.25, 0.2, 0.15, 0.1].map((w, i) => (
                <div key={i} style={{ width: `${w * 100}%`, height: '36px', borderRadius: '4px', background: 'linear-gradient(135deg, rgba(99,102,241,0.3), rgba(236,72,153,0.2))' }} />
              ))}
            </div>
          </div>
          {/* Audio track */}
          <div style={{ display: 'flex' }}>
            <div style={{ width: '60px', padding: '8px', display: 'flex', alignItems: 'center', gap: '6px', borderRight: '1px solid var(--border-subtle)' }}>
              <Music size={12} color="var(--text-muted)" />
              <span style={{ fontSize: '10px', color: 'var(--text-muted)' }}>Audio</span>
            </div>
            <div style={{ flex: 1, padding: '6px' }}>
              <div style={{ height: '36px', borderRadius: '4px', background: 'linear-gradient(90deg, rgba(34,197,94,0.2), rgba(59,130,246,0.15))', display: 'flex', alignItems: 'center', padding: '0 8px' }}>
                <div style={{ flex: 1, height: '16px', background: 'rgba(34,197,94,0.3)', borderRadius: '2px' }} />
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (step === 5) {
    return (
      <div style={{ padding: '16px' }}>
        <div style={{ display: 'flex', gap: '8px', justifyContent: 'center', marginBottom: '16px' }}>
          {[
            { icon: <Type size={16} />, label: 'Text' },
            { icon: <Layers size={16} />, label: 'Transitions' },
            { icon: <Sparkles size={16} />, label: 'Effects' },
            { icon: <Music size={16} />, label: 'Audio' },
            { icon: <FileVideo size={16} />, label: 'Brand Kit' },
          ].map(t => (
            <div key={t.label} style={{
              background: 'var(--bg-app)', borderRadius: '8px', padding: '10px 12px',
              border: '1px solid var(--border-subtle)', textAlign: 'center',
            }}>
              <div style={{ color: 'var(--text-secondary)', marginBottom: '4px' }}>{t.icon}</div>
              <div style={{ fontSize: '9px', color: 'var(--text-muted)' }}>{t.label}</div>
            </div>
          ))}
        </div>
        <div style={{ background: 'var(--bg-app)', borderRadius: '10px', border: '1px solid var(--border-subtle)', padding: '16px', textAlign: 'center' }}>
          <div style={{ fontSize: '28px', fontWeight: 700, color: 'var(--text-primary)', letterSpacing: '2px', marginBottom: '8px' }}>
            YOUR STORY
          </div>
          <div style={{ display: 'flex', gap: '12px', justifyContent: 'center' }}>
            <div style={{ background: 'var(--bg-panel)', borderRadius: '4px', padding: '4px 8px', fontSize: '10px', color: 'var(--text-muted)' }}>Font</div>
            <div style={{ background: 'var(--bg-panel)', borderRadius: '4px', padding: '4px 8px', fontSize: '10px', color: 'var(--text-muted)' }}>Size</div>
          </div>
        </div>
      </div>
    );
  }

  if (step === 6) {
    return (
      <div style={{ padding: '16px', display: 'flex', gap: '16px' }}>
        {/* Left: Export Settings */}
        <div style={{ flex: 1, background: 'var(--bg-app)', borderRadius: '10px', padding: '14px', border: '1px solid var(--border-subtle)' }}>
          <div style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-primary)', marginBottom: '12px' }}>Export Settings</div>
          {[
            { label: 'Resolution', value: '4K (3840 × 2160)' },
            { label: 'Frame Rate', value: '30 fps' },
            { label: 'Quality', value: 'High' },
          ].map(s => (
            <div key={s.label} style={{ marginBottom: '10px' }}>
              <div style={{ fontSize: '10px', color: 'var(--text-muted)', marginBottom: '3px' }}>{s.label}</div>
              <div style={{
                background: 'var(--bg-panel)', borderRadius: '6px', padding: '6px 10px',
                fontSize: '11px', color: 'var(--text-primary)', border: '1px solid var(--border-subtle)',
              }}>
                {s.value}
              </div>
            </div>
          ))}
        </div>
        {/* Right: Video Ready */}
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: '12px' }}>
          <div style={{
            width: '48px', height: '48px', borderRadius: '50%',
            background: 'var(--accent-success)', display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}>
            <Check size={24} color="white" />
          </div>
          <div style={{ fontSize: '14px', fontWeight: 600, color: 'var(--text-primary)' }}>Video Ready!</div>
          <div style={{ fontSize: '11px', color: 'var(--text-muted)', textAlign: 'center' }}>Your video has been exported successfully.</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', width: '100%' }}>
            <button style={{
              background: 'var(--accent-primary)', color: 'white', border: 'none',
              borderRadius: '6px', padding: '8px', fontSize: '11px', fontWeight: 600,
              cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px',
            }}>
              <Download size={12} /> Export Video!
            </button>
            <button style={{
              background: 'var(--bg-panel)', color: 'var(--text-secondary)', border: '1px solid var(--border-strong)',
              borderRadius: '6px', padding: '8px', fontSize: '11px', fontWeight: 500,
              cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px',
            }}>
              <Play size={12} /> Publish to YouTube
            </button>
          </div>
        </div>
      </div>
    );
  }

  return null;
}

export default function Onboarding({ onComplete, onSkip }: OnboardingProps) {
  const [step, setStep] = useState(1);
  const total = STEPS.length;
  const current = STEPS[step - 1];

  return (
    <div style={{
      display: 'flex', flexDirection: 'column', height: '100vh', width: '100vw',
      background: 'var(--bg-app)', alignItems: 'center', justifyContent: 'center',
    }}>
      {/* Card */}
      <div style={{
        width: '100%', maxWidth: '720px', margin: '0 24px',
        background: 'var(--bg-panel)', border: '1px solid var(--border-subtle)',
        borderRadius: '16px', overflow: 'hidden',
        boxShadow: '0 24px 80px rgba(0,0,0,0.5)',
        position: 'relative',
      }}>
        {/* Step number */}
        <div style={{
          position: 'absolute', top: '16px', left: '16px',
          width: '28px', height: '28px', borderRadius: '8px',
          background: 'var(--bg-app)', border: '1px solid var(--border-subtle)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          fontSize: '12px', fontWeight: 600, color: 'var(--text-muted)',
        }}>
          {current.num}
        </div>

        {/* Skip button */}
        {current.showSkip && (
          <button onClick={onSkip} style={{
            position: 'absolute', top: '16px', right: '16px',
            background: 'none', border: 'none', color: 'var(--text-muted)',
            fontSize: '12px', cursor: 'pointer', padding: '4px 8px',
          }} className="hover-transition">
            Skip
          </button>
        )}

        {/* Content */}
        <div style={{ padding: '60px 32px 24px', minHeight: '380px' }}>
          <StepIllustration step={step} />
        </div>

        {/* Footer */}
        <div style={{
          padding: '16px 24px', borderTop: '1px solid var(--border-subtle)',
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        }}>
          {current.showBack ? (
            <button onClick={() => setStep(s => s - 1)} style={{
              background: 'var(--bg-app)', border: '1px solid var(--border-strong)',
              color: 'var(--text-secondary)', borderRadius: '8px', padding: '8px 20px',
              fontSize: '12px', fontWeight: 500, cursor: 'pointer',
            }} className="button-press hover-transition">
              <ChevronLeft size={14} style={{ marginRight: '4px', verticalAlign: 'middle' }} />
              Back
            </button>
          ) : <div />}

          {/* Dots */}
          <div style={{ display: 'flex', gap: '6px' }}>
            {Array.from({ length: total }, (_, i) => (
              <div key={i} style={{
                width: '8px', height: '8px', borderRadius: '50%',
                background: i + 1 === step ? 'var(--accent-primary)' : 'var(--border-strong)',
                transition: 'background 0.2s',
              }} />
            ))}
          </div>

          {current.isLast ? (
            <button onClick={onComplete} style={{
              background: 'var(--accent-primary)', color: 'white', border: 'none',
              borderRadius: '8px', padding: '8px 20px', fontSize: '12px', fontWeight: 600,
              cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '6px',
            }} className="button-press hover-transition">
              Get Started <span style={{ fontSize: '14px' }}>🚀</span>
            </button>
          ) : (
            <button onClick={() => setStep(s => s + 1)} style={{
              background: 'var(--bg-app)', border: '1px solid var(--border-strong)',
              color: 'var(--text-primary)', borderRadius: '8px', padding: '8px 20px',
              fontSize: '12px', fontWeight: 500, cursor: 'pointer',
              display: 'flex', alignItems: 'center', gap: '4px',
            }} className="button-press hover-transition">
              Next <ChevronRight size={14} />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
