'use client';

/**
 * Editor route for DirectorAI — mounts the entire React editor as a single client component.
 * The editor maintains its own state management and styling. CSS variables are scoped
 * to this subtree via --editor-* tokens so they don't leak into the marketing site theme.
 */

import '../components/editor-styles.css';
import EditorApp from '../components/editor/App';

export default function EditorPage() {
  return (
    <div className="editor-boundary">
      <EditorApp />
    </div>
  );
}
