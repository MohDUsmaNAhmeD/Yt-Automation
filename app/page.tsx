export default function Home() {
  return (
    <main className="min-h-screen bg-background">
      {/* Navigation */}
      <nav className="border-b border-surface-secondary bg-white sticky top-0 z-50">
        <div className="max-w-6xl mx-auto px-4 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2">
            {/* Makie logo */}
            <svg
              width="32"
              height="32"
              viewBox="0 0 64 64"
              className="text-primary"
              fill="currentColor"
            >
              {/* Placeholder: Replace with actual Makie glyph after conversion */}
              <circle cx="32" cy="32" r="28" opacity="0.1" />
              <path d="M20 24h24v4H20zM20 36h24v4H20z" />
            </svg>
            <span className="text-xl font-bold text-foreground">Makie</span>
          </div>
          <div className="flex items-center gap-4">
            <a
              href="#features"
              className="text-text-secondary hover:text-foreground transition"
            >
              Features
            </a>
            <a
              href="#editor"
              className="text-text-secondary hover:text-foreground transition"
            >
              Editor
            </a>
            <button className="px-4 py-2 bg-primary text-white rounded-lg hover:bg-primary-dark transition">
              Get Started
            </button>
          </div>
        </div>
      </nav>

      {/* Hero Section */}
      <section className="py-20 px-4 bg-gradient-to-b from-background to-surface">
        <div className="max-w-4xl mx-auto text-center">
          <h1 className="text-4xl font-bold text-foreground mb-4">
            Create Video Stories with AI
          </h1>
          <p className="text-xl text-text-secondary mb-8">
            Turn your scripts into compelling video with automatic shot selection, perfect transitions, and professional timing.
          </p>
          <div className="flex gap-4 justify-center">
            <button className="px-8 py-3 bg-primary text-white rounded-lg hover:bg-primary-dark transition font-semibold">
              Start Creating
            </button>
            <button className="px-8 py-3 border border-primary text-primary rounded-lg hover:bg-primary hover:text-white transition font-semibold">
              View Demo
            </button>
          </div>
        </div>
      </section>

      {/* Features Section */}
      <section id="features" className="py-20 px-4">
        <div className="max-w-6xl mx-auto">
          <h2 className="text-3xl font-bold text-foreground mb-12 text-center">
            Powered by AI
          </h2>
          <div className="grid md:grid-cols-3 gap-8">
            {[
              {
                title: 'Smart Shot Selection',
                description: 'AI automatically finds the perfect clips that match your story beats.',
              },
              {
                title: 'Perfect Transitions',
                description: 'Intelligent crossfades and cuts that respect scene changes and continuity.',
              },
              {
                title: 'Timing & Sync',
                description: 'Your voiceover syncs perfectly with motion and scene changes.',
              },
            ].map((feature, i) => (
              <div
                key={i}
                className="p-6 rounded-lg bg-surface border border-surface-secondary hover:border-primary transition"
              >
                <h3 className="text-lg font-semibold text-foreground mb-2">
                  {feature.title}
                </h3>
                <p className="text-text-secondary">{feature.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Editor */}
      <section id="editor" className="py-20 px-4 bg-surface">
        <div className="max-w-6xl mx-auto text-center">
          <h2 className="text-3xl font-bold text-foreground mb-4">
            Professional Editing Tools
          </h2>
          <p className="text-text-secondary mb-8 max-w-2xl mx-auto">
            Fine-tune every detail with our powerful timeline editor. Import scripts, arrange clips, and render your final video.
          </p>
          <a
            href="/editor"
            className="inline-block px-8 py-3 bg-primary text-white font-semibold rounded-lg hover:opacity-90 transition"
          >
            Open Editor
          </a>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-surface-secondary bg-white py-8">
        <div className="max-w-6xl mx-auto px-4 text-center text-text-secondary">
          <p>&copy; 2026 Makie. Powered by AI and video editing excellence.</p>
        </div>
      </footer>
    </main>
  );
}
