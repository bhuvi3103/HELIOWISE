// src/theme.ts
export const colors = {
  // Primary Brand
  primary: '#16845B',
  primaryHover: '#106344',
  // Secondary
  secondary: '#226A4B',
  secondaryAccent: '#E5F5ED',
  // Surface & Background
  surface: '#FFFFFF',
  background: '#F0FCF6',
  canvas: '#F7F9F8',
  // Neutral
  onSurface: '#131E1A',
  onSurfaceVariant: '#3E4942',
  // Semantic
  warning: '#D97706',
  warningBg: '#FEF3C7',
  error: '#BA1A1A',
  errorBg: '#FFdad6',
  success: '#78D9AA',
};

export const spacing = {
  xs: 4,
  sm: 8,
  md: 16,
  lg: 20,
  xl: 24,
};

export const typography = {
  // Use Plus Jakarta Sans (fallback to system)
  headlineXL: {fontSize: 32, lineHeight: 38, fontWeight: '700'},
  headlineLG: {fontSize: 24, lineHeight: 30, fontWeight: '700'},
  headlineMD: {fontSize: 20, lineHeight: 26, fontWeight: '600'},
  metricDisplay: {fontSize: 36, lineHeight: 40, fontWeight: '800'},
  metricLarge: {fontSize: 28, lineHeight: 32, fontWeight: '700'},
  bodyLG: {fontSize: 16, lineHeight: 24, fontWeight: '400'},
  bodyMD: {fontSize: 14, lineHeight: 20, fontWeight: '400'},
  bodySM: {fontSize: 12, lineHeight: 16, fontWeight: '400'},
  labelMD: {fontSize: 13, lineHeight: 18, fontWeight: '600'},
  labelSM: {fontSize: 11, lineHeight: 14, fontWeight: '600'},
};

export const radii = {
  sm: 4,
  md: 8,
  lg: 12,
  xl: 24,
  full: 9999,
};
