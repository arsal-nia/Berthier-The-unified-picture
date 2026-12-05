/**
 * Shared Tailwind CSS configuration for Knowledge Studio.
 * Loaded immediately after the Tailwind CDN script on every page.
 */
window.tailwind = window.tailwind || {};
window.tailwind.config = {
  theme: {
    extend: {
      fontFamily: {
        serif: ['Newsreader', 'serif'],
        sans: ['"Plus Jakarta Sans"', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      colors: {
        brand: {
          50: '#f4f8f5',
          100: '#e5efe9',
          200: '#cce1d5',
          300: '#a3c7b3',
          400: '#73a78d',
          500: '#4e886d',
          600: '#3c6e57',
          700: '#315746',
          800: '#284638',
          900: '#1b342a',
          950: '#13241d',
        },
        tealAccent: '#2b6579',
        canvas: '#f9f8f3',
        cardBg: '#f6f4ec',
      },
      boxShadow: {
        soft: '0 8px 24px -4px rgba(27, 54, 43, 0.05), 0 2px 8px -2px rgba(27, 54, 43, 0.03)',
        float: '0 16px 36px -8px rgba(22, 45, 36, 0.09), 0 6px 14px -3px rgba(22, 45, 36, 0.04)',
        deep: '0 25px 50px -12px rgba(18, 38, 30, 0.16)',
        badge: '0 10px 25px -5px rgba(22, 45, 36, 0.08)',
      },
    },
  },
};
