import type { Config } from 'tailwindcss';

const config: Config = {
  darkMode: 'class',
  content: ['./src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        bg: {
          DEFAULT: '#0A0E14',
          elevated: '#12161E',
          surface: '#1A202C',
        },
        border: {
          DEFAULT: '#1F2937',
          strong: '#374151',
        },
        fg: {
          DEFAULT: '#E5E7EB',
          muted: '#9CA3AF',
          subtle: '#6B7280',
        },
        positive: { DEFAULT: '#10B981', muted: '#064E3B' },
        negative: { DEFAULT: '#F43F5E', muted: '#4C0519' },
        warning: { DEFAULT: '#F59E0B', muted: '#451A03' },
        info: { DEFAULT: '#3B82F6', muted: '#1E3A8A' },
        accent: { DEFAULT: '#06B6D4', muted: '#164E63' },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'monospace'],
      },
      fontSize: {
        micro: ['0.6875rem', { lineHeight: '1rem' }],
      },
      boxShadow: {
        card: '0 1px 2px rgba(0,0,0,0.4), 0 1px 3px rgba(0,0,0,0.2)',
        elevated: '0 8px 24px rgba(0,0,0,0.5)',
      },
      animation: {
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'fade-in': 'fadeIn 180ms ease-out',
      },
      keyframes: {
        fadeIn: { '0%': { opacity: '0', transform: 'translateY(4px)' }, '100%': { opacity: '1', transform: 'translateY(0)' } },
      },
    },
  },
  plugins: [],
};

export default config;
