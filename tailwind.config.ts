import type { Config } from 'tailwindcss';

const config: Config = {
  content: [
    './app/**/*.{js,ts,jsx,tsx}',
    './components/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        // Makie green-and-white design tokens
        primary: '#16A34A',    // Tailwind green-600
        'primary-dark': '#15803D',  // Tailwind green-700 (hover state)
        'primary-light': '#22C55E', // Tailwind green-500 (lighter context)
        
        background: '#FFFFFF',  // White
        foreground: '#0F172A',  // Dark slate for text
        
        'surface': '#F8FAFC',   // Very light gray (section backgrounds)
        'surface-secondary': '#E2E8F0', // Tailwind slate-200
        
        'text-secondary': '#64748B', // Tailwind slate-500
        'text-tertiary': '#94A3B8',  // Tailwind slate-400
      },
      fontFamily: {
        sans: ['system-ui', 'sans-serif'],
        mono: ['Menlo', 'Monaco', 'monospace'],
      },
      fontSize: {
        xs: '0.75rem',
        sm: '0.875rem',
        base: '1rem',
        lg: '1.125rem',
        xl: '1.25rem',
        '2xl': '1.5rem',
        '3xl': '1.875rem',
        '4xl': '2.25rem',
      },
      spacing: {
        0: '0',
        1: '0.25rem',
        2: '0.5rem',
        3: '0.75rem',
        4: '1rem',
        5: '1.25rem',
        6: '1.5rem',
        8: '2rem',
        10: '2.5rem',
        12: '3rem',
        16: '4rem',
        20: '5rem',
        24: '6rem',
        32: '8rem',
      },
      borderRadius: {
        none: '0',
        sm: '0.125rem',
        base: '0.25rem',
        md: '0.375rem',
        lg: '0.5rem',
        xl: '0.75rem',
        '2xl': '1rem',
        full: '9999px',
      },
    },
  },
  plugins: [],
};

export default config;
