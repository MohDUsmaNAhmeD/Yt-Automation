'use client';

import Link from 'next/link';

export default function SignUpSuccessPage() {
  return (
    <main className="min-h-screen flex items-center justify-center px-4 bg-background">
      <div className="w-full max-w-md">
        <div className="bg-surface rounded-lg border border-surface-secondary p-8 text-center">
          <div className="inline-flex items-center justify-center w-12 h-12 rounded-full bg-primary/10 mb-4">
            <svg className="w-6 h-6 text-primary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
            </svg>
          </div>
          <h1 className="text-2xl font-bold text-foreground mb-2">Check Your Email</h1>
          <p className="text-text-secondary mb-6">
            We&apos;ve sent a confirmation link to your email. Click it to verify your account and start creating videos.
          </p>
          <Link
            href="/auth/login"
            className="inline-block px-6 py-2 bg-primary text-white font-semibold rounded-lg hover:opacity-90 transition"
          >
            Back to Login
          </Link>
        </div>
      </div>
    </main>
  );
}
